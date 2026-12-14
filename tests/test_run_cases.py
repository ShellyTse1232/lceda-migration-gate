"""run_cases.py：板级事实来源从 _provenance 自动判定，不手写。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import run_cases as rc  # noqa: E402


def spec(name: str) -> dict:
    return json.loads((REPO / "cases" / name / "case.json").read_text(encoding="utf-8"))


def source(name: str) -> str:
    return rc.case_source(REPO / "cases" / name, spec(name))


def test_source_labels_follow_provenance():
    assert source("case_g_real_hold") == "立创EDA导出"
    assert source("case_j_real_rev2") == "立创EDA导出 + rev2 实导"
    assert source("case_k_real_rev2_declared") == "立创EDA导出 + rev2 实导"  # K 引用 J 的 old/new
    assert source("case_i_board_change") == "立创EDA导出 + 派生新板"
    assert source("case_n_crystal_two") == "立创EDA导出（含合成改动）"
    assert source("case_o_no_old_board") == "无旧板"
    assert source("case_a") == "立创EDA导出"          # 2026-12-14 改挂真实板子 + 错订货码
    assert source("case_b_clock") == "合成夹具"


def test_acceptance_table_has_source_column_and_summary():
    r = rc.run_one(REPO / "cases" / "case_g_real_hold")
    text = rc.render_table([r])
    assert "板级事实来源" in text.splitlines()[0]
    assert "立创EDA导出" in text
    assert rc.source_summary([r]) == "立创EDA导出 1"
