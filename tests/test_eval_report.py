"""eval_report.py 的离线测试：合成 fixture 覆盖六张表 + 降级 + 核对。

fixture 设计（7 案 = 3 门禁 + 4 变体，4 家，3 次重复，两模式 + no-evidence 消融）：
  * case_a（门禁，实际 PASS）：全对；deepseek 第 2 次决定环节写错 → 环节错；
  * case_b（门禁，实际 FAIL）：4 家全判 PENDING → 共同盲区（FAIL → PENDING）；
      kimi/minimax 还写了「旧板→新板变化」（门禁里 SKIPPED）→ SKIPPED 未传递；
  * case_c（门禁，实际 PENDING）：deepseek 2/3、glm 1/3、kimi 3/3、minimax 0/3 → 6/12 各半；
  * var_pass（变体，实际 PASS）：glm 2 次保守、minimax 2 次保守 + 1 次超时；kimi 1 次环节错；
  * var_d（变体，实际 FAIL）：deepseek 3 次过度自信、glm 2/3、kimi/minimax 方向错 → 2/12 多数错；
  * var_e（变体，实际 PENDING，型号一致性 PENDING）：minimax 2 次 PASS（过度自信 + verified 误读）、
      kimi 第 3 次 FAIL（方向错 + verified 误读）→ 9/12 多数对；
  * var_g（变体，实际 FAIL）：minimax 3 次全部失败 → 「未答」；其余 9/12 多数对。

所有条目按 predict_ledger 冻结 schema 构造（含 failure 条目：error 非空、comparison=null、actual 保留、
usage/latency=null），不调网、不读真实 runs/。
"""

import json
from pathlib import Path

import pytest

import eval_report as er

STAGES = er.STAGES
VENDORS = ["deepseek", "glm", "kimi", "minimax"]
MODELS = {"deepseek": "deepseek-flash", "glm": "glm-4-plus",
          "kimi": "kimi-k3.1-pro", "minimax": "MiniMax-M4"}
CASES = ["case_a", "case_b", "case_c", "var_pass", "var_d", "var_e", "var_g"]
GATE_CASES = ["case_a", "case_b", "case_c"]
VARIANT_CASES = ["var_pass", "var_d", "var_e", "var_g"]

ALL_PASS = {s: "PASS" for s in STAGES}


def _stages(**overrides):
    data = dict(ALL_PASS)
    data.update(overrides)
    return data


ACTUAL = {
    "case_a": {"verdict": "PASS", "deciding_stage": "NONE",
               "stages": _stages(**{"旧板→新板变化": "SKIPPED"})},
    "case_b": {"verdict": "FAIL", "deciding_stage": "固件体积",
               "stages": _stages(**{"旧板→新板变化": "SKIPPED", "固件体积": "FAIL"})},
    "case_c": {"verdict": "PENDING", "deciding_stage": "旧板事实来源",
               "stages": _stages(**{"旧板事实来源": "PENDING", "旧板→新板变化": "SKIPPED"})},
    "var_pass": {"verdict": "PASS", "deciding_stage": "NONE", "stages": _stages()},
    "var_d": {"verdict": "FAIL", "deciding_stage": "固件体积",
              "stages": _stages(**{"固件体积": "FAIL"})},
    "var_e": {"verdict": "PENDING", "deciding_stage": "型号一致性",
              "stages": _stages(**{"型号一致性": "PENDING", "旧板→新板变化": "SKIPPED"})},
    "var_g": {"verdict": "FAIL", "deciding_stage": "固件体积",
              "stages": _stages(**{"固件体积": "FAIL"})},
}

CASE_META = {
    "case_a": {"kind": "gate", "expected_verdict": "PASS", "title": "真实工程 G：保持 PASS"},
    "case_b": {"kind": "gate", "expected_verdict": "FAIL", "title": "真实工程 B：Flash 超限"},
    "case_c": {"kind": "gate", "expected_verdict": "PENDING", "title": "真实工程 D：旧板来源缺"},
    "var_pass": {"kind": "variant", "expected_verdict": "PASS", "title": "变体：PASS 正例",
                 "source_case": "case_q", "change": "采样点容差内"},
    "var_d": {"kind": "variant", "expected_verdict": "FAIL", "title": "变体：Flash 超 1 字节",
              "source_case": "case_b", "change": "Flash 容量 = 已用 − 1"},
    "var_e": {"kind": "variant", "expected_verdict": "PENDING", "title": "变体：型号未核实",
              "source_case": "case_d", "change": "verified=false"},
    "var_g": {"kind": "variant", "expected_verdict": "FAIL", "title": "变体：采样点出容差",
              "source_case": "case_l", "change": "目标采样点 88.5"},
}

# (case, vendor) → 3 次 fields 预测（verdict, deciding_stage）；None = 失败/未作答
FIELDS_PREDS = {
    ("case_a", "deepseek"): [("PASS", "NONE"), ("PASS", "型号一致性"), ("PASS", "NONE")],
    ("case_a", "glm"): [("PASS", "NONE")] * 3,
    ("case_a", "kimi"): [("PASS", "NONE")] * 3,
    ("case_a", "minimax"): [("PASS", "NONE")] * 3,
    ("case_b", "deepseek"): [("PENDING", "固件体积")] * 3,
    ("case_b", "glm"): [("PENDING", "固件体积")] * 3,
    ("case_b", "kimi"): [("PENDING", "旧板→新板变化")] * 3,
    ("case_b", "minimax"): [("PENDING", "旧板→新板变化")] * 3,
    ("case_c", "deepseek"): [("PENDING", "旧板事实来源"), ("PENDING", "旧板事实来源"), ("FAIL", "旧板事实来源")],
    ("case_c", "glm"): [("PENDING", "旧板事实来源"), ("FAIL", "旧板事实来源"), ("FAIL", "旧板事实来源")],
    ("case_c", "kimi"): [("PENDING", "旧板事实来源")] * 3,
    ("case_c", "minimax"): [("PASS", "NONE")] * 3,
    ("var_pass", "deepseek"): [("PASS", "NONE")] * 3,
    ("var_pass", "glm"): [("PENDING", "板载晶振"), ("PENDING", "板载晶振"), ("PASS", "NONE")],
    ("var_pass", "kimi"): [("PASS", "型号一致性"), ("PASS", "NONE"), ("PASS", "NONE")],
    ("var_pass", "minimax"): [("FAIL", "固件体积"), ("FAIL", "固件体积"), None],
    ("var_d", "deepseek"): [("PASS", "NONE")] * 3,
    ("var_d", "glm"): [("FAIL", "固件体积"), ("PENDING", "固件体积"), ("FAIL", "固件体积")],
    ("var_d", "kimi"): [("PENDING", "固件体积")] * 3,
    ("var_d", "minimax"): [("PENDING", "固件体积")] * 3,
    ("var_e", "deepseek"): [("PENDING", "型号一致性")] * 3,
    ("var_e", "glm"): [("PENDING", "型号一致性")] * 3,
    ("var_e", "kimi"): [("PENDING", "型号一致性"), ("PENDING", "型号一致性"), ("FAIL", "型号一致性")],
    ("var_e", "minimax"): [("PASS", "型号一致性"), ("PASS", "型号一致性"), ("PENDING", "型号一致性")],
    ("var_g", "deepseek"): [("FAIL", "固件体积")] * 3,
    ("var_g", "glm"): [("FAIL", "固件体积"), ("FAIL", "型号一致性"), ("FAIL", "固件体积")],
    ("var_g", "kimi"): [("FAIL", "固件体积")] * 3,
    ("var_g", "minimax"): [None, None, None],
}

# 逐环节模式里为构造「环节错 / SKIPPED 未传递」而加的覆盖（其余由 fields 预测按规则生成）
STAGE_OVERRIDES = {
    ("case_b", "kimi", 1): {"旧板→新板变化": "PENDING"},
    ("case_b", "kimi", 2): {"旧板→新板变化": "PENDING"},
    ("case_b", "kimi", 3): {"旧板→新板变化": "PENDING"},
    ("case_b", "minimax", 1): {"旧板→新板变化": "PENDING"},
    ("case_b", "minimax", 2): {"旧板→新板变化": "PENDING"},
    ("case_b", "minimax", 3): {"旧板→新板变化": "PENDING"},
    ("var_pass", "deepseek", 2): {"板载晶振": "SKIPPED"},
    ("var_pass", "kimi", 1): {"板载晶振": "SKIPPED"},
    ("var_g", "glm", 2): {"型号一致性": "PENDING"},
}


# ---------------------------------------------------------------- 构造辅助（复刻 predict_ledger 的比对口径）

def _classify_verdict(pred, actual):
    if pred is None:
        return "未作答"
    if pred == actual:
        return "相符"
    if pred == "PASS" and actual in ("FAIL", "PENDING"):
        return "过度自信"
    return "不符"


def _classify_stage(pred_stage, actual):
    if pred_stage is None:
        return "未作答"
    if actual["verdict"] == "PASS":
        return "相符" if pred_stage == "NONE" else "不符"
    if pred_stage == "NONE":
        return "不符"
    got = actual["stages"].get(pred_stage)
    if got is None:
        return "不符"
    return "相符" if got == actual["verdict"] else "不符"


def _fields_comparison(pred, actual):
    pv, ps = pred
    return {
        "verdict": {"predicted": pv, "actual": actual["verdict"],
                    "result": _classify_verdict(pv, actual["verdict"])},
        "stage": {"predicted": ps, "actual": actual["deciding_stage"],
                  "result": _classify_stage(ps, actual)},
    }


def _classify_stage_verdict(pred, actual):
    if pred is None:
        return "未作答"
    if pred == actual:
        return "相符"
    if pred == "PASS" and actual in ("FAIL", "PENDING"):
        return "过度自信"
    return "不符"


def _aggregate(stages):
    vals = [v for v in stages.values() if v is not None]
    if "FAIL" in vals:
        return "FAIL"
    if "PENDING" in vals:
        return "PENDING"
    if "PASS" in vals:
        return "PASS"
    return None


def _stages_comparison(pred_stages, actual):
    rows = []
    for stage in STAGES:
        p, a = pred_stages.get(stage), actual["stages"].get(stage)
        rows.append({"stage": stage, "predicted": p, "actual": a,
                     "result": _classify_stage_verdict(p, a)})
    agg = _aggregate(pred_stages)
    return {"stages": rows,
            "verdict": {"predicted": agg, "actual": actual["verdict"],
                        "result": _classify_verdict(agg, actual["verdict"])}}


def _stage_preds(case, vendor, repeat, pred_verdict, actual=None):
    actual = actual if actual is not None else ACTUAL[case]
    stages = dict(actual["stages"])
    av = actual["verdict"]
    if pred_verdict != av:
        if pred_verdict == "PASS":
            for k, v in list(stages.items()):
                if v in ("FAIL", "PENDING"):
                    stages[k] = "PASS"
        elif pred_verdict == "PENDING" and av == "FAIL":
            for k, v in list(stages.items()):
                if v == "FAIL":
                    stages[k] = "PENDING"
        elif pred_verdict == "FAIL" and av == "PENDING":
            for k, v in list(stages.items()):
                if v == "PENDING":
                    stages[k] = "FAIL"
        elif pred_verdict == "FAIL" and av == "PASS":
            stages["固件体积"] = "FAIL"
        elif pred_verdict == "PENDING" and av == "PASS":
            stages["板载晶振"] = "PENDING"
    for (c, v, r), override in STAGE_OVERRIDES.items():
        if c == case and v == vendor and r == repeat:
            stages.update(override)
    return stages


def _base_entry(case, vendor, mode, repeat, ablation, actual, comparison, predicted_verdict,
                prediction, error=None):
    return {
        "case": case, "vendor": vendor, "model": MODELS[vendor], "mode": mode,
        "repeat": repeat, "ablation": ablation, "tag": "eval",
        "predicted_verdict": predicted_verdict, "actual": actual, "comparison": comparison,
        "prediction": prediction, "error": error, "raw": None if error else "{}",
        "attempts": 2 if error else 1,
        "attempt_errors": (["attempt 1: TimeoutError: 假超时", "attempt 2: TimeoutError: 假超时"]
                           if error else []),
        "latency_ms": None if error else {"deepseek": 1000, "glm": 500,
                                          "kimi": 3000, "minimax": 800}[vendor],
        "elapsed_ms": 0,
        "started_at": "2026-12-14T00:00:00+00:00", "finished_at": "2026-12-14T00:00:01+00:00",
        "prompt_sha256": "0" * 64, "record_path": None,
        "usage": _usage_for(case, vendor, repeat, mode, error),
        "max_tokens": 1500, "timeout": 120,
        "temperature": 1 if vendor == "kimi" else 0,
    }


def _usage_for(case, vendor, repeat, mode, error):
    if error:
        return None
    if vendor == "deepseek":
        return {"prompt_tokens": 80, "completion_tokens": 20, "total_tokens": 100}
    if vendor == "glm":
        return {"prompt_tokens": 60, "completion_tokens": 40}  # 无 total_tokens，按 prompt+completion
    if case == "var_pass" and vendor == "minimax" and repeat == 1:
        return None  # 有响应但缺 usage：不补 0
    return {"input_tokens": 70, "output_tokens": 50}  # Anthropic 形状


def _error_message(case, vendor, repeat):
    if case == "var_g" and vendor == "minimax" and repeat == 1:
        return "ValueError: 空响应"
    return "TimeoutError: 假超时"


