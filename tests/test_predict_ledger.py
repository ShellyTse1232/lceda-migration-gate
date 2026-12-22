"""predict_ledger.py 的测试：不调网络，用假路由覆盖 prompt、解析、比对与台账。"""

import hashlib
import importlib.util
import json
import threading
import time
from collections import Counter
from pathlib import Path

import pytest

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


# ============================================================ 评测扩展：
# repeat / ablation / cases-dir / both / 并发 / 重试 / 断点续跑 / 统计

FOUR_VENDORS = ["deepseek", "minimax", "glm", "kimi"]


@pytest.fixture
def isolated_providers(monkeypatch, tmp_path):
    """只有内置两家（deepseek / minimax）：不读本机 ~/.dsh/providers.local.json。"""
    monkeypatch.setattr(model_router, "LOCAL_PROVIDERS", tmp_path / "absent-providers.json")
    monkeypatch.setattr(model_router, "CREDENTIALS", tmp_path / "absent-credentials.yaml")
    return ["deepseek", "minimax"]


@pytest.fixture
def four_vendors(monkeypatch, tmp_path):
    """四家假 provider 配置：kimi/minimax 带 timeout 与 max_tokens，glm 走回退默认值。"""
    local = tmp_path / "providers.json"
    local.write_text(json.dumps({
        "glm": {"protocol": "openai", "endpoint": "https://example.test/glm",
                "key_env": "GLM_API_KEY", "model": "glm-test"},
        "kimi": {"protocol": "openai", "endpoint": "https://example.test/kimi",
                 "key_env": "MOONSHOT_API_KEY", "model": "kimi-test",
                 "temperature": 1.0, "max_tokens": 4000, "timeout": 180},
        "minimax": {"protocol": "anthropic", "endpoint": "https://example.test/minimax",
                    "key_env": "MINIMAX_CN_API_KEY", "model": "mm-test",
                    "max_tokens": 4096, "timeout": 180},
    }), encoding="utf-8")
    monkeypatch.setattr(model_router, "LOCAL_PROVIDERS", local)
    monkeypatch.setattr(model_router, "CREDENTIALS", tmp_path / "absent-credentials.yaml")
    return FOUR_VENDORS


def _prompt_case_id(user: str) -> str:
    """从题面里取案例 id（重试后缀不影响）。"""
    body = user.split("案例输入：\n", 1)[1]
    body = body.split(pl.RETRY_SUFFIX, 1)[0]
    return json.loads(body)["case"]["id"]


def _prompt_mode(user: str) -> str:
    head = user.split("案例输入：\n", 1)[0]
    return "stages" if '"stages"' in head else "fields"


def _answer_from_actual(actual: dict) -> dict:
    """用真实门禁结果构造「正确答案」，不手写答案。"""
    return {
        "fields": {"verdict": actual["verdict"], "deciding_stage": actual["deciding_stage"]},
        "stages": {"stages": {name: actual["stages"].get(name, "SKIPPED") for name in pl.STAGES}},
    }


def _answers_for(*names: str) -> dict:
    out = {}
    for name in names:
        out[name] = _answer_from_actual(pl.actual_view(pl.load_case(case_dir(name))))
    return out


class _Result:
    def __init__(self, text, vendor="fake", model=None, usage=None, latency_ms=None, record_path=None):
        self.text = text
        self.model = model or f"fake-{vendor}"
        self.usage = usage
        self.latency_ms = latency_ms
        self.record_path = record_path


class AnswerRouter:
    """离线假路由：按（案例 × 模式）返回正确答案，并统计并发/调用；不调网。"""

    def __init__(self, answers, fail_vendors=(), sleep=0.0, echo=True):
        self.answers = answers
        self.fail_vendors = set(fail_vendors)
        self.sleep = sleep
        self.echo = echo
        self.calls = []
        self.lock = threading.Lock()
        self.active = 0
        self.max_active = 0
        self.active_by_vendor = {}
        self.max_by_vendor = {}

    def ask_vendor(self, vendor, prompt, system=None, max_tokens=1200, temperature=0.0,
                   extra_body=None, role=None):
        with self.lock:
            self.calls.append(vendor)
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            self.active_by_vendor[vendor] = self.active_by_vendor.get(vendor, 0) + 1
            self.max_by_vendor[vendor] = max(self.max_by_vendor.get(vendor, 0),
                                             self.active_by_vendor[vendor])
        try:
            if self.sleep:
                time.sleep(self.sleep)
            if vendor in self.fail_vendors:
                raise model_router.LlmError(vendor, "HTTP 401", status=401)
            case_id = _prompt_case_id(prompt)
            mode = _prompt_mode(prompt)
            payload = dict(self.answers[case_id][mode])
            if self.echo:
                payload["_echo"] = case_id
                payload["_vendor"] = vendor
            return _Result(json.dumps(payload, ensure_ascii=False), vendor=vendor,
                           usage={"total_tokens": 7}, latency_ms=1)
        finally:
            with self.lock:
                self.active -= 1
                self.active_by_vendor[vendor] -= 1


class ScriptedRouter:
    """按（厂商, 第 n 次调用）执行脚本：返回文本，或抛异常。"""

    def __init__(self, script, sleep=0.0):
        self.script = script
        self.sleep = sleep
        self.calls = []
        self.prompts = []
        self._counts = {}
        self._lock = threading.Lock()

    def ask_vendor(self, vendor, prompt, system=None, max_tokens=1200, temperature=0.0,
                   extra_body=None, role=None):
        with self._lock:
            n = self._counts.get(vendor, 0) + 1
            self._counts[vendor] = n
            self.calls.append(vendor)
            self.prompts.append((vendor, n, prompt))
        if self.sleep:
            time.sleep(self.sleep)
        outcome = self.script(vendor, n, prompt)
        if isinstance(outcome, BaseException):
            raise outcome
        return _Result(outcome, vendor=vendor, usage={"total_tokens": 7}, latency_ms=1)


def _open_recorder(tmp_path, name="runs", label="eval"):
    return model_router.RunRecorder.open(tmp_path / name, label=label)


# ------------------------------------------------------------ repeat 与统计

def test_repeat_three_entries_and_consistency_summary(isolated_providers):
    names = ["case_m_crystal_mismatch", "case_g_real_hold"]
    answers = _answers_for(*names)
    router = AnswerRouter(answers)
    entries, out_dir = pl.run_ledger([case_dir(n) for n in names], router, None,
                                     ["deepseek", "minimax"], "fields", repeat=3)
    assert out_dir is None
    assert len(entries) == 2 * 2 * 3
    assert len({pl.entry_key(e) for e in entries}) == len(entries)
    for case_name in names:
        for vendor in ("deepseek", "minimax"):
            reps = sorted(e["repeat"] for e in entries
                          if e["case"] == case_name and e["vendor"] == vendor)
            assert reps == [1, 2, 3]
    assert all(e["error"] is None and e["comparison"]["verdict"]["result"] == "相符"
               for e in entries)
    assert {e["mode"] for e in entries} == {"fields"}
    assert {e["ablation"] for e in entries} == {"none"}

    rc = pl.repeat_consistency(entries)
    assert rc["groups"] == 4
    assert rc["same"] == 4
    assert rc["all_correct"] == 4
    assert rc["sway"] == []
    assert rc["by_vendor"]["deepseek"] == {"groups": 2, "same": 2, "all_correct": 2, "sway": 0}
    assert rc["by_vendor"]["minimax"] == {"groups": 2, "same": 2, "all_correct": 2, "sway": 0}

    summary = pl.summarize(entries)
    assert summary["total"] == len(entries) * 2
    assert summary["verdict"]["相符"] == len(entries)

    text = pl.render_ledger(entries)
    assert "重复一致率" in text and "同判" in text and "全对" in text and "摇摆" in text
    assert "模式：两字段" in text


def test_wilson_interval_and_repeat_sway_helpers():
    lo, hi = pl.wilson_interval(8, 10)
    assert lo == pytest.approx(0.4902, abs=0.002)
    assert hi == pytest.approx(0.9433, abs=0.002)
    lo, hi = pl.wilson_interval(0, 10)
    assert lo == 0.0
    assert hi == pytest.approx(0.2775, abs=0.002)
    lo, hi = pl.wilson_interval(10, 10)
    assert lo == pytest.approx(0.7223, abs=0.003)
    assert hi == 1.0
    assert pl.wilson_interval(0, 0) == (0.0, 1.0)

    def ent(case, vendor, repeat, predicted, result="相符", error=None):
        return {"case": case, "vendor": vendor, "mode": "fields", "repeat": repeat,
                "ablation": "none", "predicted_verdict": predicted, "error": error,
                "comparison": None if error else {
                    "verdict": {"predicted": predicted, "actual": "PASS", "result": result},
                    "stage": {"predicted": "NONE", "actual": "NONE", "result": result}}}

    entries = [
        ent("x", "v1", 1, "PASS"), ent("x", "v1", 2, "PASS"), ent("x", "v1", 3, "PASS"),
        ent("y", "v1", 1, "FAIL", "不符"), ent("y", "v1", 2, "PASS"), ent("y", "v1", 3, "PASS"),
        ent("z", "v2", 1, None, error="ValueError: 空响应"),
        ent("z", "v2", 2, None, error="ValueError: 空响应"),
        ent("z", "v2", 3, None, error="ValueError: 空响应"),
        ent("w", "v2", 1, "PASS"), ent("w", "v2", 2, None, error="ValueError: 空响应"),
        ent("w", "v2", 3, "PASS"),
    ]
    rc = pl.repeat_consistency(entries)
    assert rc["groups"] == 4
    assert rc["same"] == 1                      # 只有 x 全作答且同判
    assert rc["all_correct"] == 1
    assert {(s["case"], s["vendor"]) for s in rc["sway"]} == {("y", "v1"), ("w", "v2")}
    assert rc["by_vendor"]["v1"] == {"groups": 2, "same": 1, "all_correct": 1, "sway": 1}
    assert rc["by_vendor"]["v2"] == {"groups": 2, "same": 0, "all_correct": 0, "sway": 1}
    # 全未作答既不算同判，也不算摇摆
    row_z = [r for r in rc["rows"] if r["case"] == "z"][0]
    assert row_z["same"] is False and row_z["sway"] is False and row_z["all_correct"] is False


