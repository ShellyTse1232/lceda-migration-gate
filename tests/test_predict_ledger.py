"""predict_ledger.py 的测试：不调网络，用假路由覆盖 prompt、解析、比对与台账。"""

import json
from pathlib import Path

import model_router
import predict_ledger as pl

REPO = Path(__file__).resolve().parent.parent


class FakeRouter:
    """按厂商返回固定的预测文本。"""

    def __init__(self, payload: dict, fail_role=None):
        self.payload = payload
        self.fail_role = fail_role
        self.calls = []

    def ask_vendor(self, vendor, prompt, system=None, max_tokens=1200, temperature=0.0,
                   extra_body=None, role=None):
        self.calls.append(vendor)
        if vendor == self.fail_role:
            raise RuntimeError("假路由：这个厂商失败")

        class Result:
            text = "```json\n" + json.dumps(self.payload, ensure_ascii=False) + "\n```"
            model = f"fake-{vendor}"

        return Result()


def case_dir(name):
    return REPO / "cases" / name


def test_prompt_has_inputs_and_schema_but_no_gate_output():
    case = pl.load_case(case_dir("case_g_real_hold"))
    system, user = pl.build_prompt(case)
    assert "决定它的环节" in system
    assert "deciding_stage" in user
    assert "I2C1_SCL" in user       # 板级网络
    assert "pin_capabilities" in user
    assert '"sections"' in user     # ELF 段表也给了
    assert "总判决：PASS" not in user


def test_parse_prediction_accepts_fenced_json():
    text = '```json\n{"verdict": "FAIL", "deciding_stage": "板载晶振"}\n```'
    pred = pl.parse_prediction(text)
    assert pred["deciding_stage"] == "板载晶振"


def test_classify_verdict_distinguishes_overconfidence():
    assert pl.classify_verdict("PASS", "PASS") == "相符"
    assert pl.classify_verdict("PASS", "PENDING") == "过度自信"
    assert pl.classify_verdict("UNKNOWN", "FAIL") == "未作答"
    assert pl.classify_verdict("FAIL", "PASS") == "不符"


def test_classify_stage_accepts_any_stage_that_carries_the_verdict():
    actual = {"verdict": "FAIL",
              "stages": {"型号一致性": "PASS", "板载晶振": "FAIL", "引脚占用与复用": "FAIL"},
              "deciding_stage": "板载晶振"}
    assert pl.classify_stage("板载晶振", actual) == "相符"
    assert pl.classify_stage("引脚占用与复用", actual) == "相符"  # 同一总判决的另一条腿
    assert pl.classify_stage("型号一致性", actual) == "不符"
    assert pl.classify_stage("NONE", actual) == "不符"
    assert pl.classify_stage(None, actual) == "未作答"


def test_classify_stage_none_matches_pass():
    actual = {"verdict": "PASS", "stages": {"型号一致性": "PASS"}, "deciding_stage": "NONE"}
    assert pl.classify_stage("NONE", actual) == "相符"
    assert pl.classify_stage("型号一致性", actual) == "不符"


def test_run_ledger_records_both_roles_and_flags_overconfidence():
    payload = {"verdict": "PASS", "deciding_stage": "NONE"}
    router = FakeRouter(payload)
    entries, out_dir = pl.run_ledger([case_dir("case_m_crystal_mismatch")], router, None)
    assert out_dir is None
    assert {e["vendor"] for e in entries} == {"deepseek", "minimax"}
    assert router.calls == ["deepseek", "minimax"]
    summary = pl.summarize(entries)
    assert summary["overconfident"] and summary["overconfident"][0]["actual"] == "FAIL"


def test_run_ledger_keeps_going_when_one_role_fails():
    router = FakeRouter({"verdict": "PASS", "deciding_stage": "NONE"}, fail_role="minimax")
    entries, _ = pl.run_ledger([case_dir("case_g_real_hold")], router, None)
    assert len(entries) == 2
    assert entries[1]["error"] and "假路由" in entries[1]["error"]
    assert entries[0]["error"] is None