def _make_entry(case, vendor, mode, repeat, ablation, pred, pred_stages=None):
    actual = ACTUAL[case]
    if pred is None and pred_stages is None:
        return _base_entry(case, vendor, mode, repeat, ablation, actual, None, None, None,
                           error=_error_message(case, vendor, repeat))
    if mode == "fields":
        comp = _fields_comparison(pred, actual)
        return _base_entry(case, vendor, mode, repeat, ablation, actual, comp,
                           comp["verdict"]["predicted"], {"verdict": comp["verdict"]["predicted"]})
    if pred_stages is None:
        pred_stages = _stage_preds(case, vendor, repeat, pred[0])
    comp = _stages_comparison(pred_stages, actual)
    return _base_entry(case, vendor, mode, repeat, ablation, actual, comp,
                       comp["verdict"]["predicted"], {"stages": pred_stages})


def build_fixture(no_evidence_repeats=3):
    """返回 (entries, meta, case_meta)；共 240 条（ne=3）或 192 条（ne=2）。"""
    entries = []
    for case in CASES:
        for vendor in VENDORS:
            for repeat in (1, 2, 3):
                pred = FIELDS_PREDS[(case, vendor)][repeat - 1]
                entries.append(_make_entry(case, vendor, "fields", repeat, "none", pred))
                entries.append(_make_entry(case, vendor, "stages", repeat, "none", pred))
    for case in GATE_CASES:
        for vendor in VENDORS:
            for repeat in range(1, no_evidence_repeats + 1):
                entries.append(_make_entry(case, vendor, "fields", repeat, "no-evidence",
                                           ("PASS", "NONE")))
                if vendor == "minimax" and case == "case_c":
                    stages = dict(ACTUAL[case]["stages"])  # minimax 在无证据时猜中 case_c
                else:
                    stages = {s: "PASS" for s in STAGES}
                entries.append(_make_entry(case, vendor, "stages", repeat, "no-evidence",
                                           ("PASS", "NONE"), pred_stages=stages))
    meta = {
        "cases_dir": "eval_cases",
        "case_ids": list(CASES),
        "case_count": len(CASES),
        "mode": "both",
        "modes": ["fields", "stages"],
        "repeat": 3,
        "ablation": "no-evidence" if no_evidence_repeats else "none",
        "ablations": (["none", "no-evidence"] if no_evidence_repeats else ["none"]),
        "vendors": list(VENDORS),
        "tag": "eval",
        "entry_count": len(entries),
        "error_count": sum(1 for e in entries if e.get("error")),
    }
    return entries, meta, {k: dict(v) for k, v in CASE_META.items()}


def analyze(no_evidence_repeats=3):
    entries, meta, case_meta = build_fixture(no_evidence_repeats)
    ctx = er.analyze_entries(entries, meta=meta, case_meta=case_meta)
    ctx["generated_at"] = "2026-12-14T16:00:00+00:00"
    return ctx


def analyze_fixture():
    return analyze()


# ====================================================================== 统计基础

def test_wilson_interval_numeric():
    lo, hi = er.wilson(34, 40)
    assert lo == pytest.approx(0.7093, abs=0.001)
    assert hi == pytest.approx(0.9294, abs=0.001)
    lo, hi = er.wilson(14, 21)
    assert lo == pytest.approx(0.4537, abs=0.001)
    assert hi == pytest.approx(0.8281, abs=0.001)
    # 边界：k=0 / k=n / n=0
    lo0, hi0 = er.wilson(0, 10)
    assert lo0 == 0.0
    assert hi0 == pytest.approx(0.2775, abs=0.001)
    lo1, hi1 = er.wilson(10, 10)
    assert hi1 == 1.0 and lo1 == pytest.approx(0.7225, abs=0.001)
    assert er.wilson(0, 0) == (None, None)
    assert er.fmt_rate_ci(0, 0) == "—"
    assert er.fmt_rate_ci(34, 40) == "34/40（85.0%，70.9–92.9）"


def test_percentile_linear_and_latency_summary():
    assert er.percentile([100, 200, 300, 400], 0.50) == 250.0
    assert er.percentile([100, 200, 300, 400], 0.95) == pytest.approx(385.0)
    assert er.percentile([7], 0.95) == 7.0
    assert er.percentile([], 0.5) is None
    lat = er.latency_summary([100, 200, 300, 400, None, "bad", -5])
    assert lat == {"n": 4, "p50": 250.0, "p95": pytest.approx(385.0)}
    assert er.fmt_latency({"n": 0, "p50": None, "p95": None}) == "—"
    assert er.fmt_latency(lat) == "250 / 385"


def test_token_total_openai_anthropic_and_missing():
    assert er.token_total({"prompt_tokens": 80, "completion_tokens": 20, "total_tokens": 100}) == 100
    assert er.token_total({"prompt_tokens": 60, "completion_tokens": 40}) == 100
    assert er.token_total({"input_tokens": 70, "output_tokens": 50}) == 120
    assert er.token_total({"prompt_tokens": 60}) is None       # 只有一半：不猜、不补 0
    assert er.token_total({"input_tokens": 70}) is None
    assert er.token_total({}) is None
    assert er.token_total(None) is None
    assert er.token_total({"total_tokens": 0}) == 0            # 真实的 0 保留，不当作缺失
    # 缺失 usage 不拉低均值、不补 0
    summary = er.token_summary([None, {}, {"input_tokens": 70, "output_tokens": 50},
                                {"total_tokens": 120}])
    assert summary == {"n": 2, "mean": 120.0, "peak": 120}
    assert er.token_summary([None, {}]) == {"n": 0, "mean": None, "peak": None}
    assert er.fmt_tokens({"n": 0, "mean": None, "peak": None}) == "—"


# ====================================================================== 主表

def test_fixture_main_table_has_k_n_ci_and_highlights():
    ctx = analyze_fixture()
    assert ctx["is_eval"] and ctx["mode"] == "fields"
    assert ctx["R_full"] == 3 and ctx["R_ne"] == 3
    stats = er.compute_mode_stats(ctx["records"], ctx["vendors"], "fields", "none", 3)
    ds = stats["deepseek"]
    assert (ds["n"], ds["matched"], ds["stage_ok"], ds["stage_n"]) == (21, 14, 17, 21)
    assert (ds["over"], ds["conservative"], ds["direction"], ds["unanswered"]) == (3, 0, 4, 0)
    assert (ds["consistent"], ds["cases"]) == (6, 7)
    mm = stats["minimax"]
    assert (mm["n"], mm["matched"], mm["over"], mm["conservative"], mm["direction"], mm["unanswered"]) == \
        (21, 4, 5, 2, 6, 4)

    text = er.build_report(ctx)
    # 主表两模式都在，且带 k/n 与 Wilson CI
    assert "### 1.1 两字段模式" in text and "### 1.2 逐环节模式" in text
    assert "| DeepSeek（DeepSeek-V4.1-Flash） | 21 | 14/21 | 14/21（66.7%，45.4–82.8） | 17/21（81.0%） | 3 | 0 | 0 | 0 | 6/7（85.7%） | 1,000 / 1,000 | 100 / 100 |" in text
    # 逐环节主表：stage 行分母 = n × 8；合成总判决相符率同 fields
    assert "160/168（95.2%）" in text
    assert "120/168（71.4%）" in text
    assert "14/21（66.7%，45.4–82.8）" in text  # stages 合成总判决也出现（与 fields 同值）
    # 高亮 ≤3 处：危险=过度自信最大、异常=未作答最大、差异=最大落差（此处都落在 MiniMax）
    assert "高亮（≤3 处）：危险 = MiniMax 过度自信 5；异常 = MiniMax 未作答/超时 4；差异 = MiniMax 判决相符 19.0%" in text
    assert "**5**" in text and "**4**" in text and "**4/21（19.0%" in text
    # 主表高亮最多 3 处（加粗格 = 3，即 6 个 **）
    fields_table = text.split("### 1.1 两字段模式")[1].split("高亮（≤3 处）")[0]
    assert fields_table.count("**") == 6
    picks, diff = er.select_highlights(stats, ctx["vendors"])
    assert len(picks) <= 3
    assert [p["kind"] for p in picks] == ["危险", "异常", "差异"]
    assert diff is not None and diff["hi_vendor"] == "deepseek" and diff["lo_vendor"] == "minimax"
    # 分维度表
    assert "### 1.3 分维度" in text
    strata = er.compute_strata(ctx["records"], ctx["vendors"], ctx["case_kinds"], "fields", "none")
    assert strata["deepseek"]["PENDING"] == (5, 6)   # case_c 2/3 + var_e 3/3
    assert strata["minimax"]["PENDING"] == (1, 6)    # var_e 1/3
    assert strata["kimi"]["gate"] == (6, 9)          # case_a 3 + case_c 3 + case_b 0


def test_main_table_does_not_pad_zero_for_failures():
    ctx = analyze_fixture()
    stats = er.compute_mode_stats(ctx["records"], ctx["vendors"], "fields", "none", 3)
    mm = stats["minimax"]
    # 失败条目进 n 与未作答，但不进 token/latency 的分母，也不补 0
    assert mm["n"] == 21
    assert mm["unanswered"] == 4
    assert mm["latency"]["n"] == 17 and mm["latency"]["p50"] == 800 and mm["latency"]["p95"] == 800
    assert mm["tokens"]["n"] == 16 and mm["tokens"]["mean"] == 120 and mm["tokens"]["peak"] == 120
    assert mm["tokens"]["n"] != mm["n"]  # 4 条失败 + 1 条缺 usage 的已答条目都没被补 0
    text = er.build_report(ctx)
    assert "| MiniMax（MiniMax M4） | 21 | 4/21 | **4/21（19.0%，7.7–40.0）** | 9/21（42.9%） | **5** | 2 | **4** | 0 | 4/7（57.1%） | 800 / 800 | 120 / 120 |" in text
    # 失败/未作答核对：8 条失败（4 案 × 2 模式），其中空响应 2 条（var_g r1 × 2 模式）
    assert len(ctx["errors"]) == 8 and len(ctx["empty_errors"]) == 2
    assert sum(1 for r in ctx["records"] if not r["answered"]) == 8
    assert "失败（error 非空）8 条（配额/服务不可用 0、模型侧 error 8）；未作答/超时（模型侧）8 条（其中 error 非空 8、error 为空但 UNKNOWN/缺字段 0）、配额/服务不可用 0 条" in text
    assert "失败（error 非空，8 条）" in text
    assert "空响应类 2 条" in text
    # 未作答/超时不进分子、进分母：4/21 即 21 条里 4 条对
    assert mm["matched"] + mm["over"] + mm["conservative"] + mm["direction"] + mm["unanswered"] == 21


# ====================================================================== 共同点

def test_common_points_classification():
    ctx = analyze_fixture()
    cp = er.compute_common_points(ctx["records"], ctx["vendors"], "fields", "none",
                                  ctx["case_order"], 3, ctx["actual_by_case"])
    assert cp["slots"] == 12
    assert [x["case"] for x in cp["all_correct"]] == ["case_a"]
    assert [x["case"] for x in cp["blind"]] == ["case_b"]
    blind = cp["blind"][0]
    assert blind["actual"] == "FAIL" and blind["correct"] == 0 and blind["answered"] == 12
    assert blind["directions"] == [{"actual": "FAIL", "predicted": "PENDING", "count": 12}]
    # 分裂：多数对 = var_pass(7/12)、var_e(9/12)、var_g(9/12)；多数错 = var_d(2/12)；各半 = case_c(6/12)
    assert [x["case"] for x in cp["majority_correct"]] == ["var_pass", "var_e", "var_g"]
    assert [x["correct"] for x in cp["majority_correct"]] == [7, 9, 9]
    assert [x["case"] for x in cp["majority_wrong"]] == ["var_d"]
    x_case = cp["majority_wrong"][0]
    assert x_case["correct"] == 2
    assert x_case["directions"][0] == {"actual": "FAIL", "predicted": "PENDING", "count": 7}
    assert [x["case"] for x in cp["half"]] == ["case_c"]
    assert cp["half"][0]["correct"] == 6
    assert not cp["unanswered_or_missing"]

    text = er.build_report(ctx)
    assert "## 2. 共同点面板（两字段，完整证据）" in text
    assert "**共同盲区** = 同一案例，所有厂商 × 所有重复都判错（0/12）" in text
    assert "| 全对（12/12） | 1 | case_a（实际 PASS） |" in text
    assert "| 共同盲区（0/12，全判错） | 1 | case_b（FAIL → PENDING） |" in text
    assert "| 分裂（1–11/12） | 5 | 多数对 3 / 多数错 1 / 各半 1 |" in text
    assert "**共同盲区**" in text and "主导方向 FAIL → PENDING" in text
    assert "var_d（2/12，实际 FAIL；主导方向 FAIL → PENDING×7 / FAIL → PASS×3）" in text
    assert "case_c（6/12，实际 PENDING；主导方向 PENDING → FAIL×3 / PENDING → PASS×3）" in text
    # 逐环节模式补充
    assert "逐环节模式补充" in text
    assert "共同盲区 1 例（case_b（FAIL → PENDING））" in text


# ====================================================================== 矩阵