# ------------------------------------------------------------ 消融题面

def test_no_evidence_prompt_drops_elf_sections_and_pin_capabilities():
    case = pl.load_case(case_dir("case_g_real_hold"))
    full = pl.visible_input(case)
    abl = pl.visible_input(case, "no-evidence")

    # 完整证据：ELF 段表 + 计量口径 + 引脚能力都在
    assert full["elf"]["present"] is True
    assert full["elf"]["sections"] and "rule" in full["elf"]
    assert full["pin_capabilities"]["PD1"] and full["pin_capabilities"]["PD0"]
    # 消融：ELF 只留 present；引脚能力每脚置 null；其余输入一字不改
    assert abl["elf"] == {"present": True}
    assert abl["pin_capabilities"] == {"PD0": None, "PD1": None}
    for key in ("case", "constraints", "board", "firmware", "device"):
        assert full[key] == abl[key], f"{key} 不应被消融改动"

    system_full, user_full = pl.build_prompt(case)
    system_abl, user_abl = pl.build_prompt(case, "no-evidence")
    assert system_full == system_abl == pl.RULES      # 规则不变
    assert user_full != user_abl
    assert pl.router_mod.prompt_sha256(system_full, user_full) != \
        pl.router_mod.prompt_sha256(system_abl, user_abl)

    payload_full = json.loads(user_full.split("案例输入：\n", 1)[1])
    payload_abl = json.loads(user_abl.split("案例输入：\n", 1)[1])
    assert "sections" in payload_full["elf"] and "rule" in payload_full["elf"]
    assert payload_abl["elf"] == {"present": True}
    assert payload_abl["pin_capabilities"] == {"PD0": None, "PD1": None}

    # 逐环节模式同样变化
    s2, u2 = pl.build_stage_prompt(case)
    s3, u3 = pl.build_stage_prompt(case, "no-evidence")
    assert s2 == s3 == pl.RULES
    assert pl.router_mod.prompt_sha256(s2, u2) != pl.router_mod.prompt_sha256(s3, u3)

    # 没有 ELF 的案例：presence=false，不凭空造段表
    case_a = pl.load_case(case_dir("case_a"))
    assert pl.visible_input(case_a, "no-evidence")["elf"] == {"present": False}
    with pytest.raises(ValueError):
        pl.visible_input(case, "no-such-ablation")


def test_ablation_entries_prompt_sha_and_ledger_outputs(isolated_providers, tmp_path):
    name = "case_m_crystal_mismatch"
    answers = _answers_for(name)
    case = pl.load_case(case_dir(name))
    full_sha = pl.router_mod.prompt_sha256(*pl.build_prompt(case))
    abl_sha = pl.router_mod.prompt_sha256(*pl.build_prompt(case, "no-evidence"))
    assert full_sha != abl_sha

    run_dir = tmp_path / "runs" / "ablation-eval"
    recorder = _open_recorder(tmp_path, name="runs/ablation-eval")
    entries, out_dir = pl.run_ledger([case_dir(name)], AnswerRouter(answers), recorder,
                                     ["deepseek"], "fields", ablation="no-evidence", tag="eval")
    assert out_dir == str(run_dir)
    assert len(entries) == 1
    e_abl = entries[0]
    assert e_abl["ablation"] == "no-evidence"
    assert e_abl["tag"] == "eval"
    assert e_abl["prompt_sha256"] == abl_sha
    assert e_abl["attempts"] == 1 and e_abl["error"] is None
    assert e_abl["actual"]["verdict"] == "FAIL"

    ledger = json.loads((run_dir / "ledger.json").read_text(encoding="utf-8"))
    assert ledger["meta"]["ablation"] == "no-evidence"
    assert ledger["meta"]["ablations"] == ["no-evidence"]
    assert ledger["meta"]["tag"] == "eval"
    assert ledger["meta"]["entry_count"] == 1
    assert "评测批次" in (run_dir / "LEDGER.md").read_text(encoding="utf-8")

    # 同一个 run-dir 再跑完整证据（none）：键不同 → 追加，不覆盖
    recorder2 = _open_recorder(tmp_path, name="runs/ablation-eval")
    entries2, _ = pl.run_ledger([case_dir(name)], AnswerRouter(answers), recorder2,
                                ["deepseek"], "fields", ablation="none", tag="eval")
    assert len(entries2) == 2
    by_ab = {e["ablation"]: e for e in entries2}
    assert set(by_ab) == {"none", "no-evidence"}
    assert by_ab["none"]["prompt_sha256"] == full_sha
    assert by_ab["no-evidence"]["prompt_sha256"] == abl_sha

    ledger = json.loads((run_dir / "ledger.json").read_text(encoding="utf-8"))
    assert ledger["meta"]["ablations"] == ["none", "no-evidence"]
    assert ledger["meta"]["entry_count"] == 2
    # 本次调用口径是 none，但 entries 里两种消融都在；meta 顶层 case_ids 覆盖全部
    assert ledger["meta"]["ablation"] == "none"
    assert ledger["meta"]["invocation"]["ablation"] == "none"
    md = (run_dir / "LEDGER.md").read_text(encoding="utf-8")
    assert "消融（完整证据 vs 无证据）" in md
    assert "评测批次" in md and "模式：两字段" in md


def test_ablation_summary_matches_common_cases_and_repeats():
    """消融只比共同案例子集，重复数取两边较小值（完整 3 次 / 无证据 2 次 → 各取 2 次）。"""
    def ent(case, repeat, ablation, ok):
        result = "相符" if ok else "不符"
        return {"case": case, "vendor": "deepseek", "mode": "fields", "repeat": repeat,
                "ablation": ablation, "predicted_verdict": "PASS" if ok else "FAIL", "error": None,
                "comparison": {
                    "verdict": {"predicted": "PASS" if ok else "FAIL", "actual": "PASS", "result": result},
                    "stage": {"predicted": "NONE", "actual": "NONE", "result": result}}}

    entries = [
        # 完整证据：c1 三次（对/错/对），c2 三次（全对）
        ent("c1", 1, "none", True), ent("c1", 2, "none", False), ent("c1", 3, "none", True),
        ent("c2", 1, "none", True), ent("c2", 2, "none", True), ent("c2", 3, "none", True),
        # 无证据：c1 两次（错/对），c3 不在完整证据里 → 不进共同子集
        ent("c1", 1, "no-evidence", False), ent("c1", 2, "no-evidence", True),
        ent("c3", 1, "no-evidence", True),
    ]
    ab = pl.ablation_summary(entries)
    assert len(ab["rows"]) == 1
    row = ab["rows"][0]
    assert row["cases"] == 1 and row["repeats"] == 2       # 只有 c1；重复取 min(3,2)=2
    assert row["full"] == {"k": 1, "n": 2, "rate": 0.5, "ci": pl.wilson_interval(1, 2)}
    assert row["no_evidence"] == {"k": 1, "n": 2, "rate": 0.5, "ci": pl.wilson_interval(1, 2)}
    assert row["delta"] == 0.0
    md = pl.render_ledger(entries)
    assert "消融（完整证据 vs 无证据）" in md
    assert "共同子集" in md and "1 案 × 2 次" in md


# ------------------------------------------------------------ cases-dir