def test_render_lists_vendors_and_boundaries():
    entries, _ = pl.run_ledger([case_dir("case_g_real_hold")],
                               FakeRouter({"verdict": "PASS", "deciding_stage": "NONE"}), None)
    text = pl.render(entries)
    assert "按厂商" in text and "逐案例" in text
    assert "MiniMax-M4" in text  # 边界说明里写了 8 环节任务为什么没做
    assert "不影响任何判决" in text


def test_ask_merges_extra_body(monkeypatch):
    """predict_ledger 用 extra_body 关掉 DeepSeek 的思考，路由层要把它带进 payload。"""
    captured = {}

    def transport(url, headers, payload, timeout):
        captured.update(payload)
        return 200, {"model": "fake", "choices": [{"message": {"content": "{}"}}]}

    monkeypatch.setattr(model_router, "load_api_key", lambda provider: "test-key")
    router = model_router.ModelRouter(transport=transport)
    router.ask("architect", "hi", max_tokens=10, extra_body={"thinking": {"type": "disabled"}})
    assert captured["thinking"] == {"type": "disabled"}


# ------------------------------------------------------------ 逐环节模式

def test_aggregate_follows_gate_rules():
    assert pl.aggregate({name: "PASS" for name in pl.STAGES}) == "PASS"
    stages = {name: "PASS" for name in pl.STAGES}
    stages["固件体积"] = "PENDING"
    assert pl.aggregate(stages) == "PENDING"
    stages["固件体积"] = "FAIL"
    assert pl.aggregate(stages) == "FAIL"
    assert pl.aggregate({name: "SKIPPED" for name in pl.STAGES}) is None


def test_compare_stages_with_all_correct():
    actual = {"verdict": "FAIL",
              "stages": {"型号一致性": "PASS", "板载晶振": "FAIL", "固件体积": "PASS"},
              "deciding_stage": "板载晶振"}
    pred = {"stages": {"型号一致性": "PASS", "板载晶振": "FAIL", "固件体积": "PASS"}}
    out = pl.compare_stages(pred, actual)
    assert [r["result"] for r in out["stages"]] == ["相符", "相符", "相符"]
    assert out["verdict"] == {"predicted": "FAIL", "actual": "FAIL", "result": "相符"}


def test_compare_stages_flags_overconfidence():
    actual = {"verdict": "PENDING",
              "stages": {"型号一致性": "PENDING", "固件体积": "PASS"},
              "deciding_stage": "型号一致性"}
    out = pl.compare_stages({"stages": {"型号一致性": "PASS", "固件体积": "PASS"}}, actual)
    assert out["stages"][0]["result"] == "过度自信"
    assert out["verdict"]["result"] == "过度自信"


def test_stage_mode_run_uses_tool_verdict():
    payload = {"stages": {name: "PASS" for name in pl.STAGES}}
    payload["stages"]["板载晶振"] = "FAIL"
    router = FakeRouter(payload)
    entries, _ = pl.run_ledger([case_dir("case_m_crystal_mismatch")], router, None, None, "stages")
    assert len(entries) == 2
    assert entries[0]["predicted_verdict"] == "FAIL"      # 工具合成，不采信模型的总判决
    assert entries[0]["comparison"]["verdict"]["result"] == "相符"
    assert all(r["result"] == "相符" for r in entries[0]["comparison"]["stages"])


def test_stage_render_has_vendor_table():
    payload = {"stages": {name: "PASS" for name in pl.STAGES}}
    entries, _ = pl.run_ledger([case_dir("case_g_real_hold")], FakeRouter(payload), None, None, "stages")
    text = pl.render_stages(entries)
    assert "逐环节台账" in text and "合成总判决" in text
    assert "总判决由工具合成" in text