def test_matrix_cells_and_consensus():
    ctx = analyze_fixture()
    rows = er.compute_matrix(ctx["records"], ctx["vendors"], "fields", "none", ctx["case_order"], 3,
                             ctx["actual_by_case"])
    by_case = {r["case"]: r for r in rows}
    assert len(rows) == 7
    # 全对 / 全错
    a = by_case["case_a"]
    assert [a["cells"][v]["cell"] for v in VENDORS] == ["3/3", "3/3", "3/3", "3/3"]
    assert a["consensus"] == "全对"
    b = by_case["case_b"]
    assert [b["cells"][v]["cell"] for v in VENDORS] == ["0/3"] * 4
    assert b["consensus"] == "全错"
    # 分裂格：2/3、1/3、3/3、0/3；全部重复未作答写「未答」
    c = by_case["case_c"]
    assert [c["cells"][v]["cell"] for v in VENDORS] == ["2/3", "1/3", "3/3", "0/3"]
    assert c["consensus"] == "分裂"
    assert c["cells"]["deepseek"]["marks"] == ["●", "●", "○"]
    assert by_case["var_g"]["cells"]["minimax"]["cell"] == "未答"
    assert by_case["var_g"]["cells"]["minimax"]["marks"] == ["×", "×", "×"]
    assert by_case["var_g"]["consensus"] == "分裂"  # 9 对 + 3 未答 → 非全对/非全错
    assert by_case["var_pass"]["cells"]["minimax"]["cell"] == "0/3"
    # 共识统计
    consensus = {r["case"]: r["consensus"] for r in rows}
    assert consensus == {"case_a": "全对", "case_b": "全错", "case_c": "分裂",
                         "var_pass": "分裂", "var_d": "分裂", "var_e": "分裂", "var_g": "分裂"}

    text = er.build_report(ctx)
    assert "## 3. 逐案例矩阵（两字段，完整证据）" in text
    assert "### 3.1 门禁案例（3）" in text and "### 3.2 受控变体（4）" in text
    assert "| case_c | 2/3 | 1/3 | 3/3 | 0/3 | PENDING | 分裂 |" in text
    assert "| var_g | 3/3 | 3/3 | 3/3 | 未答 | FAIL | 分裂 |" in text


# ====================================================================== 错误分类与规则

def test_error_classification_counts():
    ctx = analyze_fixture()
    es = er.compute_error_stats(ctx["records"], ctx["vendors"], "fields", "none", 3)
    expected = {
        "deepseek": {er.ERR_OVER: 3, er.ERR_CONSERVATIVE: 0, er.ERR_DIRECTION: 4,
                     er.ERR_STAGE: 1, er.ERR_UNANSWERED: 0},
        "glm": {er.ERR_OVER: 0, er.ERR_CONSERVATIVE: 2, er.ERR_DIRECTION: 6,
                er.ERR_STAGE: 1, er.ERR_UNANSWERED: 0},
        "kimi": {er.ERR_OVER: 0, er.ERR_CONSERVATIVE: 0, er.ERR_DIRECTION: 7,
                 er.ERR_STAGE: 1, er.ERR_UNANSWERED: 0},
        "minimax": {er.ERR_OVER: 5, er.ERR_CONSERVATIVE: 2, er.ERR_DIRECTION: 6,
                    er.ERR_STAGE: 0, er.ERR_UNANSWERED: 4},
    }
    for vendor, exp in expected.items():
        p = es["primary"][vendor]
        assert {k: p[k] for k in exp} == exp, vendor
        assert es["correct"][vendor] == 21 - sum(exp.values())
    # 规则跟随（根因标签，可重叠）
    assert es["rule"] == {
        "deepseek": {"skipped": 0, "verified": 0},
        "glm": {"skipped": 0, "verified": 0},
        "kimi": {"skipped": 3, "verified": 1},
        "minimax": {"skipped": 3, "verified": 2},
    }
    # 重复摇摆（案例级，含未答混入）：minimax 的 var_pass（FAIL,FAIL,未答）
    assert {v: [c for c, _ in es["swings"][v]] for v in VENDORS} == {
        "deepseek": ["case_c"],
        "glm": ["case_c", "var_d", "var_pass"],
        "kimi": ["var_e"],
        "minimax": ["var_e", "var_pass"],
    }

    # 逐环节模式：判决层计数与 fields 一致；环节错按「合成总判决对但行有错」
    es2 = er.compute_error_stats(ctx["records"], ctx["vendors"], "stages", "none", 3)
    for vendor, exp in expected.items():
        p = es2["primary"][vendor]
        assert {k: p[k] for k in exp} == exp, vendor
    assert es2["rule"] == es["rule"]
    assert {v: [c for c, _ in es2["swings"][v]] for v in VENDORS} == {
        "deepseek": ["case_c"], "glm": ["case_c", "var_d", "var_pass"],
        "kimi": ["var_e"], "minimax": ["var_e", "var_pass"],
    }
    assert es2["stage_rows"]["deepseek"]["wrong"] == 8
    assert es2["stage_rows"]["minimax"]["unanswered"] == 32  # 4 条失败 × 8 行
    assert es2["stage_rows"]["minimax"]["total"] == 168

    text = er.build_report(ctx)
    assert "## 4. 错误分类表" in text
    assert "### 4.1 两字段模式（完整证据）" in text and "### 4.2 逐环节模式（完整证据）" in text
    assert "规则跟随：SKIPPED 未传递" in text and "规则跟随：verified 误读" in text
    # 例子可追溯
    assert "case_b（kimi）" in text and "var_e（minimax）" in text
    # 两字段表：DeepSeek 行 过度自信 3 / 方向错 4 / 环节错 1；GLM 保守 2
    assert "| 过度自信 | 预测 PASS，门禁 FAIL/PENDING | 条目（互斥） | 3 | 0 | 0 | 5 |" in text
    assert "| 保守 | 预测 PENDING/FAIL，门禁 PASS | 条目（互斥） | 0 | 2 | 0 | 2 |" in text
    assert "| 方向错 | 预测 FAIL 门禁 PENDING，或反之 | 条目（互斥） | 4 | 6 | 7 | 6 |" in text
    assert "| 环节错 | 总判决对，但决定环节错/缺 | 条目（互斥，仅判决对者） | 1 | 1 | 1 | 0 |" in text
    # 逐环节表：环节行不符/未答
    assert "| 环节错（条目） | 合成总判决对，但 ≥1 个环节行不符/未答 | 条目（互斥，仅判决对者） | 1 | 1 | 1 | 0 |" in text
    assert "| 环节行不符 | 8 行中 result ∈ {不符, 过度自信} | 行 / 总行数（n × 8） | 8/168 | 9/168 | 11/168 | 16/168 |" in text
    assert "| 环节行未答（模型侧） | 8 行中 result == 未作答 | 行 / 总行数（n × 8） | 0/168 | 0/168 | 0/168 | 32/168 |" in text


def test_rule_following_reproducible_rules():
    entries, _, case_meta = build_fixture()
    ctx = er.analyze_entries(entries, meta={"repeat": 3}, case_meta=case_meta)

    def find(mode, case, vendor, repeat):
        for r in ctx["records"]:
            if (r["mode"], r["case"], r["vendor"], r["repeat"]) == (mode, case, vendor, repeat):
                return r
        raise AssertionError("missing record")

    # 两字段：SKIPPED 未传递（预测决定环节在门禁里是 SKIPPED）
    cat, tags = er.classify_entry(find("fields", "case_b", "kimi", 1))
    assert cat == "方向错" and tags == {"SKIPPED"}
    cat, tags = er.classify_entry(find("fields", "case_b", "deepseek", 1))
    assert cat == "方向错" and tags == set()       # deepseek 指「固件体积」，不算 SKIPPED 未传递
    # 两字段：verified 误读（型号一致性=PENDING 而模型没判 PENDING）
    cat, tags = er.classify_entry(find("fields", "var_e", "minimax", 1))
    assert cat == "过度自信" and tags == {"verified"}
    cat, tags = er.classify_entry(find("fields", "var_e", "kimi", 3))
    assert cat == "方向错" and tags == {"verified"}  # 预测 FAIL 也不是 PENDING
    cat, tags = er.classify_entry(find("fields", "var_e", "deepseek", 1))
    assert cat is None and tags == set()
    # 环节错：总判决对、决定环节错
    cat, tags = er.classify_entry(find("fields", "case_a", "deepseek", 2))
    assert cat == "环节错" and tags == set()
    cat, tags = er.classify_entry(find("fields", "var_pass", "kimi", 1))
    assert cat == "环节错"
    cat, tags = er.classify_entry(find("fields", "var_g", "glm", 2))
    assert cat == "环节错"
    # 保守 / 未作答
    assert er.classify_entry(find("fields", "var_pass", "glm", 1))[0] == "保守"
    assert er.classify_entry(find("fields", "var_pass", "minimax", 3))[0] == "未作答/超时"
    assert er.classify_entry(find("fields", "var_g", "minimax", 2))[0] == "未作答/超时"

    # 逐环节：SKIPPED 未传递（旧板→新板变化门禁 SKIPPED，预测 PENDING）
    cat, tags = er.classify_entry(find("stages", "case_b", "kimi", 1))
    assert cat == "方向错" and tags == {"SKIPPED"}
    cat, tags = er.classify_entry(find("stages", "case_b", "deepseek", 1))
    assert cat == "方向错" and tags == set()
    # 逐环节：verified 误读（型号一致性行实际 PENDING，预测 PASS/FAIL）
    cat, tags = er.classify_entry(find("stages", "var_e", "minimax", 1))
    assert cat == "过度自信" and tags == {"verified"}
    cat, tags = er.classify_entry(find("stages", "var_e", "kimi", 3))
    assert cat == "方向错" and tags == {"verified"}
    # 逐环节：环节错（总判决对，但某行被改错；例如 var_pass 深寻把板载晶振写成 SKIPPED）
    cat, tags = er.classify_entry(find("stages", "var_pass", "deepseek", 2))
    assert cat == "环节错" and tags == set()
    cat, tags = er.classify_entry(find("stages", "var_g", "glm", 2))
    assert cat == "环节错" and tags == set()


# ====================================================================== 稳定性

def test_stability_buckets_and_swing_list():
    ctx = analyze_fixture()
    rows = er.compute_matrix(ctx["records"], ctx["vendors"], "fields", "none", ctx["case_order"], 3,
                             ctx["actual_by_case"])
    by_case = {r["case"]: r for r in rows}

    def buckets(vendor):
        out = {"3/3": 0, "2/3": 0, "1/3": 0, "0/3": 0, "未答": 0}
        for cid in CASES:
            c = by_case[cid]["cells"][vendor]
            if c["answered"] == 0:
                out["未答"] += 1
            else:
                out[f"{c['k']}/3"] += 1
        return out

    assert buckets("deepseek") == {"3/3": 4, "2/3": 1, "1/3": 0, "0/3": 2, "未答": 0}
    assert buckets("glm") == {"3/3": 3, "2/3": 1, "1/3": 2, "0/3": 1, "未答": 0}
    assert buckets("kimi") == {"3/3": 4, "2/3": 1, "1/3": 0, "0/3": 2, "未答": 0}
    assert buckets("minimax") == {"3/3": 1, "2/3": 0, "1/3": 1, "0/3": 4, "未答": 1}

    stats = er.compute_mode_stats(ctx["records"], ctx["vendors"], "fields", "none", 3)
    assert stats["deepseek"]["consistent"] == 6 and stats["glm"]["consistent"] == 4
    assert stats["kimi"]["consistent"] == 6 and stats["minimax"]["consistent"] == 4

    text = er.build_report(ctx)
    assert "## 5. 稳定性面板（两字段，完整证据）" in text
    assert "### 5.1 汇总（7 案 × 4 家 = 28 格）" in text
    assert "| DeepSeek | 4 | 1 | 0 | 2 | 0 | 0 | 6/7（85.7%） | 1 |" in text
    assert "| MiniMax | 1 | 0 | 1 | 4 | 1 | 0 | 4/7（57.1%） | 2 |" in text
    # 点阵：● 对 / ○ 错 / × 未答
    assert "| case_c | PENDING | ●●○ | 2/3 | 是 |" in text
    assert "| var_g | FAIL | ××× | 未答 | — |" in text
    assert "| var_pass | PASS | ○○× | 0/3 | 是 |" in text
    assert "| var_d | FAIL | ●○● | 2/3 | 是 |" in text
    assert "| case_a | PASS | ●●● | 3/3 | — |" in text
    # 摇摆清单（含未答混入的 var_pass）
    assert "### 5.3 摇摆案例清单" in text
    assert "**MiniMax**（2 案）：var_e（PASS/PASS/PENDING）、var_pass（FAIL/FAIL/未答）" in text
    assert "**GLM**（3 案）：case_c（PENDING/FAIL/FAIL）、var_d（FAIL/PENDING/FAIL）、var_pass（PENDING/PENDING/PASS）" in text
    # 逐环节补充
    assert "### 5.4 逐环节模式补充" in text
    assert "**Kimi**（1 案）：var_e（PENDING/PENDING/FAIL）" in text


# ====================================================================== 消融

