"""mutate.py 的变异框架测试。

不跑全目录（那是 `python tools/mutate.py` 的事），只保证：
  1. 目录本身自洽（id 唯一、每条都有「为什么这是缺陷」）；
  2. 一条已知会击杀的变异确实被抓住；
  3. 击杀率的算术没有把「语义偏差」算成击杀或漏判。
  4. 八道判据每条都有变异覆盖；新增的五条各自只打中目标环节。
"""

import json
from pathlib import Path

import mutate

REPO = Path(__file__).resolve().parent.parent

#: gate.py 的八道判据（环节名）。每一条都至少要有 1 个变异瞄准。
CRITERIA = [
    "型号一致性",
    "旧板事实来源",
    "板载晶振",
    "旧板→新板变化",
    "引脚占用与复用",
    "固件适配性",
    "时钟与 CAN 位时序",
    "固件体积",
]

#: P2 新增五条（§20.4）：id → (案例, 目标环节, 预期判决)。
NEW_MUTATIONS = {
    "new-source-sha": ("case_k_real_rev2_declared", "旧板→新板变化", ("FAIL",)),
    "crystal-two": ("case_g_real_hold", "板载晶振", ("PENDING",)),
    "ram-over": ("case_b_clock", "固件体积", ("FAIL",)),
    "old-kind": ("case_g_real_hold", "旧板事实来源", ("FAIL",)),
    "sample-edge": ("case_q_sample_point_ok", "固件适配性", ("FAIL",)),
}


def test_catalog_is_self_consistent():
    ids = [m.id for m in mutate.MUTATIONS]
    assert len(ids) == len(set(ids)), "变异 id 重复"
    for m in mutate.MUTATIONS:
        assert m.expect, f"{m.id} 没有预期判决"
        assert m.why.strip(), f"{m.id} 没写清为什么这是缺陷"
        assert (REPO / "cases" / m.case / "case.json").is_file(), f"{m.id} 的案例不存在"


def test_fw_pin_mutation_is_killed(tmp_path):
    mut = next(m for m in mutate.MUTATIONS if m.id == "fw-pin-move")
    row = mutate.run_one(mut, tmp_path)
    assert row["result"] == "击杀", row
    assert row["actual"] == "FAIL"
    assert row["overall"] == "FAIL"
    assert any("PB8" in r for r in row["reasons"]), row


def test_model_mutation_is_killed(tmp_path):
    mut = next(m for m in mutate.MUTATIONS if m.id == "model-other")
    row = mutate.run_one(mut, tmp_path)
    assert row["result"] == "击杀", row
    assert row["actual"] == "FAIL"
    assert row["verdicts"]["固件适配性"] == "跳过"


def test_summary_separates_semantic_from_survival():
    rows = [
        {"result": "击杀"}, {"result": "击杀"}, {"result": "漏判"},
        {"result": "语义偏差"}, {"result": "变异失败"},
    ]
    s = mutate.summarize(rows)
    assert s["total"] == 4          # 变异失败不计入分母
    assert s["killed"] == 2
    assert s["survived"] == 1
    assert s["semantic"] == 1
    assert s["broken"] == 1
    assert s["kill_rate"] == 0.5


def test_render_mentions_known_holes():
    rows = [{"id": "x", "case": "c", "stage": "s", "expect": ["FAIL"], "why": "w",
             "actual": "PASS", "overall": "PASS", "verdicts": {}, "reasons": [],
             "result": "漏判", "error": None}]
    text = mutate.render(rows)
    assert "已知漏判" in text
    assert "x" in text


def test_every_criterion_has_a_mutation():
    """八道判据一条都不能空着；变异也不许瞄到不存在的环节。"""
    assert len(mutate.MUTATIONS) == 30
    staged = {m.stage for m in mutate.MUTATIONS}
    missing = set(CRITERIA) - staged
    unknown = staged - set(CRITERIA)
    assert not missing, f"这些判据没有变异覆盖：{sorted(missing)}"
    assert not unknown, f"变异瞄到了不存在的环节：{sorted(unknown)}"


def test_new_mutations_target_the_intended_stages():
    by_id = {m.id: m for m in mutate.MUTATIONS}
    for mid, (case, stage, expect) in NEW_MUTATIONS.items():
        assert mid in by_id, f"缺少新变异 {mid}"
        m = by_id[mid]
        assert m.case == case, mid
        assert m.stage == stage, mid
        assert m.expect == expect, mid
        assert m.why.strip(), f"{mid} 没写清为什么这是缺陷"


def test_new_mutations_only_hit_their_target_stage(tmp_path):
    """五条新变异都必须击杀，且只打中目标环节——其余环节仍 PASS。"""
    reasons = {
        "new-source-sha": "sha256",
        "crystal-two": "MHz 级晶振",
        "ram-over": "RAM 超限",
        "old-kind": "synthetic",
        "sample-edge": "采样点",
    }
    for mid, (case, stage, expect) in NEW_MUTATIONS.items():
        mut = next(m for m in mutate.MUTATIONS if m.id == mid)
        row = mutate.run_one(mut, tmp_path)
        assert row["result"] == "击杀", (mid, row)
        assert row["actual"] == expect[0], (mid, row)
        assert row["overall"] == expect[0], (mid, row)
        assert any(reasons[mid] in r for r in row["reasons"]), (mid, row["reasons"])
        for name, verdict in row["verdicts"].items():
            if name == stage:
                continue
            assert verdict == "PASS", (mid, name, verdict)


def test_mutations_are_isolated_against_baseline(tmp_path):
    """目标环节的基线必须是 PASS；变异后判决变化才算击杀。"""
    for mid in ("new-source-sha", "new-source-missing", "new-unreadable",
                "new-board-crystal-8m", "new-board-mcu-wrong",
                "build-manifest-elf", "kicad-source-sha"):
        mut = next(m for m in mutate.MUTATIONS if m.id == mid)
        row = mutate.run_one(mut, tmp_path)
        assert row["result"] == "击杀", (mid, row)
        assert row["baseline_stage"] == "PASS", (mid, row["baseline_stage"])
        assert row["actual"] != row["baseline_stage"], (mid, row)
