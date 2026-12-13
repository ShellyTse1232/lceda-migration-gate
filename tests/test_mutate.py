"""mutate.py 的变异框架测试。

不跑全目录（那是 `python tools/mutate.py` 的事），只保证：
  1. 目录本身自洽（id 唯一、每条都有「为什么这是缺陷」）；
  2. 一条已知会击杀的变异确实被抓住；
  3. 击杀率的算术没有把「语义偏差」算成击杀或漏判。
"""

import json
from pathlib import Path

import mutate

REPO = Path(__file__).resolve().parent.parent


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