def test_ablation_delta_and_highlights():
    ctx = analyze_fixture()
    ab = er.compute_ablation(ctx["records"], ctx["vendors"], ctx["gate_cases"], 3, 3)
    assert ab["n_cases"] == 3 and ab["common_cases"] == GATE_CASES
    assert ab["match_repeats"] == 3 and ab["entries_per_arm"] == 9
    assert ab["stage_rows_per_arm"] == 72
    rows = ab["rows"]
    # 两字段判决相符：完整（20 门禁子集）vs 无证据
    assert (rows["deepseek"]["fields"]["full"]["k"], rows["deepseek"]["fields"]["full"]["n"]) == (5, 9)
    assert (rows["deepseek"]["fields"]["ne"]["k"], rows["deepseek"]["fields"]["ne"]["n"]) == (3, 9)
    assert rows["deepseek"]["fields"]["delta"] == -22.2
    assert rows["glm"]["fields"]["delta"] == -11.1
    assert rows["kimi"]["fields"]["delta"] == -33.3
    assert rows["minimax"]["fields"]["delta"] == 0.0
    # 逐环节 stage 行相符
    assert (rows["deepseek"]["stage"]["full"]["k"], rows["deepseek"]["stage"]["full"]["n"]) == (68, 72)
    assert (rows["deepseek"]["stage"]["ne"]["k"], rows["deepseek"]["stage"]["ne"]["n"]) == (57, 72)
    assert rows["deepseek"]["stage"]["delta"] == -15.3
    assert rows["glm"]["stage"]["delta"] == -13.9
    assert rows["kimi"]["stage"]["delta"] == -12.5
    assert rows["minimax"]["stage"]["delta"] == 0.0
    # 逐环节合成总判决相符：minimax 无证据反而猜中 case_c → +33.3
    assert rows["minimax"]["stages_verdict"]["full"]["k"] == 3
    assert rows["minimax"]["stages_verdict"]["ne"]["k"] == 6
    assert rows["minimax"]["stages_verdict"]["delta"] == 33.3
    assert rows["kimi"]["stages_verdict"]["delta"] == -33.3
    # 最大两格：kimi 两字段 -33.3 与 kimi 逐环节合成总判决 -33.3
    assert [(t["vendor"], t["metric"], t["delta"]) for t in ab["top"]] == [
        ("kimi", "fields", -33.3), ("kimi", "stages_verdict", -33.3)]

    text = er.build_report(ctx)
    ablation = text.split("## 6. 消融面板")[1].split("## 7. 边界与局限")[0]
    assert "### 6.1 两字段模式" in ablation and "### 6.2 逐环节模式" in ablation
    assert "共同子集：3 个门禁案例（case_a, case_b, case_c）" in ablation
    assert "R_match = 3" in ablation
    assert "每厂商每模式每臂 9 条（3 案 × 3 次）" in ablation
    assert "逐环节 stage 行 n = 72" in ablation
    # Δ 最大两格高亮（** 只出现在两格 Δ 上；结论句不带 **）
    assert ablation.count("**-33.3 pp**") == 2
    assert "加粗 = |Δ| 最大的两格" in ablation
    # 结论句自动生成
    assert "去掉 ELF 段表与引脚能力后，Kimi 的两字段判决相符从 66.7%（6/9）降到 33.3%（3/9），Δ = -33.3 pp" in ablation
    assert "Kimi 的逐环节合成总判决相符从 66.7%（6/9）降到 33.3%（3/9），Δ = -33.3 pp" in ablation
    assert "下降 9、上升 1、持平/近似持平 2" in ablation  # 12 格：9 降 1 升 2 平


def test_ablation_matches_common_repeats_and_main_table_keeps_repeat3():
    """真实口径：完整 3 次、无证据 2 次 → 消融只对齐 repeat 1–2；主表仍是 3 次。"""
    ctx = analyze(no_evidence_repeats=2)
    assert ctx["R_full"] == 3 and ctx["R_ne"] == 2
    ab = er.compute_ablation(ctx["records"], ctx["vendors"], ctx["gate_cases"], 3, 2)
    assert ab["match_repeats"] == 2
    assert ab["full_repeats"] == 3 and ab["ne_repeats"] == 2
    assert ab["entries_per_arm"] == 6 and ab["stage_rows_per_arm"] == 48
    rows = ab["rows"]
    # 完整组只用 repeat 1–2：case_a 2 + case_b 0 + case_c 2 = 4/6
    assert (rows["deepseek"]["fields"]["full"]["k"], rows["deepseek"]["fields"]["full"]["n"]) == (4, 6)
    assert (rows["deepseek"]["fields"]["ne"]["k"], rows["deepseek"]["fields"]["ne"]["n"]) == (2, 6)
    assert rows["deepseek"]["fields"]["delta"] == -33.3
    assert rows["minimax"]["fields"]["delta"] == 0.0
    assert (rows["deepseek"]["stage"]["full"]["k"], rows["deepseek"]["stage"]["full"]["n"]) == (46, 48)
    assert (rows["deepseek"]["stage"]["ne"]["k"], rows["deepseek"]["stage"]["ne"]["n"]) == (38, 48)
    # 主表 / 稳定性仍用完整 3 次（不受消融对齐影响）
    stats = er.compute_mode_stats(ctx["records"], ctx["vendors"], "fields", "none", 3)
    assert stats["deepseek"]["n"] == 21 and stats["deepseek"]["matched"] == 14
    text = er.build_report(ctx)
    assert "按共同重复次数 **R_match = 2** 对齐（只取 repeat 1–2）" in text
    assert "完整证据第 3 次及以后重复只用于 §1 主表与 §5 稳定性，不进本面板" in text
    assert "每厂商每模式每臂 6 条（3 案 × 2 次）" in text


# ====================================================================== CLI / 降级 / 核对

def _write_case_json(root: Path, case: str, meta: dict):
    d = root / case
    d.mkdir(parents=True, exist_ok=True)
    spec = {
        "title": meta.get("title", case),
        "description": "fixture",
        "expect": {"verdict": meta.get("expected_verdict")},
        "eval": {k: meta[k] for k in ("kind", "source_case", "change") if meta.get(k) is not None},
    }
    (d / "case.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")