def _write_alt_case(alt: Path, new_id: str, source: str) -> Path:
    """在临时 cases 目录里放一个薄封装案例：路径指向原案例的绝对路径。"""
    dest = alt / new_id
    dest.mkdir(parents=True, exist_ok=True)
    spec = json.loads((case_dir(source) / "case.json").read_text(encoding="utf-8"))
    out = dict(spec)
    for key in ("constraints", "old", "new", "elf", "device"):
        if spec.get(key):
            p = (case_dir(source) / spec[key]).resolve()
            if p.exists():
                out[key] = str(p)
    out["title"] = f"alt {new_id}"
    (dest / "case.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest


def test_cases_dir_loads_alternative_directory_and_dry_run(tmp_path, capsys, isolated_providers):
    alt = tmp_path / "alt_cases"
    _write_alt_case(alt, "case_alt_g", "case_g_real_hold")
    _write_alt_case(alt, "case_alt_m", "case_m_crystal_mismatch")
    _write_alt_case(alt, "case_alt_a", "case_a")

    dirs = pl.case_dirs(alt)
    assert [d.name for d in dirs] == ["case_alt_a", "case_alt_g", "case_alt_m"]
    loaded = pl.load_case(alt / "case_alt_g")
    assert loaded["id"] == "case_alt_g"
    assert pl.actual_view(loaded)["verdict"] == "PASS"
    assert pl.actual_view(pl.load_case(alt / "case_alt_m"))["verdict"] == "FAIL"
    # 默认仍是 cases/；A–T 门禁案例都在
    default_ids = {d.name for d in pl.case_dirs()}
    assert {"case_a", "case_g_real_hold", "case_t_stale_source"} <= default_ids

    rc = pl.main(["--cases-dir", str(alt), "--cases", "case_alt_g,case_alt_m",
                  "--mode", "both", "--ablation", "no-evidence", "--dry-run"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "case_alt_g" in out and "case_alt_m" in out
    assert "mode=fields" in out and "mode=stages" in out
    assert "ablation=no-evidence" in out and "sha256=" in out

    assert pl.main(["--cases-dir", str(tmp_path / "nope"), "--dry-run"]) == 2
    assert pl.main(["--cases-dir", str(alt), "--cases", "case_nope", "--dry-run"]) == 2
    assert pl.default_cli_vendors() == ["deepseek", "minimax"]


def test_cli_uses_alt_cases_dir_and_writes_ledger(tmp_path, capsys, monkeypatch, isolated_providers):
    alt = tmp_path / "alt_cases"
    _write_alt_case(alt, "case_alt_g", "case_g_real_hold")
    _write_alt_case(alt, "case_alt_m", "case_m_crystal_mismatch")
    answers = {
        "case_alt_g": _answer_from_actual(pl.actual_view(pl.load_case(case_dir("case_g_real_hold")))),
        "case_alt_m": _answer_from_actual(pl.actual_view(pl.load_case(case_dir("case_m_crystal_mismatch")))),
    }
    created = []

    def factory(recorder=None, timeout=120.0, transport=None):
        router = AnswerRouter(answers)
        created.append(router)
        return router

    monkeypatch.setattr(model_router, "ModelRouter", factory)
    runs_root = tmp_path / "runs"
    rc = pl.main(["--cases-dir", str(alt), "--cases", "case_alt_g,case_alt_m",
                  "--vendors", "deepseek", "--mode", "fields", "--run", str(runs_root)])
    capsys.readouterr()
    assert rc == 0
    run_dirs = list(runs_root.iterdir())
    assert len(run_dirs) == 1 and run_dirs[0].name.endswith("-predict-ledger")
    ledger = json.loads((run_dirs[0] / "ledger.json").read_text(encoding="utf-8"))
    assert ledger["meta"]["cases_dir"] == str(alt)
    assert ledger["meta"]["case_ids"] == ["case_alt_g", "case_alt_m"]
    assert ledger["meta"]["vendors"] == ["deepseek"]
    assert ledger["meta"]["label"] == "predict-ledger"
    assert {e["case"] for e in ledger["entries"]} == {"case_alt_g", "case_alt_m"}
    assert all(e["actual"]["verdict"] in ("PASS", "FAIL", "PENDING") for e in ledger["entries"])
    assert (run_dirs[0] / "LEDGER.md").is_file()
    assert len(created) == 1 and len(created[0].calls) == 2


# ------------------------------------------------------------ both 模式

def test_run_ledger_both_modes_uses_tool_verdict_and_renders_both(isolated_providers):
    names = ["case_a", "case_g_real_hold", "case_d_fit"]
    answers = _answers_for(*names)
    router = AnswerRouter(answers)
    entries, out_dir = pl.run_ledger([case_dir(n) for n in names], router, None,
                                     ["deepseek", "minimax"], "both")
    assert out_dir is None
    assert len(entries) == 3 * 2 * 2
    assert router.calls.count("deepseek") == 6 and router.calls.count("minimax") == 6
    by_key = {(e["case"], e["vendor"], e["mode"]): e for e in entries}
    for name in names:
        actual = pl.actual_view(pl.load_case(case_dir(name)))
        for vendor in ("deepseek", "minimax"):
            fields = by_key[(name, vendor, "fields")]
            stages = by_key[(name, vendor, "stages")]
            assert set(fields["comparison"]) == {"verdict", "stage"}
            assert set(stages["comparison"]) == {"stages", "verdict"}
            assert fields["comparison"]["verdict"]["result"] == "相符"
            assert stages["comparison"]["verdict"]["result"] == "相符"
            assert all(r["result"] == "相符" for r in stages["comparison"]["stages"])
            assert stages["predicted_verdict"] == actual["verdict"]   # 工具合成，不采信模型
            assert fields["prompt_sha256"] != stages["prompt_sha256"]

    text = pl.render_ledger(entries)
    assert "评测批次" in text
    assert "模式：两字段" in text and "模式：逐环节" in text
    assert "按厂商" in text and "逐案例" in text
    assert "合成总判决" in text and "总判决由工具合成" in text
    assert "不影响任何判决" in text and "MiniMax-M4" in text
    # 单模式渲染仍只挑各自模式的条目
    assert "逐环节" not in pl.render([e for e in entries if e["mode"] == "fields"]).replace(
        "8 环节", "")
    meta = pl.build_meta(entries, {"cases_dir": "cases", "mode": "both",
                                   "modes": ["fields", "stages"], "repeat": 1,
                                   "ablation": "none", "vendors": ["deepseek", "minimax"],
                                   "tag": "unit"})
    assert meta["modes"] == ["fields", "stages"] and meta["mode"] == "both"
    assert meta["repeat"] == 1 and meta["ablation"] == "none"
    assert meta["case_ids"] == sorted(names) and meta["tag"] == "unit"


# ------------------------------------------------------------ 断点续跑

def test_run_dir_resume_skips_completed_and_retries_failed(isolated_providers, tmp_path):
    names = ["case_m_crystal_mismatch", "case_g_real_hold"]
    answers = _answers_for(*names, "case_q_sample_point_ok")
    paths = [case_dir(n) for n in names]
    run_dir = tmp_path / "runs" / "resume-eval"

    rec1 = _open_recorder(tmp_path, name="runs/resume-eval")
    r1 = AnswerRouter(answers)
    entries1, _ = pl.run_ledger(paths, r1, rec1, ["deepseek", "minimax"], "fields",
                                repeat=2, tag="eval")
    assert len(entries1) == 8 and len(r1.calls) == 8
    assert len((run_dir / "entries.jsonl").read_text(encoding="utf-8").splitlines()) == 8

    # 第二次：全跳过，不调模型，不重复落盘
    rec2 = _open_recorder(tmp_path, name="runs/resume-eval")
    r2 = AnswerRouter(answers)
    entries2, _ = pl.run_ledger(paths, r2, rec2, ["deepseek", "minimax"], "fields",
                                repeat=2, tag="eval")
    assert r2.calls == []
    assert len(entries2) == 8
    assert len((run_dir / "entries.jsonl").read_text(encoding="utf-8").splitlines()) == 8
    assert len(json.loads((run_dir / "ledger.json").read_text(encoding="utf-8"))["entries"]) == 8

    # 加一个案例：只补缺失的 4 条
    rec3 = _open_recorder(tmp_path, name="runs/resume-eval")
    r3 = AnswerRouter(answers)
    entries3, _ = pl.run_ledger(paths + [case_dir("case_q_sample_point_ok")], r3, rec3,
                                ["deepseek", "minimax"], "fields", repeat=2, tag="eval")
    assert len(r3.calls) == 4
    assert len(entries3) == 12
    assert len({pl.entry_key(e) for e in entries3}) == 12
    assert len((run_dir / "entries.jsonl").read_text(encoding="utf-8").splitlines()) == 12
    ledger = json.loads((run_dir / "ledger.json").read_text(encoding="utf-8"))
    assert ledger["meta"]["case_ids"] == sorted(names + ["case_q_sample_point_ok"])
    assert ledger["meta"]["repeat"] == 2 and ledger["meta"]["entry_count"] == 12

    # 失败条目默认也跳过（避免每次续跑重复烧失败条目）；--retry-errors 才重试
    fail_dir = tmp_path / "runs" / "fail-eval"
    one = [case_dir("case_m_crystal_mismatch")]
    rec_a = model_router.RunRecorder.open(fail_dir, label="eval")
    r_fail = AnswerRouter(answers, fail_vendors={"minimax"})
    first, _ = pl.run_ledger(one, r_fail, rec_a, ["deepseek", "minimax"], "fields")
    assert len(first) == 2
    bad = [e for e in first if e["error"]]
    assert len(bad) == 1 and bad[0]["vendor"] == "minimax"
    assert bad[0]["attempts"] == 1 and "HTTP 401" in bad[0]["error"]
    assert r_fail.calls == ["deepseek", "minimax"]

    rec_b = model_router.RunRecorder.open(fail_dir, label="eval")
    r_skip = AnswerRouter(answers)
    skipped, _ = pl.run_ledger(one, r_skip, rec_b, ["deepseek", "minimax"], "fields")
    assert r_skip.calls == []                 # 默认：成功与失败都跳过，不再烧失败条目
    assert len(skipped) == 2
    assert [e["vendor"] for e in skipped if e["error"]] == ["minimax"]
    assert len((fail_dir / "entries.jsonl").read_text(encoding="utf-8").splitlines()) == 2

    rec_c = model_router.RunRecorder.open(fail_dir, label="eval")
    r_ok = AnswerRouter(answers)
    second, _ = pl.run_ledger(one, r_ok, rec_c, ["deepseek", "minimax"], "fields",
                              retry_errors=True)
    assert r_ok.calls == ["minimax"]          # deepseek 成功被跳过；minimax 失败用 --retry-errors 重试
    assert len(second) == 2
    assert all(e["error"] is None for e in second)
    assert len({pl.entry_key(e) for e in second}) == 2
    loaded = pl.load_existing_entries(fail_dir)
    assert len(loaded) == 2 and all(e["error"] is None for e in loaded)
    assert len((fail_dir / "entries.jsonl").read_text(encoding="utf-8").splitlines()) == 3


def test_load_existing_entries_recovers_from_entries_jsonl_and_old_ledgers(tmp_path, isolated_providers):
    answers = _answers_for("case_m_crystal_mismatch")
    run_dir = tmp_path / "runs" / "crash-eval"
    rec = model_router.RunRecorder.open(run_dir, label="eval")
    pl.run_ledger([case_dir("case_m_crystal_mismatch")], AnswerRouter(answers), rec,
                  ["deepseek", "minimax"], "fields")
    good = pl.load_existing_entries(run_dir)
    assert len(good) == 2

    # 模拟崩溃：ledger.json 丢了/坏了，entries.jsonl 末尾有半行
    (run_dir / "ledger.json").unlink()
    with (run_dir / "entries.jsonl").open("a", encoding="utf-8") as fh:
        fh.write('{"case": "half-written"\n')
    recovered = pl.load_existing_entries(run_dir)
    assert {pl.entry_key(e) for e in recovered} == {pl.entry_key(e) for e in good}
    (run_dir / "ledger.json").write_text("{not json", encoding="utf-8")
    assert len(pl.load_existing_entries(run_dir)) == 2

    # 续跑：已恢复的条目被跳过，ledger.json 被重写为合法 JSON
    rec2 = model_router.RunRecorder.open(run_dir, label="eval")
    router = AnswerRouter(answers)
    entries, _ = pl.run_ledger([case_dir("case_m_crystal_mismatch")], router, rec2,
                               ["deepseek", "minimax"], "fields")
    assert router.calls == []
    assert len(entries) == 2
    ledger = json.loads((run_dir / "ledger.json").read_text(encoding="utf-8"))
    assert ledger["meta"]["entry_count"] == 2

    # 旧单次 run 条目（无 mode/repeat/ablation）按 comparison 形状与 run.json label 推断
    old_dir = tmp_path / "runs" / "old-stages"
    old_dir.mkdir(parents=True)
    (old_dir / "run.json").write_text(json.dumps({"label": "predict-ledger-stages"}), encoding="utf-8")
    old_entries = [
        {"case": "case_g_real_hold", "vendor": "deepseek", "model": "m",
         "predicted_verdict": "PASS", "actual": {"verdict": "PASS", "stages": {}, "deciding_stage": "NONE"},
         "comparison": {"stages": [{"stage": "型号一致性", "predicted": "PASS", "actual": "PASS", "result": "相符"}],
                        "verdict": {"predicted": "PASS", "actual": "PASS", "result": "相符"}},
         "error": None, "raw": None},
        {"case": "case_m_crystal_mismatch", "vendor": "kimi", "model": None,
         "predicted_verdict": None, "actual": {"verdict": "FAIL", "stages": {}, "deciding_stage": "板载晶振"},
         "comparison": None, "error": "ValueError: 空响应", "raw": ""},
    ]
    (old_dir / "ledger.json").write_text(
        json.dumps({"generated_at": "2026-12-14T00:00:00+00:00", "entries": old_entries},
                   ensure_ascii=False), encoding="utf-8")
    loaded = pl.load_existing_entries(old_dir)
    by_case = {e["case"]: e for e in loaded}
    assert by_case["case_g_real_hold"]["mode"] == "stages"
    assert by_case["case_m_crystal_mismatch"]["mode"] == "stages"   # error 条目靠 run.json label 推断
    assert all(e["repeat"] == 1 and e["ablation"] == "none" for e in loaded)


# ------------------------------------------------------------ 并发

def test_concurrency_completes_entries_without_crosstalk(four_vendors):
    names = ["case_a", "case_g_real_hold", "case_m_crystal_mismatch", "case_q_sample_point_ok"]
    answers = _answers_for(*names)
    expected = {n: pl.actual_view(pl.load_case(case_dir(n)))["verdict"] for n in names}
    paths = [case_dir(n) for n in names]

    router = AnswerRouter(answers, sleep=0.02, echo=True)
    entries, _ = pl.run_ledger(paths, router, None, FOUR_VENDORS, "both", repeat=2,
                               concurrency=4, vendor_concurrency={"kimi": 2})
    assert len(entries) == 64
    assert len({pl.entry_key(e) for e in entries}) == 64
    assert len(router.calls) == 64
    assert router.max_active <= 4
    assert router.max_by_vendor.get("kimi", 0) <= 2
    assert Counter(e["vendor"] for e in entries) == {v: 16 for v in FOUR_VENDORS}
    for e in entries:
        assert e["error"] is None
        assert e["prediction"]["_echo"] == e["case"]        # 请求与条目没串
        assert e["prediction"]["_vendor"] == e["vendor"]
        assert e["actual"]["verdict"] == expected[e["case"]]
        assert e["predicted_verdict"] == expected[e["case"]]
        assert e["comparison"]["verdict"]["result"] == "相符"

    # 默认 Kimi 限 1：同一厂商的调用不重叠
    paths2 = [case_dir("case_g_real_hold"), case_dir("case_m_crystal_mismatch")]
    router2 = AnswerRouter(answers, sleep=0.02, echo=True)
    entries2, _ = pl.run_ledger(paths2, router2, None, ["kimi", "deepseek"], "fields",
                                repeat=2, concurrency=4)
    assert len(entries2) == 8
    assert router2.max_by_vendor["kimi"] == 1
    assert router2.max_active <= 4
    assert router2.calls.count("kimi") == 4

    # --vendor-concurrency kimi=2 覆盖：Kimi 能并发到 2，但不超 2
    router3 = AnswerRouter(answers, sleep=0.03, echo=True)
    entries3, _ = pl.run_ledger(paths, router3, None, ["kimi"], "fields", repeat=2,
                                concurrency=4, vendor_concurrency={"kimi": 2})
    assert len(entries3) == 8
    assert router3.max_by_vendor["kimi"] == 2
    assert router3.max_active <= 4
    assert all(e["error"] is None and e["prediction"]["_echo"] == e["case"] for e in entries3)

    # kimi=4（lead 提高 Kimi 并发用）：厂商上限可到 4，但总并发仍不超 --concurrency
    router4 = AnswerRouter(answers, sleep=0.03, echo=True)
    entries4, _ = pl.run_ledger(paths, router4, None, ["kimi"], "fields", repeat=2,
                                concurrency=6, vendor_concurrency={"kimi": 4})
    assert len(entries4) == 8
    assert router4.max_by_vendor["kimi"] == 4
    assert router4.max_active <= 6

    router5 = AnswerRouter(answers, sleep=0.02, echo=True)
    entries5, _ = pl.run_ledger(paths, router5, None, FOUR_VENDORS, "fields", repeat=2,
                                concurrency=5, vendor_concurrency={"kimi": 4})
    assert len(entries5) == 4 * 4 * 2
    assert router5.max_by_vendor.get("kimi", 0) <= 4
    assert router5.max_active <= 5
    assert all(e["error"] is None and e["prediction"]["_echo"] == e["case"] for e in entries5)


def test_concurrent_real_recorder_unique_records_and_provider_settings(four_vendors, tmp_path, monkeypatch):
    """真实 ModelRouter + 假 transport + 真 RunRecorder：并发下记录不冲突、不丢条目。"""
    names = ["case_g_real_hold", "case_m_crystal_mismatch", "case_q_sample_point_ok"]
    answers = _answers_for(*names)
    for env in ("DEEPSEEK_API_KEY", "MINIMAX_CN_API_KEY", "GLM_API_KEY", "MOONSHOT_API_KEY"):
        monkeypatch.setenv(env, "sk-test")

    def transport(url, headers, payload, timeout):
        if "minimax" in url:
            prompt = payload["messages"][0]["content"]
            text = json.dumps(answers[_prompt_case_id(prompt)][_prompt_mode(prompt)],
                              ensure_ascii=False)
            return 200, {"model": "mm-test", "content": [{"type": "text", "text": text}],
                         "usage": {"input_tokens": 10, "output_tokens": 5}}
        prompt = payload["messages"][-1]["content"]
        text = json.dumps(answers[_prompt_case_id(prompt)][_prompt_mode(prompt)],
                          ensure_ascii=False)
        return 200, {"model": "fake", "choices": [{"message": {"content": text}}],
                     "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}

    recorder = model_router.RunRecorder.create(tmp_path / "runs", label="eval")
    router = model_router.ModelRouter(recorder=recorder, transport=transport)
    entries, out_dir = pl.run_ledger(
        [case_dir(n) for n in names], router, recorder, FOUR_VENDORS, "both",
        repeat=2, concurrency=6, vendor_concurrency={"kimi": 2})
    assert out_dir == str(recorder.run_dir)
    assert len(entries) == 3 * 2 * 4 * 2                     # 48 条
    assert len({pl.entry_key(e) for e in entries}) == 48

    expected_cfg = {
        "deepseek": (1200, 120.0, 0.0),
        "glm": (1200, 120.0, 0.0),
        "kimi": (4000, 180.0, 1.0),       # max_tokens/temperature/timeout 来自 provider 配置
        "minimax": (4096, 180.0, 0.0),    # max_tokens/timeout 来自 provider 配置
    }
    for e in entries:
        assert e["error"] is None and e["attempts"] == 1
        assert e["comparison"]["verdict"]["result"] == "相符"
        assert (e["max_tokens"], e["timeout"], e["temperature"]) == expected_cfg[e["vendor"]]
        assert e["record_path"] and not Path(e["record_path"]).is_absolute()
        assert e["record_path"].startswith("llm/")
        record_path = recorder.run_dir / e["record_path"]
        assert record_path.is_file()
        record = json.loads(record_path.read_text(encoding="utf-8"))
        assert record["provider"] == e["vendor"]
        assert record["prompt_sha256"] == e["prompt_sha256"]
        assert record["timeout_s"] == expected_cfg[e["vendor"]][1]
        assert record["max_tokens"] == expected_cfg[e["vendor"]][0]
        assert record["temperature"] == expected_cfg[e["vendor"]][2]
        assert record["response_text"] and "sk-test" not in record_path.read_text(encoding="utf-8")

    llm_files = sorted((recorder.run_dir / "llm").glob("*.json"))
    assert len(llm_files) == 48
    seqs = sorted(int(p.name.split("-", 1)[0]) for p in llm_files)
    assert seqs == list(range(1, 49))
    events = (recorder.run_dir / "events.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(events) == 48 and all(json.loads(line)["kind"] == "llm" for line in events)
    ledger = json.loads((recorder.run_dir / "ledger.json").read_text(encoding="utf-8"))
    assert ledger["meta"]["entry_count"] == 48 and ledger["meta"]["error_count"] == 0
    assert ledger["meta"]["modes"] == ["fields", "stages"]
    assert ledger["meta"]["repeat"] == 2 and ledger["meta"]["vendors"] == FOUR_VENDORS
    assert len((recorder.run_dir / "entries.jsonl").read_text(encoding="utf-8").splitlines()) == 48


# ------------------------------------------------------------ 重试与失败

def test_retry_on_empty_and_parse_errors(isolated_providers):
    name = "case_m_crystal_mismatch"
    answers = _answers_for(name)
    payload = json.dumps(answers[name]["fields"], ensure_ascii=False)
    sequence = ["", "这里没有 JSON", payload]
    router = ScriptedRouter(lambda vendor, n, prompt: sequence[min(n, len(sequence)) - 1])
    entries, _ = pl.run_ledger([case_dir(name)], router, None, ["deepseek"], "fields",
                               max_attempts=3, retry_backoff=0.0)
    entry = entries[0]
    assert entry["attempts"] == 3 and entry["error"] is None
    assert entry["predicted_verdict"] == "FAIL"
    assert entry["comparison"]["verdict"]["result"] == "相符"
    assert len(entry["attempt_errors"]) == 2
    assert "空响应" in entry["attempt_errors"][0]
    assert "响应里没有 JSON 对象" in entry["attempt_errors"][1]
    assert router.calls == ["deepseek", "deepseek", "deepseek"]
    assert entry["raw"] == payload[:600]
    assert entry["usage"] == {"total_tokens": 7}

    # 第一次空响应 → 追加纠错后缀；后续重试沿用同一后缀；entry.prompt_sha256 仍是初始题面
    case = pl.load_case(case_dir(name))
    system, user = pl.build_prompt(case)
    prompts = [p for (_v, _n, p) in router.prompts]
    assert prompts[0] == user
    assert prompts[1] == user + pl.RETRY_SUFFIX
    assert prompts[2] == user + pl.RETRY_SUFFIX
    assert entry["prompt_sha256"] == pl.router_mod.prompt_sha256(system, user)
    assert entry["prompt_sha256"] != pl.router_mod.prompt_sha256(system, user + pl.RETRY_SUFFIX)

    # 逐环节模式同样重试一次后成功，总判决由工具合成
    stages_payload = json.dumps(answers[name]["stages"], ensure_ascii=False)
    router2 = ScriptedRouter(lambda vendor, n, prompt: "" if n == 1 else stages_payload)
    entries2, _ = pl.run_ledger([case_dir(name)], router2, None, ["deepseek"], "stages",
                                max_attempts=3, retry_backoff=0.0)
    e2 = entries2[0]
    assert e2["attempts"] == 2 and e2["error"] is None
    assert e2["predicted_verdict"] == "FAIL"
    assert all(r["result"] == "相符" for r in e2["comparison"]["stages"])


def test_retry_classification_http_and_timeouts(isolated_providers):
    name = "case_m_crystal_mismatch"
    answers = _answers_for(name)
    payload = json.dumps(answers[name]["fields"], ensure_ascii=False)

    def run_with(script, **kwargs):
        router = ScriptedRouter(script)
        kwargs.setdefault("max_attempts", 3)
        kwargs.setdefault("retry_backoff", 0.0)
        entries, _ = pl.run_ledger([case_dir(name)], router, None, ["deepseek"], "fields", **kwargs)
        return entries[0], router

    # 超时 → 重试成功（attempts=2）
    e, r = run_with(lambda v, n, p: TimeoutError("read timed out") if n == 1 else payload)
    assert e["attempts"] == 2 and e["error"] is None and e["predicted_verdict"] == "FAIL"
    assert len(r.calls) == 2

    # 503 → 429 → 成功（attempts=3）
    def script_503_429(v, n, p):
        if n == 1:
            return model_router.LlmError("deepseek", "HTTP 503", status=503)
        if n == 2:
            return model_router.LlmError("deepseek", "HTTP 429", status=429)
        return payload

    e, r = run_with(script_503_429)
    assert e["attempts"] == 3 and e["error"] is None
    assert len(r.calls) == 3 and len(e["attempt_errors"]) == 2

    # 其他 4xx 不重试
    for status in (400, 401, 403, 404, 422):
        e, r = run_with(lambda v, n, p, s=status: model_router.LlmError("deepseek", f"HTTP {s}", status=s))
        assert e["attempts"] == 1 and e["error"] and f"HTTP {status}" in e["error"]
        assert len(r.calls) == 1
        assert e["predicted_verdict"] is None and e["comparison"] is None

    # 缺少密钥 / 配置错误不重试
    e, r = run_with(lambda v, n, p: model_router.LlmError("DEEPSEEK_API_KEY", "缺少密钥：环境变量未设置"))
    assert e["attempts"] == 1 and "缺少密钥" in e["error"] and len(r.calls) == 1

    # 重试分类矩阵（单元级）
    assert pl.is_retryable_error(TimeoutError("x")) is True
    assert pl.is_retryable_error(model_router.LlmError("v", "HTTP 429", status=429)) is True
    assert pl.is_retryable_error(model_router.LlmError("v", "HTTP 500", status=500)) is True
    assert pl.is_retryable_error(model_router.LlmError("v", "HTTP 401", status=401)) is False
    assert pl.is_retryable_error(model_router.LlmError("v", "HTTP 400", status=400)) is False
    assert pl.is_retryable_error(model_router.LlmError("v", "网络不可达：reset")) is True
    assert pl.is_retryable_error(model_router.LlmError("v", "缺少密钥：x")) is False
    assert pl.is_retryable_error(ValueError("空响应")) is True

    # 429/5xx/超时退避，空响应不等
    e, _ = run_with(lambda v, n, p: model_router.LlmError("deepseek", "HTTP 503", status=503)
                    if n == 1 else payload, retry_backoff=0.05)
    assert e["attempts"] == 2 and e["error"] is None
    assert e["elapsed_ms"] >= 40
    e, _ = run_with(lambda v, n, p: "" if n == 1 else payload, retry_backoff=0.5)
    assert e["attempts"] == 2 and e["error"] is None
    assert e["elapsed_ms"] < 400


def test_failure_is_recorded_honestly_not_faked(four_vendors, tmp_path):
    name = "case_m_crystal_mismatch"
    actual = pl.actual_view(pl.load_case(case_dir(name)))

    def script(vendor, n, prompt):
        if vendor == "deepseek":
            return ""                      # 三次都空响应
        return model_router.LlmError(vendor, "HTTP 500", status=500)   # 三次都 5xx

    run_dir = tmp_path / "runs" / "fail-eval"
    recorder = model_router.RunRecorder.open(run_dir, label="eval")
    entries, _ = pl.run_ledger([case_dir(name)], ScriptedRouter(script), recorder,
                               ["deepseek", "minimax"], "fields", max_attempts=3,
                               retry_backoff=0.0, tag="eval")
    assert len(entries) == 2
    by_vendor = {e["vendor"]: e for e in entries}
    for vendor, entry in by_vendor.items():
        assert entry["error"], f"{vendor} 失败必须照实记 error"
        assert entry["attempts"] == 3
        assert entry["predicted_verdict"] is None      # 不补假答案
        assert entry["comparison"] is None
        assert entry["prediction"] is None
        assert entry["actual"] == actual               # actual 仍来自真实 gate.run
        assert entry["record_path"] is None            # 假路由没写记录
        assert len(entry["attempt_errors"]) == 3
    # 空响应也真花了 token：usage 照实保留；异常（没拿到响应）才是 None
    assert by_vendor["deepseek"]["usage"] == {"total_tokens": 7}
    assert by_vendor["minimax"]["usage"] is None
    assert "空响应" in by_vendor["deepseek"]["error"]
    assert "HTTP 500" in by_vendor["minimax"]["error"]

    summary = pl.summarize(entries)
    assert summary["total"] == 4
    assert summary["verdict"]["未作答"] == 2 and summary["verdict"]["相符"] == 0
    assert summary["overconfident"] == []
    text = pl.render(entries)
    assert "未作答的原因" in text and "空响应" in text and "HTTP 500" in text
    assert "（未作答）" in text

    ledger = json.loads((run_dir / "ledger.json").read_text(encoding="utf-8"))
    assert ledger["meta"]["error_count"] == 2 and ledger["meta"]["entry_count"] == 2
    assert "未作答的原因" in (run_dir / "LEDGER.md").read_text(encoding="utf-8")
    assert len((run_dir / "entries.jsonl").read_text(encoding="utf-8").splitlines()) == 2
    loaded = pl.load_existing_entries(run_dir)
    assert len(loaded) == 2 and all(e["error"] for e in loaded)


# ------------------------------------------------------------ CLI：并发/标签/续跑/配置

def test_parse_vendor_concurrency_and_provider_defaults(four_vendors):
    assert pl.parse_vendor_concurrency(None) == {"kimi": 1}
    assert pl.parse_vendor_concurrency("kimi=2,minimax=3") == {"kimi": 2, "minimax": 3}
    assert pl.parse_vendor_concurrency("deepseek=4", default={}) == {"deepseek": 4}
    for bad in ("kimi", "kimi=0", "kimi=x", "=2"):
        with pytest.raises(ValueError):
            pl.parse_vendor_concurrency(bad)
    assert pl.default_vendor_concurrency() == {"kimi": 1}
    assert pl.default_vendors() == ["deepseek", "minimax"]
    assert pl.default_cli_vendors() == ["deepseek", "minimax", "glm", "kimi"]

    # 内置回退 + provider 配置读取
    assert pl._budget_for("deepseek") == 1200
    assert pl._budget_for("glm") == 1200
    assert pl._budget_for("kimi") == 4000          # providers.local 配置
    assert pl._budget_for("minimax") == 4096       # providers.local 配置
    assert pl._budget_for("minimax", 999) == 999   # CLI --max-tokens 覆盖
    router = model_router.ModelRouter()
    assert [pl._timeout_for(router, v) for v in ("deepseek", "glm", "kimi", "minimax")] == \
        [120.0, 120.0, 180.0, 180.0]


def test_cli_eval_batch_both_repeat_tag_and_resume(four_vendors, tmp_path, capsys, monkeypatch):
    names = ["case_g_real_hold", "case_m_crystal_mismatch"]
    answers = _answers_for(*names)
    created = []

    def factory(recorder=None, timeout=120.0, transport=None):
        router = AnswerRouter(answers, sleep=0.01, echo=True)
        created.append(router)
        return router

    monkeypatch.setattr(model_router, "ModelRouter", factory)
    run_dir = tmp_path / "runs" / "cli-eval"
    argv = ["--cases", ",".join(names), "--mode", "both", "--repeat", "2",
            "--concurrency", "3", "--vendor-concurrency", "kimi=2",
            "--ablation", "none", "--tag", "eval", "--run-dir", str(run_dir)]
    rc = pl.main(argv)
    capsys.readouterr()
    assert rc == 0

    assert len(created) == 1
    assert created[0].max_active <= 3
    assert created[0].max_by_vendor.get("kimi", 0) <= 2
    ledger = json.loads((run_dir / "ledger.json").read_text(encoding="utf-8"))
    assert len(ledger["entries"]) == 2 * 4 * 2 * 2          # 32 条
    assert ledger["meta"]["tag"] == "eval"
    assert ledger["meta"]["mode"] == "both" and ledger["meta"]["modes"] == ["fields", "stages"]
    assert ledger["meta"]["repeat"] == 2
    assert ledger["meta"]["vendors"] == FOUR_VENDORS
    assert ledger["meta"]["case_ids"] == sorted(names)
    assert ledger["meta"]["entry_count"] == 32 and ledger["meta"]["error_count"] == 0
    assert ledger["meta"]["invocation"]["concurrency"] == 3
    assert ledger["meta"]["invocation"]["vendor_concurrency"] == {"kimi": 2}
    run_json = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert run_json["label"] == "eval" and run_json["tag"] == "eval"
    md = (run_dir / "LEDGER.md").read_text(encoding="utf-8")
    assert "重复一致率" in md and "模式：两字段" in md and "模式：逐环节" in md
    rows = [json.loads(line) for line in
            (run_dir / "entries.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 32
    assert all(e["attempts"] == 1 and e["error"] is None for e in ledger["entries"])
    assert all(e["comparison"]["verdict"]["result"] == "相符" for e in ledger["entries"])

    # 同一条命令再跑：全部跳过，不调模型，条目不增
    rc2 = pl.main(argv)
    capsys.readouterr()
    assert rc2 == 0
    assert created[1].calls == []
    ledger2 = json.loads((run_dir / "ledger.json").read_text(encoding="utf-8"))
    assert len(ledger2["entries"]) == 32
    assert len((run_dir / "entries.jsonl").read_text(encoding="utf-8").splitlines()) == 32
    assert len(list((run_dir / "llm").glob("*.json"))) == 0      # 假路由不写 llm 记录


def test_cli_labels_auto_run_dir_and_error_exits(isolated_providers, tmp_path, capsys, monkeypatch):
    answers = _answers_for("case_g_real_hold", "case_m_crystal_mismatch")

    def factory(recorder=None, timeout=120.0, transport=None):
        return AnswerRouter(answers)

    monkeypatch.setattr(model_router, "ModelRouter", factory)
    runs1 = tmp_path / "runs1"
    rc = pl.main(["--cases", "case_g_real_hold", "--vendors", "deepseek",
                  "--mode", "both", "--tag", "full", "--run", str(runs1)])
    capsys.readouterr()
    assert rc == 0
    dirs1 = list(runs1.iterdir())
    assert len(dirs1) == 1 and dirs1[0].name.endswith("-eval-full")
    assert len(json.loads((dirs1[0] / "ledger.json").read_text(encoding="utf-8"))["entries"]) == 2

    runs2 = tmp_path / "runs2"
    rc = pl.main(["--cases", "case_g_real_hold", "--vendors", "deepseek",
                  "--mode", "stages", "--run", str(runs2)])
    capsys.readouterr()
    assert rc == 0
    dirs2 = list(runs2.iterdir())
    assert len(dirs2) == 1 and dirs2[0].name.endswith("-predict-ledger-stages")   # 单次旧 label

    runs3 = tmp_path / "runs3"
    rc = pl.main(["--cases", "case_g_real_hold", "--vendors", "deepseek",
                  "--run", str(runs3)])
    capsys.readouterr()
    assert rc == 0
    dirs3 = list(runs3.iterdir())
    assert len(dirs3) == 1 and dirs3[0].name.endswith("-predict-ledger")

    # 参数错误退 2
    assert pl.main(["--cases", "case_g_real_hold", "--vendors", "deepseek",
                    "--vendor-concurrency", "kimi=0", "--run", str(tmp_path / "runs4")]) == 2
    assert pl.main(["--cases", "case_g_real_hold", "--vendors", "no-such-vendor",
                    "--run", str(tmp_path / "runs5")]) == 2
    assert pl.main(["--cases", "case_g_real_hold", "--vendors", "deepseek",
                    "--repeat", "0", "--run", str(tmp_path / "runs6")]) == 2
    assert pl.main(["--cases", "case_g_real_hold", "--vendors", "deepseek",
                    "--concurrency", "0", "--run", str(tmp_path / "runs7")]) == 2
    capsys.readouterr()


def test_cli_retry_errors_flag_controls_failed_entries(isolated_providers, tmp_path, capsys, monkeypatch):
    name = "case_m_crystal_mismatch"
    answers = _answers_for(name)
    run_dir = tmp_path / "runs" / "cli-retry"
    rec = model_router.RunRecorder.open(run_dir, label="eval")
    pl.run_ledger([case_dir(name)], AnswerRouter(answers, fail_vendors={"minimax"}), rec,
                  ["deepseek", "minimax"], "fields")
    assert len(pl.load_existing_entries(run_dir)) == 2
    assert sum(1 for e in pl.load_existing_entries(run_dir) if e["error"]) == 1

    created = []

    def factory(recorder=None, timeout=120.0, transport=None):
        router = AnswerRouter(answers)
        created.append(router)
        return router

    monkeypatch.setattr(model_router, "ModelRouter", factory)
    base = ["--cases", name, "--vendors", "deepseek,minimax", "--mode", "fields",
            "--run-dir", str(run_dir)]

    assert pl.main(base) == 0
    capsys.readouterr()
    assert created[0].calls == []                       # 默认跳过失败条目，不再烧 Kimi/MiniMax
    assert sum(1 for e in pl.load_existing_entries(run_dir) if e["error"]) == 1

    assert pl.main(base + ["--retry-errors"]) == 0
    capsys.readouterr()
    assert created[1].calls == ["minimax"]              # 只重试失败的那条
    loaded = pl.load_existing_entries(run_dir)
    assert len(loaded) == 2 and all(e["error"] is None for e in loaded)
    ledger = json.loads((run_dir / "ledger.json").read_text(encoding="utf-8"))
    assert ledger["meta"]["invocation"]["retry_errors"] is True
    assert ledger["meta"]["error_count"] == 0


# ============================================================ rules profile
# PLAN §21.5：rules-v1 与旧版 RULES 逐字节一致；rules-v2 只在规则末尾追加两条澄清。

SNAPSHOT = REPO / "build" / "predict_ledger.ea5cc6c.py"

#: rules-v1 题面冻结值：RULES 原文 sha256 与代表性案例的 prompt_sha256。
#: build/ 不入库、快照可能不在；这些常量保证默认题面始终被锁住。
#: 2026-12-18 清理过期 case note（G/H/I/N/O/Q/R/T 等）后，G 的 prompt_sha256 更新；
#: 旧题面全文仍保存在 runs/20261214T154152Z-eval/llm/ 与 20261217 rules2 run 里。
RULES_SHA256_V1 = "5f3ea05598c1a8ba10bf5124d0754ace9b9a747d604cd16f0dd5cbad2fa5d223"
PROMPT_SHA256_V1 = {
    ("case_g_real_hold", "fields", "none"):
        "9fd0b550619c6f7faf99f8115fb5622dc667ad0376ce26645bd66af70b15dbca",
    ("case_g_real_hold", "fields", "no-evidence"):
        "6be15b277a28e2f3d97bab82d82941fccb9d7fc565d0aede4ae55844a078255c",
    ("case_g_real_hold", "stages", "none"):
        "72e8e122e78bf82e7c0fa0a9dc9fe611a6479d08272d6fb5c604ea51c4269953",
    ("case_g_real_hold", "stages", "no-evidence"):
        "3cef35f0626763c128412f2c1bca9db5215787d99ee15b6f8e21f280f44923d7",
    ("case_l_sample_point", "fields", "none"):
        "0df360db3b4e8399a7385627a6a2e94c04696e90f8b5549816adce10bbdde7f7",
    ("case_l_sample_point", "fields", "no-evidence"):
        "4d9b7e32dd8e4992a5a76fa059db3d01e88b93dca47bf336aeae32db106da9cb",
    ("case_l_sample_point", "stages", "none"):
        "080304eba997388a82df50eb11d4fc92f577c7d849499455c1d07774f42d3df4",
    ("case_l_sample_point", "stages", "no-evidence"):
        "4aca933df11d38e692ca6b108eb2e79c48808a615bb5a823a56bf9f498e30acc",
}


def _load_snapshot_module():
    """加载 build/ 下的旧版快照；快照不存在（build/ 不入库）时返回 None。"""
    if not SNAPSHOT.is_file():
        return None
    spec = importlib.util.spec_from_file_location("predict_ledger_snapshot_ea5cc6c", SNAPSHOT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_rules_v1_rules_text_and_prompt_sha_match_frozen_old_hashes():
    assert hashlib.sha256(pl.RULES.encode("utf-8")).hexdigest() == RULES_SHA256_V1
    assert pl.RULES_BY_PROFILE["rules-v1"] is pl.RULES
    for (name, mode, ablation), expected in PROMPT_SHA256_V1.items():
        case = pl.load_case(case_dir(name))
        fn = pl.build_stage_prompt if mode == "stages" else pl.build_prompt
        system, user = fn(case, ablation)
        assert system == pl.RULES
        assert pl.router_mod.prompt_sha256(system, user) == expected
    # 旧条目（无 rules_profile）按 rules-v1 归一；meta 也记录 rules-v1
    old_entry = {"case": "x", "vendor": "v", "predicted_verdict": "PASS"}
    assert pl.normalize_entry(old_entry)["rules_profile"] == "rules-v1"
    meta = pl.build_meta([old_entry], None)
    assert meta["rules_profile"] == "rules-v1"
    assert meta["rules_profiles"] == ["rules-v1"]


def test_default_prompts_match_old_snapshot_for_all_eval_cases():
    snapshot = _load_snapshot_module()
    if snapshot is None:
        pytest.skip("build/predict_ledger.ea5cc6c.py 不在（build/ 不入库）；冻结哈希已锁住默认题面")
    assert snapshot.RULES.encode("utf-8") == pl.RULES.encode("utf-8")

    dirs = pl.case_dirs(REPO / "eval_cases")
    assert len(dirs) >= 40
    for case_path in dirs:
        case = pl.load_case(case_path)
        old_case = snapshot.load_case(case_path)
        for mode, fn_name in (("fields", "build_prompt"), ("stages", "build_stage_prompt")):
            for ablation in pl.ABLATIONS:
                old_system, old_user = getattr(snapshot, fn_name)(old_case, ablation)
                new_system, new_user = getattr(pl, fn_name)(case, ablation)
                assert new_system == old_system == pl.RULES
                assert new_user == old_user
                assert (pl.router_mod.prompt_sha256(new_system, new_user)
                        == snapshot.router_mod.prompt_sha256(old_system, old_user))

    # 两字段 / 逐环节 × 完整证据 / 消融：四组 prompt 互不相同
    case = pl.load_case(case_dir("case_g_real_hold"))
    shas = {pl.router_mod.prompt_sha256(*fn(case, ablation))
            for fn in (pl.build_prompt, pl.build_stage_prompt) for ablation in pl.ABLATIONS}
    assert len(shas) == 4


def test_rules_v2_only_appends_two_clarifications():
    assert pl.RULES_PROFILES == ("rules-v1", "rules-v2", "rules-v3", "rules-v4", "rules-v5")
    assert pl.DEFAULT_RULES_PROFILE == "rules-v1"
    assert pl.rules_for_profile() == pl.RULES
    assert pl.rules_for_profile("rules-v1") == pl.RULES
    assert pl.rules_for_profile("rules-v2") == pl.RULES_V2

    # 只在末尾追加：RULES 原文一个字节都没动，追加部分就是两条澄清
    assert pl.RULES_V2.startswith(pl.RULES)
    assert pl.RULES_V2[:len(pl.RULES)] == pl.RULES
    assert pl.RULES_V2[len(pl.RULES):] == pl.RULES_V2_APPENDIX
    assert hashlib.sha256(pl.RULES.encode("utf-8")).hexdigest() == RULES_SHA256_V1
    appendix = pl.RULES_V2_APPENDIX
    bullets = [line for line in appendix.splitlines() if line.startswith("- ")]
    assert len(bullets) == 2

    # 澄清一：CAN 采样点容差 2.5 个百分点（门禁 _compare_can 的真实口径）
    assert "采样点容差" in appendix
    assert "容差 2.5 个百分点" in appendix
    assert "|固件采样点 − 约束目标| > 2.5 才 FAIL" in appendix
    assert "容差内视为满足" in appendix

    # 澄清二：verified 语义（memory_budget / clock_requirements 只是填写状态）
    for needle in ("memory_budget.verified", "clock_requirements.verified", "填写状态",
                   "不等于器件未核实", "device.verified", "target_mcu_model.verified",
                   "不要把前两者误读为器件未核实"):
        assert needle in appendix

    # 不加答案：不出现具体案例 id 或案例里的具体数值
    for forbidden in ("var_", "case_", "57.14", "85.71", "57.5", "88.0", "75.0"):
        assert forbidden not in appendix
    meta = pl.build_meta([{"case": "x", "vendor": "v", "rules_profile": "rules-v2"}], None)
    assert meta["rules_profile"] == "rules-v2"
    assert meta["rules_profiles"] == ["rules-v2"]


def test_rules_v2_prompt_only_changes_system_and_sha_is_reproducible():
    for name in ("case_g_real_hold", "case_l_sample_point"):
        case = pl.load_case(case_dir(name))
        for fn in (pl.build_prompt, pl.build_stage_prompt):
            for ablation in pl.ABLATIONS:
                s1, u1 = fn(case, ablation, "rules-v1")
                s2, u2 = fn(case, ablation, "rules-v2")
                assert s1 == pl.RULES and s2 == pl.RULES_V2
                assert u1 == u2 == fn(case, ablation)[1]      # 只改规则文本，不改输入
                sha1 = pl.router_mod.prompt_sha256(s1, u1)
                sha2 = pl.router_mod.prompt_sha256(s2, u2)
                assert sha1 == pl.router_mod.prompt_sha256(*fn(case, ablation))
                assert sha2 == pl.router_mod.prompt_sha256(*fn(case, ablation, "rules-v2"))
                assert sha1 != sha2


def test_invalid_rules_profile_is_rejected(capsys):
    parser = pl.build_parser()
    assert parser.parse_args([]).rules_profile == "rules-v1"
    assert parser.parse_args(["--rules-profile", "rules-v2"]).rules_profile == "rules-v2"

    with pytest.raises(ValueError):
        pl.normalize_rules_profile("rules-v9")
    with pytest.raises(ValueError):
        pl.rules_for_profile("rules-v9")

    case = pl.load_case(case_dir("case_g_real_hold"))
    with pytest.raises(ValueError):
        pl.build_prompt(case, rules_profile="rules-v9")
    with pytest.raises(ValueError):
        pl.build_stage_prompt(case, rules_profile="rules-v9")

    router = FakeRouter({"verdict": "PASS", "deciding_stage": "NONE"})
    with pytest.raises(ValueError):
        pl.run_ledger([case_dir("case_g_real_hold")], router, None,
                      rules_profile="rules-v9")
    assert router.calls == []                 # 校验在调模型之前完成

    with pytest.raises(SystemExit) as excinfo:
        pl.main(["--cases", "case_g_real_hold", "--rules-profile", "rules-v9", "--dry-run"])
    assert excinfo.value.code == 2
    assert "rules-v9" in capsys.readouterr().err


# ============================================================ 去泄漏题面

def _walk_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from _walk_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk_keys(v)


def test_redact_input_strips_case_narrative_and_notes():
    case = pl.load_case(REPO / "cases" / "case_g_real_hold")
    full = pl.visible_input(case)
    clean = pl.visible_input(case, redact=True)

    assert full["case"]["title"] and full["case"]["description"]
    assert clean["case"] == {"id": "case_g_real_hold"}
    assert "provenance" not in clean["constraints"]
    assert "generated_by" not in clean["constraints"]
    assert "generated_at" not in clean["constraints"]
    assert "gate" not in clean["constraints"]
    keys = set(_walk_keys(clean["constraints"])) | set(_walk_keys(clean["board"]))
    for forbidden in ("note", "_comment", "comment", "description"):
        assert forbidden not in keys, forbidden
    # default 题面（rules-v1）不变
    assert full["constraints"] == case["constraints"]
    assert full["case"]["description"] == case["spec"]["description"]

    s_full, u_full = pl.build_prompt(case)
    s_clean, u_clean = pl.build_prompt(case, redact=True)
    assert s_full == s_clean == pl.RULES
    assert "总判决仍是 PENDING" not in u_clean
    assert "案例 G" not in u_clean
    assert model_router.prompt_sha256(s_full, u_full) != model_router.prompt_sha256(s_clean, u_clean)
    assert model_router.prompt_sha256(*pl.build_prompt(case, redact=True)) == \
        model_router.prompt_sha256(s_clean, u_clean)


def test_redact_input_is_opt_in_and_cannot_mix_in_one_run():
    parser = pl.build_parser()
    assert parser.parse_args([]).redact_input is False
    assert parser.parse_args(["--redact-input"]).redact_input is True
    with pytest.raises(ValueError):
        pl.ensure_consistent_redact([{"redact_input": False}], True)
    with pytest.raises(ValueError):
        pl.ensure_consistent_redact([{"redact_input": True}, {"redact_input": False}], False)
    pl.ensure_consistent_redact([{"redact_input": True}], True)


def test_rules_v3_mentions_new_board_and_build_binding():
    assert pl.RULES_V3.startswith(pl.RULES_V2)
    body = pl.rules_for_profile("rules-v3")
    for needle in ("新板语义", "new_source", "构建绑定", "build.manifest", "ELF"):
        assert needle in body, needle
    assert pl.rules_for_profile("rules-v1") == pl.RULES      # v1 仍冻结
    assert pl.rules_for_profile("rules-v2") == pl.RULES_V2


def test_rules_v4_mentions_tim_adc_instance_af_and_afio_remap():
    assert pl.RULES_V4.startswith(pl.RULES_V3)
    body = pl.rules_for_profile("rules-v4")
    for needle in ("alt_function", "AF 编号", "S_TIMx_CHy", "ADCx_INn", "SH 记录",
                   "AFIO_MAPR", "TIMx_REMAP", "同一个选择器"):
        assert needle in body, needle
    assert pl.rules_for_profile("rules-v3") == pl.RULES_V3   # 历史 profile 仍冻结


def test_rules_v5_adds_new_board_facts_without_changing_old_profiles():
    assert pl.RULES_V5.startswith(pl.RULES_V4)
    for needle in ("new_mcu", "new_crystals", "new_board_pins", "change_kind", "board_net"):
        assert needle in pl.rules_for_profile("rules-v5"), needle
    assert pl.rules_for_profile("rules-v4") == pl.RULES_V4   # 历史 profile 仍冻结

    case = pl.load_case(case_dir("case_k_real_rev2_declared"))
    _, old_user = pl.build_prompt(case, "none", "rules-v4", True)
    _, new_user = pl.build_prompt(case, "none", "rules-v5", True)
    assert '"new_mcu"' not in old_user and '"new_crystals"' not in old_user
    assert '"new_mcu"' in new_user and '"new_crystals"' in new_user
    assert '"new_board_pins"' in new_user and '"net_swap"' in new_user


def test_run_ledger_records_rules_profile_and_prompt_sha_for_both_modes(
        isolated_providers, tmp_path):
    name = "case_g_real_hold"
    answers = _answers_for(name)
    case = pl.load_case(case_dir(name))
    expected = {}
    for profile in pl.RULES_PROFILES:
        for mode, fn in (("fields", pl.build_prompt), ("stages", pl.build_stage_prompt)):
            for ablation in pl.ABLATIONS:
                expected[(profile, mode, ablation)] = pl.router_mod.prompt_sha256(
                    *fn(case, ablation, profile))
    assert len(set(expected.values())) == len(pl.RULES_PROFILES) * 4
    # profile × mode × ablation 的指纹都不同
    assert expected[("rules-v1", "fields", "none")] == \
        PROMPT_SHA256_V1[(name, "fields", "none")]

    for profile in pl.RULES_PROFILES:
        run_dir = tmp_path / "runs" / f"rules-{profile}"
        recorder = model_router.RunRecorder.open(run_dir, label="eval")
        entries, out_dir = pl.run_ledger(
            [case_dir(name)], AnswerRouter(answers), recorder,
            ["deepseek"], "both", repeat=2, tag="eval", rules_profile=profile)
        assert out_dir == str(run_dir)
        assert len(entries) == 4               # 1 案 × 1 家 × 2 模式 × 2 次
        assert {e["mode"] for e in entries} == {"fields", "stages"}
        assert {e["rules_profile"] for e in entries} == {profile}
        for e in entries:
            assert e["error"] is None
            assert e["prompt_sha256"] == expected[(profile, e["mode"], "none")]
        ledger = json.loads((run_dir / "ledger.json").read_text(encoding="utf-8"))
        assert ledger["meta"]["rules_profile"] == profile
        assert ledger["meta"]["rules_profiles"] == [profile]
        assert ledger["meta"]["invocation"]["rules_profile"] == profile
        assert {e["rules_profile"] for e in ledger["entries"]} == {profile}
        assert all(e["prompt_sha256"] == expected[(profile, e["mode"], "none")]
                   for e in ledger["entries"])
        md = (run_dir / "LEDGER.md").read_text(encoding="utf-8")
        if profile == "rules-v1":
            assert "规则 profile" not in md
        else:
            assert f"规则 profile：{profile}" in md

    # 消融 + rules-v2 也落盘正确 profile 与 prompt sha
    abl_dir = tmp_path / "runs" / "rules-v2-no-evidence"
    abl_recorder = model_router.RunRecorder.open(abl_dir, label="eval")
    abl_entries, _ = pl.run_ledger(
        [case_dir(name)], AnswerRouter(answers), abl_recorder, ["deepseek"], "fields",
        ablation="no-evidence", repeat=2, tag="eval", rules_profile="rules-v2")
    assert len(abl_entries) == 2
    assert all(e["rules_profile"] == "rules-v2" for e in abl_entries)
    assert all(e["ablation"] == "no-evidence" for e in abl_entries)
    assert all(e["prompt_sha256"] == expected[("rules-v2", "fields", "no-evidence")]
               for e in abl_entries)


def test_cli_dry_run_shows_profile_and_v2_sha_differs(capsys):
    base = ["--cases", "case_g_real_hold", "--mode", "both", "--dry-run"]
    assert pl.main(base) == 0
    out1 = capsys.readouterr().out
    assert pl.main(base + ["--rules-profile", "rules-v2"]) == 0
    out2 = capsys.readouterr().out
    assert "profile=rules-v1" in out1 and "profile=rules-v2" in out2

    def shas(out):
        return [line.split("sha256=", 1)[1].split()[0]
                for line in out.splitlines() if "sha256=" in line]

    shas1, shas2 = shas(out1), shas(out2)
    assert len(shas1) == len(shas2) == 2
    assert set(shas1).isdisjoint(shas2)


def test_cli_rules_profile_reaches_entries_meta_run_json_and_rejects_mix(
        isolated_providers, tmp_path, capsys, monkeypatch):
    name = "case_g_real_hold"
    answers = _answers_for(name)
    created = []

    def factory(recorder=None, timeout=120.0, transport=None):
        router = AnswerRouter(answers)
        created.append(router)
        return router

    monkeypatch.setattr(model_router, "ModelRouter", factory)
    run_dir = tmp_path / "runs" / "rules2"
    argv = ["--cases", name, "--vendors", "deepseek", "--mode", "both",
            "--rules-profile", "rules-v2", "--tag", "eval-rules2",
            "--run-dir", str(run_dir)]
    assert pl.main(argv) == 0
    capsys.readouterr()
    assert created[0].calls == ["deepseek", "deepseek"]

    case = pl.load_case(case_dir(name))
    ledger = json.loads((run_dir / "ledger.json").read_text(encoding="utf-8"))
    assert ledger["meta"]["rules_profile"] == "rules-v2"
    assert ledger["meta"]["rules_profiles"] == ["rules-v2"]
    assert ledger["meta"]["invocation"]["rules_profile"] == "rules-v2"
    assert {e["mode"]: e["rules_profile"] for e in ledger["entries"]} == \
        {"fields": "rules-v2", "stages": "rules-v2"}
    for e in ledger["entries"]:
        fn = pl.build_stage_prompt if e["mode"] == "stages" else pl.build_prompt
        assert e["prompt_sha256"] == pl.router_mod.prompt_sha256(*fn(case, "none", "rules-v2"))
        assert e["prompt_sha256"] != pl.router_mod.prompt_sha256(*fn(case, "none", "rules-v1"))
    run_json = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert run_json["rules_profile"] == "rules-v2"
    assert "--rules-profile" in run_json["argv"] and "rules-v2" in run_json["argv"]

    # 同一 profile 续跑：允许，全部跳过，不调模型
    assert pl.main(argv) == 0
    capsys.readouterr()
    assert created[1].calls == []
    assert len((run_dir / "entries.jsonl").read_text(encoding="utf-8").splitlines()) == 2

    # 同一 run 目录换 rules-v1：拒绝，不新建 router、不改已有落盘
    before_run_json = (run_dir / "run.json").read_text(encoding="utf-8")
    before_entries = (run_dir / "entries.jsonl").read_text(encoding="utf-8")
    rc = pl.main(["--cases", name, "--vendors", "deepseek", "--mode", "both",
                  "--rules-profile", "rules-v1", "--tag", "eval-rules2",
                  "--run-dir", str(run_dir)])
    err = capsys.readouterr().err
    assert rc == 2
    assert "rules profile" in err and "rules-v1" in err
    assert len(created) == 2
    assert (run_dir / "run.json").read_text(encoding="utf-8") == before_run_json
    assert (run_dir / "entries.jsonl").read_text(encoding="utf-8") == before_entries

    # 不传 --rules-profile（默认 rules-v1）：落盘 rules-v1，prompt sha 与旧版冻结值一致
    run_dir1 = tmp_path / "runs" / "rules1"
    assert pl.main(["--cases", name, "--vendors", "deepseek", "--mode", "both",
                    "--tag", "eval", "--run-dir", str(run_dir1)]) == 0
    capsys.readouterr()
    ledger1 = json.loads((run_dir1 / "ledger.json").read_text(encoding="utf-8"))
    assert ledger1["meta"]["rules_profile"] == "rules-v1"
    assert ledger1["meta"]["rules_profiles"] == ["rules-v1"]
    assert {e["rules_profile"] for e in ledger1["entries"]} == {"rules-v1"}
    by_mode = {e["mode"]: e["prompt_sha256"] for e in ledger1["entries"]}
    assert by_mode["fields"] == PROMPT_SHA256_V1[(name, "fields", "none")]
    assert by_mode["stages"] == PROMPT_SHA256_V1[(name, "stages", "none")]