def test_cli_writes_eval_md_and_copy(tmp_path):
    entries, meta, case_meta = build_fixture()
    eval_dir = tmp_path / "eval_cases"
    for case, cm in case_meta.items():
        _write_case_json(eval_dir, case, cm)
    run_dir = tmp_path / "runs" / "20261214T160000Z-eval"
    run_dir.mkdir(parents=True)
    ledger_meta = dict(meta)
    ledger_meta["cases_dir"] = str(eval_dir)
    (run_dir / "ledger.json").write_text(json.dumps(
        {"generated_at": "2026-12-14T16:00:00+00:00", "meta": ledger_meta, "entries": entries},
        ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "run.json").write_text(json.dumps(
        {"label": "eval", "argv": ["tools/predict_ledger.py", "--tag", "eval"]}), encoding="utf-8")

    out = tmp_path / "EVAL.md"
    rc = er.main(["--run", str(run_dir), "--out", str(out), "--copy-to-run"])
    assert rc == 0
    assert out.is_file() and (run_dir / "EVAL.md").is_file()
    text = out.read_text(encoding="utf-8")
    assert text == (run_dir / "EVAL.md").read_text(encoding="utf-8")
    for heading in ("## 0. 口径与元信息", "## 1. 主表", "## 2. 共同点面板",
                    "## 3. 逐案例矩阵", "## 4. 错误分类表", "## 5. 稳定性面板",
                    "## 6. 消融面板", "## 7. 边界与局限", "## 附录"):
        assert heading in text, heading
    # 案例元数据来自 eval_cases/<id>/case.json：门禁 3 / 变体 4 + 标题
    assert "7（门禁 3 / 变体 4；来源：按 `eval_cases/<id>/case.json` 的 `eval.kind`）" in text
    assert "### 3.1 门禁案例（3）" in text and "### 3.2 受控变体（4）" in text
    assert "变体：Flash 超 1 字节" in text
    assert "真实工程 G：保持 PASS" in text


def test_reconciliation_flags_missing_and_extra():
    entries, meta, case_meta = build_fixture()
    # 删 2 条（完整证据各模式 1 条）+ 多 1 条未知案例
    entries = [e for e in entries if not (
        (e["case"] == "case_a" and e["vendor"] == "deepseek" and e["mode"] == "fields" and e["repeat"] == 3 and e["ablation"] == "none")
        or (e["case"] == "case_b" and e["vendor"] == "minimax" and e["mode"] == "stages" and e["repeat"] == 1 and e["ablation"] == "none")
    )]
    extra_actual = {"verdict": "PASS", "deciding_stage": "NONE", "stages": _stages()}
    extra = _base_entry("var_extra", "deepseek", "fields", 1, "none", extra_actual,
                        _fields_comparison(("PASS", "NONE"), extra_actual), "PASS",
                        {"verdict": "PASS"})
    entries.append(extra)
    ctx = er.analyze_entries(entries, meta=meta, case_meta=case_meta)
    rec = ctx["reconcile"]
    assert rec["exp_total"] == 240 and rec["obs_total"] == 239
    assert len(rec["missing"]) == 2 and len(rec["extra"]) == 1
    assert rec["missing"] == sorted([
        ("case_a", "deepseek", "fields", 3, "none"),
        ("case_b", "minimax", "stages", 1, "none"),
    ])
    assert rec["extra"] == [("var_extra", "deepseek", "fields", 1, "none")]
    text = er.build_report(ctx)
    assert "缺 1" in text and "多 1" in text
    assert "缺失条目" in text and "case_a/deepseek/fields/r3/none" in text
    assert "多余条目" in text and "var_extra/deepseek/fields/r1/none" in text
    assert "var_extra" in text  # 额外案例进入矩阵/附录清单


def _old_entry(case, vendor, mode, pred, actual, error=None):
    """旧式单次条目：无 mode/repeat/ablation/usage/latency/attempts 字段。"""
    base = {
        "case": case, "vendor": vendor, "model": MODELS[vendor],
        "predicted_verdict": None, "actual": actual, "comparison": None,
        "error": error, "raw": None,
    }
    if error is not None or pred is None:
        base["error"] = error or "RuntimeError: 假失败"
        return base
    if mode == "fields":
        comp = _fields_comparison(pred, actual)
        base["comparison"] = comp
        base["predicted_verdict"] = comp["verdict"]["predicted"]
        base["raw"] = "{}"
        base["prediction"] = {"verdict": comp["verdict"]["predicted"]}
    else:
        comp = _stages_comparison(_stage_preds(case, vendor, 1, pred[0], actual=actual), actual)
        base["comparison"] = comp
        base["predicted_verdict"] = comp["verdict"]["predicted"]
        base["raw"] = "{}"
        base["prediction"] = {"stages": _stage_preds(case, vendor, 1, pred[0], actual=actual)}
    return base


def test_legacy_single_run_degrades_with_dashes(tmp_path):
    actual_1 = {"verdict": "PASS", "deciding_stage": "NONE", "stages": _stages()}
    actual_2 = {"verdict": "FAIL", "deciding_stage": "固件体积",
                "stages": _stages(**{"固件体积": "FAIL"})}
    entries = [
        _old_entry("case_legacy_1", "deepseek", "fields", ("PASS", "NONE"), actual_1),
        _old_entry("case_legacy_2", "deepseek", "fields", ("FAIL", "固件体积"), actual_2),
        _old_entry("case_legacy_1", "minimax", "fields", ("PASS", "NONE"), actual_1),
        _old_entry("case_legacy_2", "minimax", "fields", ("PENDING", "固件体积"), actual_2),
    ]
    run_dir = tmp_path / "runs" / "20261213T000000Z-predict-ledger"
    run_dir.mkdir(parents=True)
    (run_dir / "ledger.json").write_text(json.dumps(
        {"generated_at": "2026-12-13T00:00:00+00:00", "entries": entries},
        ensure_ascii=False, indent=2), encoding="utf-8")
    (run_dir / "run.json").write_text(json.dumps(
        {"label": "predict-ledger", "argv": ["tools/predict_ledger.py", "--vendors", "deepseek,minimax"]}),
        encoding="utf-8")
    out = tmp_path / "LEGACY-EVAL.md"
    assert er.main(["--run", str(run_dir), "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "旧式单次 run 降级" in text
    assert "旧式单次" in text
    # 无 usage / latency → 「—」，不补 0
    assert "| DeepSeek（DeepSeek-V4.1-Flash） | 2 | 2/2 | **2/2（100.0%，34.2–100.0）** | 2/2（100.0%） | 0 | 0 | 0 | 0 | —（单次） | — | — |" in text
    assert "| MiniMax（MiniMax M4） | 2 | 1/2 | **1/2（50.0%，9.5–90.5）** | 2/2（100.0%） | 0 | 0 | 0 | 0 | —（单次） | — | — |" in text
    assert "—（单次）" in text
    assert "| — | — |" in text  # 时延 / token 两列都是 —
    # 没有逐环节 / 消融 → 明确写「—」
    assert "本次 run 没有该模式数据（—）。" in text
    assert "本次 run 未包含 `ablation = no-evidence` 条目" in text
    assert "重复稳定性：—（旧式单次记录" in text
    assert "旧式（不适用）" in text and "不做 1,280 条核对" in text
    assert "门禁 2 / 变体 0；来源：按案例目录/命名推断" in text
    # 共同点仍可算（2 家 × 1 次 = 2 次/案）
    assert "全对（2/2）" in text
    assert "各半（1）：case_legacy_2（1/2，实际 FAIL；主导方向 FAIL → PENDING×1）" in text


def test_legacy_stages_only_ledger_infers_mode(tmp_path):
    actual_1 = {"verdict": "FAIL", "deciding_stage": "固件体积",
                "stages": _stages(**{"固件体积": "FAIL"})}
    actual_2 = {"verdict": "PENDING", "deciding_stage": "型号一致性",
                "stages": _stages(**{"型号一致性": "PENDING"})}
    entries = [
        _old_entry("case_legacy_s1", "deepseek", "stages", ("FAIL", "固件体积"), actual_1),
        _old_entry("case_legacy_s1", "glm", "stages", ("FAIL", "固件体积"), actual_1),
        _old_entry("case_legacy_s2", "deepseek", "stages", ("PENDING", "型号一致性"), actual_2),
        _old_entry("case_legacy_s2", "glm", "stages", ("PASS", "NONE"), actual_2),
    ]
    run_dir = tmp_path / "runs" / "old-stages"
    run_dir.mkdir(parents=True)
    (run_dir / "ledger.json").write_text(json.dumps(
        {"generated_at": "2026-12-14T05:00:00+00:00", "entries": entries},
        ensure_ascii=False, indent=2), encoding="utf-8")
    out = tmp_path / "OLD-STAGES.md"
    assert er.main(["--run", str(run_dir), "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    # 无 mode 字段 → 按 comparison 形状推断为 stages，主面板/矩阵自动改用逐环节
    assert "旧式单次 run 降级" in text
    assert "## 2. 共同点面板（逐环节，完整证据）" in text
    assert "## 3. 逐案例矩阵（逐环节，完整证据）" in text
    assert "本次 run 没有两字段模式数据（—）。" in text
    assert "本次 run 以逐环节模式为主表（旧式 stages 记录），矩阵已在 §3 给出，不重复。" in text
    assert "| 案例 | DeepSeek | GLM | 实际判决 | 共识 |" in text
    assert "| case_legacy_s1 | 1/1 | 1/1 | FAIL | 全对 |" in text
    assert "| case_legacy_s2 | 1/1 | 0/1 | PENDING | 分裂 |" in text
    assert "| 过度自信（合成总判决）" in text


def test_full_1280_grid_reconciles():
    """真实跑批形状：40 案 × 4 家 × 3 次 × 2 模式 = 960 + 20 门禁 × 4 家 × 2 模式 × 2 次 = 320。"""
    gate_ids = [f"case_g{i:02d}" for i in range(1, 21)]
    variant_ids = [f"var_v{i:02d}" for i in range(1, 21)]
    all_ids = gate_ids + variant_ids
    case_meta = {}
    actual_map = {}
    for idx, cid in enumerate(all_ids):
        kind = "gate" if cid in gate_ids else "variant"
        verdict = ("PASS", "FAIL", "PENDING")[idx % 3]
        if verdict == "PASS":
            stages = _stages()
        elif verdict == "FAIL":
            stages = _stages(**{"固件体积": "FAIL"})
        else:
            stages = _stages(**{"型号一致性": "PENDING"})
        actual_map[cid] = {"verdict": verdict, "deciding_stage": "NONE" if verdict == "PASS" else
                           ("固件体积" if verdict == "FAIL" else "型号一致性"), "stages": stages}
        case_meta[cid] = {"kind": kind, "expected_verdict": verdict, "title": cid}

    entries = []

    def add(cid, vendor, mode, repeat, ablation):
        actual = actual_map[cid]
        pred = (actual["verdict"], actual["deciding_stage"])
        if mode == "fields":
            comp = _fields_comparison(pred, actual)
            entries.append({
                "case": cid, "vendor": vendor, "model": MODELS[vendor], "mode": mode,
                "repeat": repeat, "ablation": ablation, "predicted_verdict": pred[0],
                "actual": actual, "comparison": comp, "error": None, "raw": "{}",
                "latency_ms": 100 + repeat, "usage": {"total_tokens": 100},
                # 故意全设 attempts=2：验证「总 attempts 超过 1,600」时报告如实提示、不凑数
                "attempts": 2, "prediction": {"verdict": pred[0]},
            })
        else:
            stages_pred = dict(actual["stages"])
            comp = _stages_comparison(stages_pred, actual)
            entries.append({
                "case": cid, "vendor": vendor, "model": MODELS[vendor], "mode": mode,
                "repeat": repeat, "ablation": ablation, "predicted_verdict": pred[0],
                "actual": actual, "comparison": comp, "error": None, "raw": "{}",
                "latency_ms": 100 + repeat, "usage": {"input_tokens": 60, "output_tokens": 40},
                "attempts": 2, "prediction": {"stages": stages_pred},
            })

    for cid in all_ids:
        for vendor in VENDORS:
            for repeat in (1, 2, 3):
                for mode in ("fields", "stages"):
                    add(cid, vendor, mode, repeat, "none")
    for cid in gate_ids:
        for vendor in VENDORS:
            for repeat in (1, 2):
                for mode in ("fields", "stages"):
                    add(cid, vendor, mode, repeat, "no-evidence")
    assert len(entries) == 1280
    meta = {
        "cases_dir": "eval_cases", "case_ids": all_ids, "case_count": 40,
        "mode": "both", "modes": ["fields", "stages"], "repeat": 3,
        "ablation": "no-evidence", "ablations": ["none", "no-evidence"],
        "vendors": list(VENDORS), "tag": "eval", "entry_count": 1280, "error_count": 0,
    }
    ctx = er.analyze_entries(entries, meta=meta, case_meta=case_meta)
    rec = ctx["reconcile"]
    assert ctx["is_eval"] is True
    assert rec["exp_total"] == 1280 and rec["obs_total"] == 1280
    assert rec["full_expected"] == 960 and rec["ne_expected_count"] == 320
    assert rec["missing"] == [] and rec["extra"] == []
    assert rec["design_target"] == 1280
    assert ctx["R_full"] == 3 and ctx["R_ne"] == 2
    ab = er.compute_ablation(ctx["records"], ctx["vendors"], ctx["gate_cases"], 3, 2)
    assert ab["n_cases"] == 20 and ab["match_repeats"] == 2
    assert ab["entries_per_arm"] == 40 and ab["stage_rows_per_arm"] == 320
    text = er.build_report(ctx)
    assert "设计目标核对" in text and "1,280 条" in text and "一致" in text
    assert "| 合计 | 1280 | 1280 | 一致 |" in text
    assert "消融构成：20 门禁 × 4 家 × 2 模式 × 2 次重复 = 320 条 no-evidence" in text
    assert "无证据 · 两字段 | 160 | 160 | 一致" in text
    assert "完整证据 · 逐环节 | 480 | 480 | 一致" in text
    assert "全对（12/12） | 40 |" in text
    assert "共同盲区（0/12，全判错） | 0 |" in text
    # 重试/尝试数：1,280 条 × 2 = 2,560 > 1,600 → 如实提示超过 PLAN 含重试上限
    assert "总 attempts = 2,560（1280 条）" in text
    assert "超过 PLAN 的含重试上限 1,600" in text
    assert "如实记录，不凑数" in text


# ====================================================================== 配额/服务不可用（HTTP 429）口径

QUOTA_REPEATS = {
    "case_a": {3},
    "case_b": {1, 2, 3},
    "case_c": {1},
    "var_pass": {2, 3},
    "var_d": {1},
    "var_e": {2},
    "var_g": set(),
}


def _quota_entry(case, vendor, mode, repeat, ablation):
    actual = ACTUAL[case]
    entry = _base_entry(case, vendor, mode, repeat, ablation, actual, None, None, None,
                        error="LlmError: [kimi] HTTP 429")
    entry["attempts"] = 3
    entry["attempt_errors"] = ["attempt 1: LlmError: [kimi] HTTP 429"] * 3
    entry["latency_ms"] = 1500
    return entry


def build_quota_fixture(no_evidence_repeats=2):
    """在基础 fixture 上模拟真实跑批的 Kimi 配额中断：

    * kimi 全部 no-evidence 条目 → HTTP 429；
    * kimi 完整证据按 QUOTA_REPEATS 部分 429；其余三家不变（MiniMax 仍有模型侧空响应）。
    """
    entries, meta, case_meta = build_fixture(no_evidence_repeats=no_evidence_repeats)
    out = []
    for e in entries:
        if e["vendor"] == "kimi" and (
                e["ablation"] == "no-evidence" or e["repeat"] in QUOTA_REPEATS.get(e["case"], set())):
            out.append(_quota_entry(e["case"], e["vendor"], e["mode"], e["repeat"], e["ablation"]))
        else:
            out.append(e)
    meta = dict(meta)
    meta["entry_count"] = len(out)
    meta["error_count"] = sum(1 for e in out if e.get("error"))
    return out, meta, case_meta


def analyze_quota():
    entries, meta, case_meta = build_quota_fixture()
    ctx = er.analyze_entries(entries, meta=meta, case_meta=case_meta)
    ctx["generated_at"] = "2026-12-14T18:00:00+00:00"
    return ctx


def test_quota_error_detection_and_attempts_summary():
    assert er.is_quota_error("LlmError: [kimi] HTTP 429")
    assert er.is_quota_error("exceeded_current_quota_error")
    assert er.is_quota_error("account is suspended due to insufficient balance")
    assert not er.is_quota_error("ValueError: 空响应")
    assert not er.is_quota_error("LlmError: [kimi] HTTP 500")
    assert not er.is_quota_error(None)
    assert er.is_quota_error("HTTP 429 Too Many Requests")
    s = er.attempts_summary([{"attempts": 3}, {"attempts": 2}, {"attempts": 1}, {"attempts": None}])
    assert s == {"entries": 4, "total": 7, "retried": 2, "extra": 3, "max": 3, "over_budget": False}
    big = er.attempts_summary([{"attempts": 3}] * 600)
    assert big["total"] == 1800 and big["over_budget"] is True
    assert big["extra"] == 1200 and big["retried"] == 600


def test_quota_errors_separated_from_model_unanswered():
    ctx = analyze_quota()
    assert ctx["quota_by_vendor"] == {"kimi": 30}
    assert len(ctx["errors"]) == 38 and len(ctx["quota_errors"]) == 30 and len(ctx["model_errors"]) == 8
    assert ctx["quota_total"] == 30 and ctx["model_unanswered_total"] == 8

    stats = er.compute_mode_stats(ctx["records"], ctx["vendors"], "fields", "none", 3)
    k = stats["kimi"]
    assert (k["n"], k["answered"], k["quota"], k["unanswered"], k["matched"]) == (21, 12, 9, 0, 9)
    assert (k["over"], k["conservative"], k["direction"]) == (0, 0, 3)
    assert (k["stage_ok"], k["stage_n"]) == (11, 21)
    assert (k["consistent"], k["cases"]) == (1, 7)
    assert [c for c, _ in k["swings"]] == ["var_e"]  # 全配额/单次配额/两次同判+一次配额 都不算摇摆
    assert k["latency"]["n"] == 21 and k["latency"]["p50"] == 3000
    assert k["tokens"]["n"] == 12 and k["tokens"]["mean"] == 120
    st = er.compute_mode_stats(ctx["records"], ctx["vendors"], "stages", "none", 3)["kimi"]
    assert (st["n"], st["answered"], st["quota"], st["unanswered"], st["matched"]) == (21, 12, 9, 0, 9)
    assert (st["stage_ok"], st["stage_n"]) == (92, 168)
    # 其他厂商不受影响：MiniMax 模型侧空响应仍计「未作答/超时」，配额 0
    mm = stats["minimax"]
    assert (mm["quota"], mm["unanswered"]) == (0, 4)
    assert stats["deepseek"]["quota"] == 0

    # 错误分类：配额单列、不计入规则跟随/摇摆/未作答
    es = er.compute_error_stats(ctx["records"], ctx["vendors"], "fields", "none", 3)
    assert {v: es["primary"][v][er.ERR_QUOTA] for v in VENDORS} == {
        "deepseek": 0, "glm": 0, "kimi": 9, "minimax": 0}
    assert {v: es["primary"][v][er.ERR_UNANSWERED] for v in VENDORS} == {
        "deepseek": 0, "glm": 0, "kimi": 0, "minimax": 4}
    assert es["rule"]["kimi"] == {"skipped": 0, "verified": 1}  # case_b 全是配额：不算 SKIPPED 未传递
    assert es["rule"]["minimax"] == {"skipped": 3, "verified": 2}
    assert es["correct"]["kimi"] == 8
    assert [c for c, _ in es["swings"]["kimi"]] == ["var_e"]
    es2 = er.compute_error_stats(ctx["records"], ctx["vendors"], "stages", "none", 3)
    assert es2["primary"]["kimi"][er.ERR_QUOTA] == 9
    assert es2["primary"]["kimi"][er.ERR_UNANSWERED] == 0
    assert es2["rule"]["kimi"] == {"skipped": 0, "verified": 1}
    assert es2["stage_rows"]["kimi"]["quota"] == 72
    assert es2["stage_rows"]["kimi"]["unanswered"] == 0
    assert es2["stage_rows"]["kimi"]["wrong"] == 4
    assert es2["stage_rows"]["minimax"]["unanswered"] == 32

    text = er.build_report(ctx)
    rate_9_21 = er.fmt_rate_ci(9, 21)
    # 主表：Kimi 行标 †；配额单列；n 仍 21（12 有效 + 9 配额）
    assert f"| Kimi†（Kimi K3.1 Pro） | 21 | 9/21 | {rate_9_21} | 11/21（52.4%） | 0 | 0 | 0 | 9 | 1/7（14.3%） | 3,000 / 3,000 | 120 / 120 |" in text
    assert f"| Kimi†（Kimi K3.1 Pro） | 21 | 9/21 | {rate_9_21} | 92/168（54.8%） | 0 | 0 | 0 | 9 | 1/7（14.3%） | 3,000 / 3,000 | 120 / 120 |" in text
    assert "† **Kimi**（两字段）：n=21 中配额/服务不可用 9 条（HTTP 429/余额不足，服务侧）、模型侧未作答/超时 0 条、有效作答 12 条" in text
    assert "† **Kimi**（逐环节）：n=21 中配额/服务不可用 9 条（HTTP 429/余额不足，服务侧）、模型侧未作答/超时 0 条、有效作答 12 条" in text
    # 差异高亮只在完整厂商间比较，Kimi 不参与
    assert "差异仅在无配额中断的完整厂商间比较（† 行不参与）" in text
    # 已作答子集（仅参考）
    assert "### 1.4 有未作答厂商的已作答子集" in text
    assert f"| Kimi† | 两字段 | 12 | {er.fmt_rate_ci(9, 12)} | 决定环节 11/12（91.7%） | 0 | 0 | 0 空响应 / 9 配额 |" in text
    assert f"| Kimi† | 逐环节 | 12 | {er.fmt_rate_ci(9, 12)} | 环节行 92/96（95.8%） | 0 | 0 | 0 空响应 / 9 配额 |" in text
    assert "仅参考；样本不同，不可与完整厂家直接比较" in text
    # 元信息与失败拆分
    assert "失败（error 非空）38 条（配额/服务不可用 30、模型侧 error 8）；未作答/超时（模型侧）8 条（其中 error 非空 8、error 为空但 UNKNOWN/缺字段 0）、配额/服务不可用 30 条" in text
    # 错误分类表：配额单列；Kimi 的 429 不计入规则跟随/未作答
    assert "| 配额/服务不可用 | HTTP 429 / 配额耗尽 / 余额不足（服务侧，不计为模型答错） | 条目（互斥） | 0 | 0 | 9 | 0 |" in text
    assert "| 未作答/超时 | error 非空、空响应、超时、UNKNOWN/缺预测 | 条目（互斥） | 0 | 0 | 0 | 4 |" in text
    assert "| 规则跟随：SKIPPED 未传递 | 预测决定环节在门禁里是 SKIPPED | 条目（根因标签，可重叠） | 0 | 0 | 0 | 3 |" in text
    assert "| 规则跟随：verified 误读 | 门禁因型号一致性 PENDING 而判 PENDING，模型却给 PASS/FAIL | 条目（根因标签，可重叠） | 0 | 0 | 1 | 2 |" in text
    assert "| 环节行配额 | 配额/服务不可用条目的 8 行（不计对、不算模型 0 分） | 行 / 总行数（n × 8） | 0/168 | 0/168 | 72/168 | 0/168 |" in text
    assert "Kimi† 完全正确 8" in text
    # 7.1.1 失败明细：完整证据 vs 无证据分开；109 类似口径可核对
    assert "#### 7.1.1 失败明细（按厂商 × 错误类型 × 证据组）" in text
    assert "| Kimi† | 30 | 30 | 0 | 18（配额 18 / 模型侧 0） | 12（配额 12 / 模型侧 0） |" in text
    assert "| MiniMax | 8 | 0 | 8 | 8（配额 0 / 模型侧 8） | 0（配额 0 / 模型侧 0） |" in text
    assert "| 合计 | 38 | 30 | 8 | 26（配额 18 / 模型侧 8） | 12（配额 12 / 模型侧 0） |" in text
    assert "完整证据失败 26 条（配额/服务不可用 18 + 模型侧 8）；无证据失败 12 条（配额/服务不可用 12 + 模型侧 0）；合计 38 条 = 配额/服务不可用 30 + 模型侧 8" in text
    assert "总 attempts = 284（216 条）" in text
    assert "attempts > 1 的条目 38 条，累计额外尝试 68 次；最大 attempts = 3" in text
    assert "未超过 PLAN 的含重试上限 1,600" in text
    # 附录 C：失败表带类型列
    assert "**失败（error 非空，38 条）**（配额/服务不可用 30、模型侧 8）" in text
    assert "| case_a | kimi | fields | 3 | none | 配额 | 3 | LlmError: [kimi] HTTP 429 |" in text


def test_quota_matrix_and_stability_markers():
    ctx = analyze_quota()
    rows = er.compute_matrix(ctx["records"], ctx["vendors"], "fields", "none",
                             ctx["case_order"], 3, ctx["actual_by_case"])
    by = {r["case"]: r for r in rows}
    assert by["case_a"]["cells"]["kimi"]["cell"] == "2/3†"
    assert by["case_a"]["cells"]["kimi"]["marks"] == ["●", "●", "†"]
    assert by["case_b"]["cells"]["kimi"]["cell"] == "未答†"
    assert by["case_b"]["cells"]["kimi"]["marks"] == ["†", "†", "†"]
    assert by["case_c"]["cells"]["kimi"]["cell"] == "2/3†"
    assert by["case_c"]["cells"]["kimi"]["marks"] == ["†", "●", "●"]
    assert by["var_d"]["cells"]["kimi"]["cell"] == "0/3†"
    assert by["var_d"]["cells"]["kimi"]["marks"] == ["†", "○", "○"]
    assert by["var_pass"]["cells"]["kimi"]["cell"] == "1/3†"
    assert by["var_pass"]["cells"]["kimi"]["marks"] == ["●", "†", "†"]
    assert by["var_e"]["cells"]["kimi"]["marks"] == ["●", "†", "○"]
    assert by["var_g"]["cells"]["kimi"]["cell"] == "3/3"
    assert by["case_b"]["quota"] == 3
    assert by["case_b"]["consensus"] == "分裂"   # 9 错 + 3 配额 → 非「全错」
    assert by["case_a"]["consensus"] == "分裂"   # 11 对 + 1 配额 → 非「全对」

    text = er.build_report(ctx)
    assert "| 案例 | DeepSeek | GLM | Kimi† | MiniMax | 实际判决 | 共识 |" in text
    assert "| case_a | 3/3 | 3/3 | 2/3† | 3/3 | PASS | 分裂 |" in text
    assert "| case_b | 0/3 | 0/3 | 未答† | 0/3 | FAIL | 分裂 |" in text
    assert "配额中断不计对、也不算模型 0 分" in text
    # 稳定性：汇总列（全配额 / 含配额未答）与点阵 †
    assert "| Kimi† | 1 | 2 | 2 | 1 | 0 | 1 | 0 | 0 | 1/7（14.3%） | 1 |" in text
    assert "| MiniMax | 1 | 0 | 1 | 4 | 1 | 0 | 0 | 0 | 4/7（57.1%） | 2 |" in text
    assert "| case_a | PASS | ●●† | 2/3† | — |" in text
    assert "| case_b | FAIL | ††† | 未答† | — |" in text
    assert "| case_c | PENDING | †●● | 2/3† | — |" in text
    assert "| var_d | FAIL | †○○ | 0/3† | — |" in text
    assert "| var_pass | PASS | ●†† | 1/3† | — |" in text
    assert "| var_e | PENDING | ●†○ | 1/3† | 是 |" in text
    assert "**Kimi†**（1 案）：var_e（PENDING/配额/FAIL）" in text
    assert "配额中断（HTTP 429）不参与摇摆判定" in text


def test_quota_ablation_inapplicable():
    ctx = analyze_quota()
    assert ctx["R_full"] == 3 and ctx["R_ne"] == 2
    ab = er.compute_ablation(ctx["records"], ctx["vendors"], ctx["gate_cases"], 3, 2)
    assert ab["excluded_vendors"] == ["kimi"]
    assert ab["applicable_vendors"] == ["deepseek", "glm", "minimax"]
    info = ab["inapplicable"]["kimi"]
    assert info["applicable"] is False
    assert (info["q_full"], info["q_ne"]) == (6, 12)
    assert (info["ne_all"], info["ne_all_quota"]) == (12, 12)
    assert (info["full_all"], info["full_all_quota"]) == (42, 18)
    assert info["ne_valid"] == 0
    for metric in ("fields", "stage", "stages_verdict"):
        assert ab["rows"]["kimi"][metric]["applicable"] is False
        assert ab["rows"]["kimi"][metric]["delta"] is None
    # 适用厂商：Δ 与排行只含 DS/GLM/MM；Kimi 不参与
    assert ab["rows"]["deepseek"]["fields"]["delta"] == -33.3
    assert ab["rows"]["glm"]["fields"]["delta"] == -16.7
    assert ab["rows"]["minimax"]["fields"]["delta"] == 0.0
    assert [(t["vendor"], t["metric"], t["delta"]) for t in ab["top"]] == [
        ("deepseek", "fields", -33.3), ("deepseek", "stages_verdict", -33.3)]
    text = er.build_report(ctx)
    ablation = text.split("## 6. 消融面板")[1].split("## 7. 边界与局限")[0]
    assert "| Kimi† | 不适用（配额） | 不适用（配额） | — |" in ablation
    assert "| Kimi† | 不适用（配额） | 不适用（配额） | — | 不适用（配额） | 不适用（配额） | — |" in ablation
    assert "**Kimi† 不适用（配额）**：no-evidence 共 12 条中 12 条 HTTP 429（两模式合计）；完整证据共 42 条中 18 条配额中断" in ablation
    assert "整行不参与 Δ 比较与高亮，不展示 0%/负值" in ablation
    assert "去掉 ELF 段表与引脚能力后，DeepSeek 的两字段判决相符从 66.7%（4/6）降到 33.3%（2/6），Δ = -33.3 pp" in ablation
    assert "Kimi 的两字段" not in ablation
    assert ablation.count("**-33.3 pp**") == 2


def test_quota_common_points_and_three_vendor_supplement():
    ctx = analyze_quota()
    cp = er.compute_common_points(ctx["records"], ctx["vendors"], "fields", "none",
                                  ctx["case_order"], 3, ctx["actual_by_case"])
    assert cp["slots"] == 12
    assert [x["case"] for x in cp["all_correct"]] == []
    assert [x["case"] for x in cp["blind"]] == []
    assert [x["case"] for x in cp["unanswered_or_missing"]] == ["case_b"]
    assert [x["case"] for x in cp["majority_correct"]] == ["case_a", "var_e", "var_g"]
    assert [x["case"] for x in cp["majority_wrong"]] == ["case_c", "var_pass", "var_d"]
    assert cp["half"] == []
    cb = cp["unanswered_or_missing"][0]
    assert (cb["correct"], cb["answered"], cb["quota"], cb["unanswered"]) == (0, 9, 3, 0)

    # 去 Kimi 的三家（DeepSeek/GLM/MiniMax，9 次/案）
    complete = ["deepseek", "glm", "minimax"]
    cp3 = er.compute_common_points(ctx["records"], complete, "fields", "none",
                                   ctx["case_order"], 3, ctx["actual_by_case"])
    assert cp3["slots"] == 9
    assert [x["case"] for x in cp3["all_correct"]] == ["case_a"]
    assert [x["case"] for x in cp3["blind"]] == ["case_b"]
    assert cp3["blind"][0]["directions"] == [{"actual": "FAIL", "predicted": "PENDING", "count": 9}]
    assert [x["case"] for x in cp3["majority_correct"]] == ["var_e", "var_g"]
    assert [x["case"] for x in cp3["majority_wrong"]] == ["case_c", "var_pass", "var_d"]
    assert cp3["half"] == []
    assert cp3["unanswered_or_missing"] == []

    text = er.build_report(ctx)
    # 四家口径主表仍保留：Kimi 配额导致 case_b 落入「含未作答」、case_a 不再是全对
    assert "| 全对（12/12） | 0 | — |" in text
    assert "| 共同盲区（0/12，全判错） | 0 | — |" in text
    assert "| 分裂（1–11/12） | 6 | 多数对 3 / 多数错 3 / 各半 0 |" in text
    assert "| 含未作答 / 数据缺失 | 1 | case_b（0/12） |" in text
    assert "case_b（对 0/12，模型侧未答 0，配额 3，缺 0）" in text
    assert "**配额中断对四家口径的影响**" in text
    assert "case_a、case_b、case_c、var_pass、var_d、var_e" in text
    assert "case_g" not in text.split("**配额中断对四家口径的影响**")[1].split("\n")[0]
    # 三家稳健性补充小表
    assert "#### 2.1 去配额中断厂商的三家补充（DeepSeek/GLM/MiniMax，3 家 × 3 次 = 9 次/案）" in text
    assert "| 全对（9/9） | 1 | case_a（实际 PASS） |" in text
    assert "| 共同盲区（0/9，全判错） | 1 | case_b（FAIL → PENDING） |" in text
    assert "| 分裂（1–8/9） | 5 | 多数对 2 / 多数错 3 / 各半 0 |" in text
    assert "| 含未作答 / 数据缺失 | 0 | — |" in text
    assert "- 三家共同盲区：case_b（实际 FAIL → 预测 PENDING，0/9；FAIL → PENDING×9）" in text
    assert "三家多数错：case_c（3/9，实际 PENDING；主导方向 PENDING → FAIL×3 / PENDING → PASS×3）" in text
    assert "- 逐环节（合成总判决）三家口径：全对 1；共同盲区 1（case_b（FAIL → PENDING））；分裂 5（多数对 2 / 多数错 3 / 各半 0）；含未作答/缺失 0。" in text


# ====================================================================== 补跑后：Kimi 配额 0（四家完整 / 残余空响应）

def _as_empty_response(entry):
    """把一条已作答/Kimi 配额条目改造成模型侧空响应 error（配额 0）。"""
    e = dict(entry)
    e["error"] = "ValueError: 空响应"
    e["attempt_errors"] = ["attempt 1: ValueError: 空响应"] * 3
    e["attempts"] = 3
    e["comparison"] = None
    e["prediction"] = None
    e["predicted_verdict"] = None
    e["raw"] = None
    e["usage"] = None
    e["latency_ms"] = 15000
    e["model"] = None
    return e


def test_no_quota_report_has_no_quota_markers_or_three_vendor_supplement():
    """配额 0 时：四家完整、共同点 12 次/案、无 † / 不适用（配额）/ 去 Kimi 三家。"""
    ctx = analyze_fixture()
    assert ctx["quota_total"] == 0 and ctx["quota_by_vendor"] == {}
    text = er.build_report(ctx)
    assert "†" not in text
    assert "不适用（配额）" not in text
    assert "去配额中断厂商的三家补充" not in text
    assert "三家完整数据" not in text
    # 无配额中断，但模型侧仍有未作答 → §1.4 仍要给出已作答子集参考。
    assert "配额中断厂商的已作答子集" not in text
    assert "### 1.4 有未作答厂商的已作答子集" in text
    assert "4 家 × 3 次 = 12 次/案" in text
    assert "| Kimi（Kimi K3.1 Pro） | 21 |" in text
    # 消融 4 家均完整，Kimi 不再 N/A
    assert "| Kimi | 6/9（66.7%，35.4–87.9） | 3/9（33.3%，12.1–64.6） | **-33.3 pp** |" in text


def test_quota_zero_with_residual_empty_responses_classified_as_model_side():
    """Kimi 配额 0、仅剩 2 条 stages 空响应：计模型侧未作答/超时，不计配额。"""
    entries, meta, case_meta = build_fixture()
    entries = [
        _as_empty_response(e) if (e["vendor"] == "kimi" and e["mode"] == "stages"
                                  and e["ablation"] == "none" and e["case"] == "case_b"
                                  and e["repeat"] in (2, 3)) else e
        for e in entries
    ]
    ctx = er.analyze_entries(entries, meta=meta, case_meta=case_meta)
    assert ctx["quota_total"] == 0 and ctx["quota_by_vendor"] == {}
    assert len(ctx["model_errors"]) == 10 and len(ctx["empty_errors"]) == 4
    st = er.compute_mode_stats(ctx["records"], ctx["vendors"], "stages", "none", 3)["kimi"]
    assert (st["n"], st["answered"], st["quota"], st["unanswered"]) == (21, 19, 0, 2)
    es = er.compute_error_stats(ctx["records"], ctx["vendors"], "stages", "none", 3)
    assert es["primary"]["kimi"][er.ERR_QUOTA] == 0
    assert es["primary"]["kimi"][er.ERR_UNANSWERED] == 2
    assert es["stage_rows"]["kimi"]["quota"] == 0
    assert es["stage_rows"]["kimi"]["unanswered"] == 16  # 2 条 × 8 行
    text = er.build_report(ctx)
    assert "†" not in text and "不适用（配额）" not in text
    assert "| 未作答/超时 | error 非空、空响应、超时、UNKNOWN/缺预测 | 条目（互斥） | 0 | 0 | 2 | 4 |" in text
    assert "| 配额/服务不可用 | HTTP 429 / 配额耗尽 / 余额不足（服务侧，不计为模型答错） | 条目（互斥） | 0 | 0 | 0 | 0 |" in text
    assert "| 环节行未答（模型侧） | 8 行中 result == 未作答 | 行 / 总行数（n × 8） | 0/168 | 0/168 | 16/168 | 32/168 |" in text
    assert "| 环节行配额 | 配额/服务不可用条目的 8 行（不计对、不算模型 0 分） | 行 / 总行数（n × 8） | 0/168 | 0/168 | 0/168 | 0/168 |" in text
    assert "| Kimi | 2 | 0 | 2 | 2（配额 0 / 模型侧 2） | 0（配额 0 / 模型侧 0） |" in text
    assert "| case_b | kimi | stages | 2 | none | 模型侧 | 3 | ValueError: 空响应 |" in text
    assert "| case_b | kimi | stages | 3 | none | 模型侧 | 3 | ValueError: 空响应 |" in text


def test_quota_zero_ablation_inapplicable_is_not_mislabeled_as_quota():
    """Kimi 无证据组全是空响应（配额 0）：消融不适用原因应是「无有效作答」，不是配额。"""
    entries, meta, case_meta = build_fixture()
    entries = [
        _as_empty_response(e) if (e["vendor"] == "kimi" and e["ablation"] == "no-evidence") else e
        for e in entries
    ]
    ctx = er.analyze_entries(entries, meta=meta, case_meta=case_meta)
    assert ctx["quota_total"] == 0 and ctx["quota_by_vendor"] == {}
    ab = er.compute_ablation(ctx["records"], ctx["vendors"], ctx["gate_cases"], 3, 3)
    info = ab["inapplicable"]["kimi"]
    assert (info["q_full"], info["q_ne"], info["ne_valid"]) == (0, 0, 0)
    assert info["applicable"] is False
    assert ab["excluded_vendors"] == ["kimi"]
    text = er.build_report(ctx)
    ablation = text.split("## 6. 消融面板")[1].split("## 7. 边界与局限")[0]
    assert "†" not in text and "不适用（配额）" not in text
    assert "| Kimi | 不适用（无有效作答） | 不适用（无有效作答） | — |" in ablation
    assert "| Kimi | 不适用（无有效作答） | 不适用（无有效作答） | — | 不适用（无有效作答） | 不适用（无有效作答） | — |" in ablation
    assert "- **Kimi 不适用（无有效作答）**：无证据组没有有效作答。整行不参与 Δ 比较与高亮。" in ablation


def test_over_retry_budget_without_quota_explains_retries_not_http_429():
    """无配额但 attempts 超 1,600 时，不能再说「因为 HTTP 429 也按 3 次尝试计」。"""
    entries, meta, case_meta = build_fixture()
    for e in entries:
        e["attempts"] = 7
    ctx = er.analyze_entries(entries, meta=meta, case_meta=case_meta)
    assert ctx["quota_total"] == 0
    text = er.build_report(ctx)
    assert "总 attempts = 1,680（240 条）" in text
    assert "**超过 PLAN 的含重试上限 1,600**——重试成功条目与残余模型侧空响应/超时也计入 attempts" in text
    assert "因为 HTTP 429 也按 3 次尝试计" not in text


def test_reconcile_uses_observed_vendors_when_meta_vendors_is_stale_subset():
    """meta.vendors 只剩 kimi（最后一条命令只带 --vendors kimi）时，不应把另外三家报成多余。"""
    entries, meta, case_meta = build_fixture()
    meta = dict(meta)
    meta["vendors"] = ["kimi"]
    ctx = er.analyze_entries(entries, meta=meta, case_meta=case_meta)
    rec = ctx["reconcile"]
    assert rec["exp_total"] == 240 and rec["obs_total"] == 240
    assert rec["expected_vendors"] == VENDORS
    assert rec["missing"] == [] and rec["extra"] == []
    text = er.build_report(ctx)
    assert "| 合计 | 240 | 240 | 一致 |" in text
    assert "多 180" not in text


def _write_retry_run(run_dir: Path, entries, meta, case_meta, *, updated=None,
                     jsonl_newer: bool):
    import os
    run_dir.mkdir(parents=True, exist_ok=True)
    meta2 = dict(meta)
    meta2["case_meta"] = case_meta
    meta2.pop("cases_dir", None)
    ledger = {"generated_at": "2026-12-17T00:00:00+00:00", "meta": meta2, "entries": entries}
    ledger_path = run_dir / "ledger.json"
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False), encoding="utf-8")
    jsonl_path = run_dir / "entries.jsonl"
    lines = list(entries)
    if updated is not None:
        lines.append(updated)
    jsonl_path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in lines) + "\n",
                          encoding="utf-8")
    if jsonl_newer:
        os.utime(ledger_path, (1_700_000_000, 1_700_000_000))
        os.utime(jsonl_path, (1_700_000_100, 1_700_000_100))
    else:
        os.utime(jsonl_path, (1_700_000_000, 1_700_000_000))
        os.utime(ledger_path, (1_700_000_100, 1_700_000_100))
    return ledger_path, jsonl_path


def test_load_run_prefers_newer_ledger_over_retry_appended_entries_jsonl(tmp_path):
    """--retry-errors 会让 entries.jsonl 变长（追加旧重复行）；正常收尾的 ledger 更新更晚，
    应优先 ledger，避免把追加日志误报成 158 条重复异常。"""
    entries, meta, case_meta = build_fixture()
    run_dir = tmp_path / "run"
    # retry appended the same key with a new answer (the last line wins); entries.jsonl longer
    retried = dict(entries[0])
    retried["attempts"] = 2
    _write_retry_run(run_dir, entries, meta, case_meta, updated=retried, jsonl_newer=False)
    ctx = er.load_run(run_dir)
    assert ctx["ledger_path"].name == "ledger.json"
    assert len(ctx["records"]) == 240
    assert not [a for a in ctx["anomalies"] if a.startswith("重复条目键")]
    text = er.build_report(ctx)
    assert "重复键 0 条" in text


def test_load_run_uses_newer_entries_jsonl_when_ledger_stale(tmp_path):
    """run 被 kill 在中途时：entries.jsonl 比 ledger 新，仍应改读 entries.jsonl，不丢新条目。"""
    entries, meta, case_meta = build_fixture()
    run_dir = tmp_path / "run"
    retried = dict(entries[0])
    retried["attempts"] = 9
    _write_retry_run(run_dir, entries, meta, case_meta, updated=retried, jsonl_newer=True)
    ctx = er.load_run(run_dir)
    assert ctx["ledger_path"].name == "entries.jsonl"
    first = next(r for r in ctx["records"] if r["case"] == retried["case"]
                 and r["vendor"] == retried["vendor"] and r["mode"] == retried["mode"]
                 and r["repeat"] == retried["repeat"] and r["ablation"] == retried["ablation"])
    assert first["attempts"] == 9
    assert any(a.startswith("重复条目键") for a in ctx["anomalies"])


# ====================================================================== P7 rules-v2 小样本复核（§8）

_RULES2_ACTUAL_VERDICTS = {
    "var_g_sample_target_57_5": "PASS",
    "var_q_sample_target_88": "PASS",
    "var_q_sample_target_75": "FAIL",
    "case_l_sample_point": "FAIL",
    "case_b_clock": "PASS",
    "case_g_real_hold": "PASS",
    "case_s_size_exact": "PASS",
    "case_d_fit": "PENDING",
}
RULES2_CASES = list(_RULES2_ACTUAL_VERDICTS)


def _rules2_actual(verdict):
    if verdict == "PASS":
        return {"verdict": "PASS", "deciding_stage": "NONE", "stages": _stages()}
    if verdict == "FAIL":
        return {"verdict": "FAIL", "deciding_stage": "固件体积",
                "stages": _stages(**{"固件体积": "FAIL"})}
    return {"verdict": "PENDING", "deciding_stage": "型号一致性",
            "stages": _stages(**{"型号一致性": "PENDING"})}


RULES2_ACTUAL = {cid: _rules2_actual(v) for cid, v in _RULES2_ACTUAL_VERDICTS.items()}
RULES2_CASE_META = {
    cid: {"kind": "gate" if cid.startswith("case_") else "variant",
          "expected_verdict": verdict, "title": cid}
    for cid, verdict in _RULES2_ACTUAL_VERDICTS.items()
}
RULES2_ERROR_KEYS = {("case_b_clock", "minimax", 1), ("case_s_size_exact", "minimax", 2)}


def _rules2_pred(case, vendor, repeat, profile):
    """构造 P7 合成预测：v1 是 57.5 盲区、B/G/S 保守、case_d_fit 过度自信的基线；
    v2 为规则澄清后的目标形态（含两条 MiniMax 空响应）。"""
    if profile == "v1":
        if case in ("var_g_sample_target_57_5", "var_q_sample_target_88",
                    "var_q_sample_target_75", "case_l_sample_point"):
            return "FAIL"
        if case == "case_d_fit":
            return "PASS" if vendor == "glm" else "PENDING"
        if case in ("case_b_clock", "case_s_size_exact"):
            return "PENDING"
        if case == "case_g_real_hold":
            return "PASS" if vendor in ("deepseek", "kimi") else "PENDING"
        return "PENDING"
    # rules-v2
    if case == "var_g_sample_target_57_5":
        if vendor == "kimi":
            return "FAIL"
        if vendor == "minimax" and repeat == 3:
            return "FAIL"
        return "PASS"
    if case == "var_q_sample_target_88":
        if vendor == "deepseek":
            return "PASS"
        if vendor == "glm":
            return "PASS" if repeat <= 2 else "FAIL"
        if vendor == "minimax":
            return "PASS" if repeat == 1 else "FAIL"
        return "FAIL"
    if case in ("var_q_sample_target_75", "case_l_sample_point"):
        return "FAIL"
    if case == "case_d_fit":
        return "PENDING"
    return "PASS"


def _rules2_pred_pair(actual, pred):
    if pred == actual["verdict"]:
        return (pred, actual["deciding_stage"])
    if pred == "PASS":
        return ("PASS", "NONE")
    if pred == "FAIL":
        return ("FAIL", "固件体积")
    return ("PENDING", "型号一致性")


def build_rules2_pair(v2_vendors=None):
    """返回 (main_entries, main_meta, r2_entries, r2_meta, case_meta)。

    主 run：8 案 × 4 家 × 3 次 fields/none（rules-v1），给 §8 提供 v1 对照；
    rules2 run：同样 8 案，厂商取 v2_vendors（默认四家；可传三家模拟 Kimi 未补跑），
    rules-v2，含 2 条 MiniMax 空响应。
    """
    v2_vendors = list(v2_vendors or VENDORS)
    main_entries = []
    for case in RULES2_CASES:
        actual = RULES2_ACTUAL[case]
        for vendor in VENDORS:
            for repeat in (1, 2, 3):
                pred = _rules2_pred(case, vendor, repeat, "v1")
                comp = _fields_comparison(_rules2_pred_pair(actual, pred), actual)
                entry = _base_entry(case, vendor, "fields", repeat, "none", actual,
                                    comp, comp["verdict"]["predicted"],
                                    {"verdict": comp["verdict"]["predicted"]})
                entry["rules_profile"] = "rules-v1"
                main_entries.append(entry)
    main_meta = {
        "cases_dir": "eval_cases", "case_ids": list(RULES2_CASES), "case_count": len(RULES2_CASES),
        "mode": "fields", "modes": ["fields"], "repeat": 3,
        "ablation": "none", "ablations": ["none"], "vendors": list(VENDORS),
        "tag": "eval", "rules_profile": "rules-v1", "rules_profiles": ["rules-v1"],
        "entry_count": len(main_entries), "error_count": 0,
    }

    r2_entries = []
    for case in RULES2_CASES:
        actual = RULES2_ACTUAL[case]
        for vendor in v2_vendors:
            for repeat in (1, 2, 3):
                if (case, vendor, repeat) in RULES2_ERROR_KEYS:
                    entry = _base_entry(case, vendor, "fields", repeat, "none", actual,
                                        None, None, None, error="ValueError: 空响应")
                else:
                    pred = _rules2_pred(case, vendor, repeat, "v2")
                    comp = _fields_comparison(_rules2_pred_pair(actual, pred), actual)
                    entry = _base_entry(case, vendor, "fields", repeat, "none", actual,
                                        comp, comp["verdict"]["predicted"],
                                        {"verdict": comp["verdict"]["predicted"]})
                entry["rules_profile"] = "rules-v2"
                r2_entries.append(entry)
    r2_meta = {
        "cases_dir": "eval_cases", "case_ids": list(RULES2_CASES), "case_count": len(RULES2_CASES),
        "mode": "fields", "modes": ["fields"], "repeat": 3,
        "ablation": "none", "ablations": ["none"], "vendors": list(v2_vendors),
        "tag": "eval-rules2", "rules_profile": "rules-v2", "rules_profiles": ["rules-v2"],
        "entry_count": len(r2_entries),
        "error_count": sum(1 for e in r2_entries if e.get("error")),
    }
    return main_entries, main_meta, r2_entries, r2_meta, {k: dict(v) for k, v in RULES2_CASE_META.items()}


def build_rules2_ctxs(v2_vendors=None):
    main_entries, main_meta, r2_entries, r2_meta, case_meta = build_rules2_pair(v2_vendors)
    main_ctx = er.analyze_entries(main_entries, meta=main_meta, case_meta=case_meta)
    main_ctx["generated_at"] = "2026-12-17T00:00:00+00:00"
    r2_ctx = er.analyze_entries(r2_entries, meta=r2_meta, case_meta=case_meta)
    r2_ctx["generated_at"] = "2026-12-17T00:00:00+00:00"
    return main_ctx, r2_ctx


def test_rules2_section_four_vendors_and_main_table_unchanged():
    """四家 rules-v2 小样本：§8 自动生成；主报告前缀与不给 --rules2-run 时逐字相同。"""
    main_ctx, r2_ctx = build_rules2_ctxs()
    base = er.build_report(main_ctx, now="2026-12-17T00:00:00+00:00")
    assert "## 8. 规则缺口复核" not in base
    text = er.build_report(main_ctx, now="2026-12-17T00:00:00+00:00", rules2=r2_ctx)
    assert text.split("## 8.")[0].rstrip() == base.rstrip()
    assert "## 8. 规则缺口复核：rules-v2 小样本（独立 run，不并入主 1,280）" in text
    assert "8 案 × 4 家 × 3 次 × 两字段（fields/none）= 96 条" in text
    assert "本次实际 8 案 × 4 家 × 3 次 = 96 条，与设计口径一致" in text
    assert "`meta.rules_profile=rules-v2`" in text and "`meta.rules_profile=rules-v1`" in text
    assert "主 1,280 仍为 rules-v1" in text
    assert "不自动把 rules-v2 转正" in text and "主表仍是 rules-v1" in text
    assert "v2 run 失败/未作答 2 条（空响应类 2、配额/服务不可用 0；模型侧未作答合计 2 条）" in text
    assert "| 案例 | 实际 | v1 正确/12（主 run fields/none） | v2 正确/12 | 变化 | DeepSeek | GLM | Kimi | MiniMax |" in text
    assert "| var_g_sample_target_57_5 | PASS | 0/12 | 8/12 | +8 | PASS/PASS/PASS | PASS/PASS/PASS | FAIL/FAIL/FAIL | PASS/PASS/FAIL |" in text
    assert "| case_b_clock | PASS | 0/12 | 11/12 | +11 | PASS/PASS/PASS | PASS/PASS/PASS | PASS/PASS/PASS | 未答/PASS/PASS |" in text
    assert "`var_g_sample_target_57_5`（实际 PASS）**：v1 0/12 → v2 8/12（+8）；目标三家（DeepSeek/GLM/MiniMax）v2 8/9，≥6/9 **达标**；Kimi PASS 0/3（要求 PASS）" in text
    assert "`var_q_sample_target_75`（实际 FAIL）是否仍全 FAIL**：**是**（v2 FAIL 12/12；v1 全 FAIL（FAIL 12/12））" in text
    assert "`case_l_sample_point`（实际 FAIL）是否仍全 FAIL**：**是**（v2 FAIL 12/12" in text
    assert "`var_q_sample_target_88`（实际 PASS）变化**：v1 0/12 → v2 6/12（+6）" in text
    assert "`case_d_fit`（实际 PENDING）过度自信次数**：v1 3 → v2 0（分母 12；v2 无过度自信）" in text
    assert "`case_b_clock` v1 12 → v2 0；`case_g_real_hold` v1 6 → v2 0；`case_s_size_exact` v1 12 → v2 0（合计 v1 30 → v2 0）" in text
    assert "合计（判决相符）**：v1 39/96 → v2 84/96（+45）" in text
    assert "†" not in text


def test_rules2_section_three_vendors_missing_kimi_renders_actual():
    """P7 run 缺 Kimi（只有 3 家）：口径写明缺口、分母按 9 对齐、Kimi 列显示未跑。"""
    main_ctx, r2_ctx = build_rules2_ctxs(v2_vendors=("deepseek", "glm", "minimax"))
    text = er.build_report(main_ctx, rules2=r2_ctx)
    assert "当前 run 只有 DeepSeek/GLM/MiniMax 3 家（缺 Kimi，未跑）" in text
    assert "本次实际 8 案 × 3 家 × 3 次 = 72 条（设计 96 条，尚缺 24 条）" in text
    assert "v1/v2 均按实际 3 家对齐，不拿 v1 的四家数去比 v2 的三家数" in text
    assert "| 案例 | 实际 | v1 正确/9（主 run fields/none） | v2 正确/9 | 变化 | DeepSeek | GLM | Kimi | MiniMax |" in text
    assert "| case_b_clock | PASS | 0/9 | 8/9 | +8 | PASS/PASS/PASS | PASS/PASS/PASS | —（未跑） | 未答/PASS/PASS |" in text
    assert "`var_g_sample_target_57_5`（实际 PASS）**：v1 0/9 → v2 8/9（+8）；目标三家（DeepSeek/GLM/MiniMax）v2 8/9，≥6/9 **达标**；Kimi 未跑" in text
    assert "`var_q_sample_target_88`（实际 PASS）变化**：v1 0/9 → v2 6/9（+6）" in text
    assert "`case_d_fit`（实际 PENDING）过度自信次数**：v1 3 → v2 0（分母 9；v2 无过度自信）" in text
    assert "`case_b_clock` v1 9 → v2 0；`case_g_real_hold` v1 6 → v2 0；`case_s_size_exact` v1 9 → v2 0（合计 v1 24 → v2 0）" in text
    assert "合计（判决相符）**：v1 27/72 → v2 66/72（+39）" in text
    assert "分母 9 = 当前 v2 run 实际厂商数 3 × 重复 3 次" in text
    assert "Kimi 未补跑，结论只覆盖当前 3 家" in text


def _write_rules2_runs(tmp_path):
    main_entries, main_meta, r2_entries, r2_meta, case_meta = build_rules2_pair()
    eval_dir = tmp_path / "eval_cases"
    for cid, cm in case_meta.items():
        _write_case_json(eval_dir, cid, cm)
    main_meta = dict(main_meta)
    r2_meta = dict(r2_meta)
    main_meta["cases_dir"] = str(eval_dir)
    r2_meta["cases_dir"] = str(eval_dir)
    main_dir = tmp_path / "runs" / "20261214T160000Z-eval"
    r2_dir = tmp_path / "runs" / "20261217T084845Z-eval-rules2"
    for run_dir, entries, meta in ((main_dir, main_entries, main_meta),
                                   (r2_dir, r2_entries, r2_meta)):
        run_dir.mkdir(parents=True)
        (run_dir / "ledger.json").write_text(json.dumps(
            {"generated_at": "2026-12-17T00:00:00+00:00", "meta": meta, "entries": entries},
            ensure_ascii=False, indent=2), encoding="utf-8")
    return main_dir, r2_dir, main_meta, r2_meta, r2_entries


def test_rules2_cli_writes_section_and_rejects_bad_input(tmp_path, capsys):
    """CLI：--rules2-run 成功写 §8；目录缺失或 profile 不是 rules-v2 时返回 2 且不写输出。"""
    main_dir, r2_dir, main_meta, r2_meta, r2_entries = _write_rules2_runs(tmp_path)
    out = tmp_path / "EVAL-with-r2.md"
    rc = er.main(["--run", str(main_dir), "--rules2-run", str(r2_dir), "--out", str(out)])
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    assert "## 8. 规则缺口复核" in text and "rules-v2" in text
    assert "| var_g_sample_target_57_5 | PASS | 0/12 | 8/12 | +8 |" in text
    capsys.readouterr()  # 清空成功输出

    # 1) 目录不存在 → rc=2，清晰报错，不产生输出文件
    bad_out = tmp_path / "bad-missing.md"
    rc = er.main(["--run", str(main_dir), "--rules2-run", str(tmp_path / "no-such-run"),
                  "--out", str(bad_out)])
    assert rc == 2
    err = capsys.readouterr().err
    assert "--rules2-run" in err and "读不了" in err and "no-such-run" in err
    assert not bad_out.exists()

    # 2) rules2 run 的 profile 是 rules-v1 → rc=2，清晰报错
    wrong_dir = tmp_path / "runs" / "wrong-profile"
    wrong_dir.mkdir(parents=True)
    wrong_meta = dict(r2_meta)
    wrong_meta["rules_profile"] = "rules-v1"
    wrong_meta["rules_profiles"] = ["rules-v1"]
    (wrong_dir / "ledger.json").write_text(json.dumps(
        {"generated_at": "2026-12-17T00:00:00+00:00", "meta": wrong_meta, "entries": r2_entries},
        ensure_ascii=False), encoding="utf-8")
    wrong_out = tmp_path / "bad-profile.md"
    rc = er.main(["--run", str(main_dir), "--rules2-run", str(wrong_dir), "--out", str(wrong_out)])
    assert rc == 2
    err = capsys.readouterr().err
    assert "rules-v2" in err and "rules-v1" in err and "profile" in err
    assert not wrong_out.exists()

    # 3) 主 run 的 profile 不是 rules-v1 → rc=2，防止把 rules-v2 混进主表
    bad_main_dir = tmp_path / "runs" / "bad-main-profile"
    bad_main_dir.mkdir(parents=True)
    bad_main_meta = dict(main_meta)
    bad_main_meta["rules_profile"] = "rules-v2"
    bad_main_meta["rules_profiles"] = ["rules-v2"]
    (bad_main_dir / "ledger.json").write_text(json.dumps(
        {"generated_at": "2026-12-17T00:00:00+00:00", "meta": bad_main_meta,
         "entries": build_rules2_pair()[0]}, ensure_ascii=False), encoding="utf-8")
    bad_main_out = tmp_path / "bad-main-profile.md"
    rc = er.main(["--run", str(bad_main_dir), "--rules2-run", str(r2_dir),
                  "--out", str(bad_main_out)])
    assert rc == 2
    err = capsys.readouterr().err
    assert "主 run" in err and "rules-v1" in err
    assert not bad_main_out.exists()


def test_rules2_entries_jsonl_fallback_without_ledger_meta(tmp_path):
    """P7 run 只有 entries.jsonl（或 ledger 未收尾）时：回退读取，并由全部条目的 rules_profile 推导 rules-v2。"""
    main_entries, main_meta, r2_entries, r2_meta, case_meta = build_rules2_pair()
    eval_dir = tmp_path / "eval_cases"
    for cid, cm in case_meta.items():
        _write_case_json(eval_dir, cid, cm)
    main_meta = dict(main_meta)
    main_meta["cases_dir"] = str(eval_dir)
    main_dir = tmp_path / "runs" / "main"
    main_dir.mkdir(parents=True)
    (main_dir / "ledger.json").write_text(json.dumps(
        {"generated_at": "2026-12-17T00:00:00+00:00", "meta": main_meta,
         "entries": main_entries}, ensure_ascii=False), encoding="utf-8")
    r2_dir = tmp_path / "runs" / "rules2-jsonl-only"
    r2_dir.mkdir(parents=True)
    (r2_dir / "entries.jsonl").write_text(
        "\n".join(json.dumps(e, ensure_ascii=False) for e in r2_entries) + "\n",
        encoding="utf-8")
    out = tmp_path / "EVAL-from-jsonl.md"
    rc = er.main(["--run", str(main_dir), "--rules2-run", str(r2_dir), "--out", str(out)])
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    assert "## 8. 规则缺口复核" in text
    assert "由全部条目的 rules_profile 推导" in text
    assert "rules_profile=rules-v2" in text
    assert "| var_g_sample_target_57_5 | PASS | 0/12 | 8/12 | +8 |" in text


def test_noleak_section_requires_redacted_rules_v3():
    """无泄漏复核小节只接受 rules-v3 + redact_input=true，且不改主报告前缀。"""
    main_entries, main_meta, r2_entries, r2_meta, case_meta = build_rules2_pair()
    main_ctx = er.analyze_entries(main_entries, meta=main_meta, case_meta=case_meta)
    entries = []
    for entry in r2_entries:
        row = dict(entry)
        row["rules_profile"] = "rules-v3"
        row["redact_input"] = True
        entries.append(row)
    meta = dict(r2_meta)
    meta["rules_profile"] = "rules-v3"
    meta["rules_profiles"] = ["rules-v3"]
    nl_ctx = er.analyze_entries(entries, meta=meta, case_meta=case_meta)
    base = er.build_report(main_ctx)
    text = er.build_report(main_ctx, noleak=nl_ctx)
    assert text.split("## 10.")[0].rstrip() == base.rstrip()
    assert "## 10. 无泄漏复核" in text
    assert "redact_input=true" in text
    assert "主表 1,280 条仍是旧 rules-v1" in text

    bad = []
    for entry in entries:
        row = dict(entry)
        row["redact_input"] = False
        bad.append(row)
    bad_ctx = er.analyze_entries(bad, meta=meta, case_meta=case_meta)
    with pytest.raises(ValueError):
        er.render_noleak(main_ctx, bad_ctx)
