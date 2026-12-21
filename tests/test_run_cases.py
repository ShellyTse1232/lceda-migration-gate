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


def test_source_summary_follows_source_order_and_keeps_unknown():
    results = [
        {"source": "合成夹具"},
        {"source": "其他（custom）"},
        {"source": "立创EDA导出"},
        {"source": "无旧板"},
        {"source": "合成夹具"},
        {"source": "立创EDA导出 + rev2 实导"},
        {},                                  # 没写 source → 未知，不能被丢掉
    ]
    assert rc.source_summary(results) == (
        "立创EDA导出 1；立创EDA导出 + rev2 实导 1；无旧板 1；合成夹具 2；"
        "其他（custom） 1；未知 1"
    )
    assert rc.source_summary([]) == ""


def test_render_table_error_row_keeps_source_column():
    broken = {
        "id": "case_broken", "title": "坏案例", "source": "合成夹具",
        "error": "约束文件不存在：missing.json",
        "expect": {"verdict": "FAIL"}, "actual": None, "stages": {}, "match": False,
    }
    no_source = {
        "id": "case_broken2", "title": "坏案例 2",
        "error": "约束文件不存在：missing.json",
        "expect": {}, "actual": None, "stages": {}, "match": False,
    }
    lines = rc.render_table([broken, no_source]).splitlines()
    header = [c.strip() for c in lines[0].strip("|").split("|")]
    assert header == ["案例", "板级事实来源", "预期", "实际", "逐环节", "结论"]

    row = [c.strip() for c in lines[2].strip("|").split("|")]
    assert len(row) == len(header)               # error 行仍是完整 6 列，不塌列
    assert row[0] == "坏案例" and row[1] == "合成夹具"
    assert row[2] == row[3] == row[4] == "-"
    assert "无法运行" in row[5] and "约束文件不存在" in row[5]

    row2 = [c.strip() for c in lines[3].strip("|").split("|")]
    assert len(row2) == len(header)
    assert row2[1] == "-"                        # 缺 source 时也要占位，不能少一列


def test_run_one_missing_constraints_reports_error_with_source(tmp_path):
    case_dir = tmp_path / "case_broken"
    case_dir.mkdir()
    (case_dir / "case.json").write_text(json.dumps({
        "title": "缺约束的案例",
        "description": "只验证 run_one 的错误分支",
        "constraints": "missing.json",
        "source_note": "合成夹具",
        "expect": {"verdict": "FAIL"},
    }, ensure_ascii=False), encoding="utf-8")

    r = rc.run_one(case_dir)
    assert r["error"] and "约束文件不存在" in r["error"]
    assert r["source"] == "合成夹具"
    assert r["actual"] is None and r["match"] is False
    text = rc.render_table([r])
    assert "合成夹具" in text and "无法运行" in text


# A–T（20 个）+ U–AD（10 个）：案例 id 与 PLAN §20.2 固定，改一个就要同步验收表。
EXPECTED_CASE_IDS = {
    "case_a", "case_b_clock", "case_c_size", "case_d_fit", "case_e_real_project",
    "case_f_pin_conflict", "case_g_real_hold", "case_h_fw_can_mismatch",
    "case_i_board_change", "case_j_real_rev2", "case_k_real_rev2_declared",
    "case_l_sample_point", "case_m_crystal_mismatch", "case_n_crystal_two",
    "case_o_no_old_board", "case_p_clock_overclock", "case_q_sample_point_ok",
    "case_r_pin_capability", "case_s_size_exact", "case_t_stale_source",
    "case_u_declared_net_wrong", "case_v_old_source_kind", "case_w_new_snapshot_stale",
    "case_x_ram_over", "case_y_sample_edge", "case_z_rtc_only",
    "case_aa_new_source_kind", "case_ab_flash_over_by_one",
    "case_ac_partial_declare", "case_ad_hse_fallback",
    "case_ae_irq_dma", "case_af_real_second_board",
}


def test_cases_directory_has_thirty_two_cases_with_full_ids_and_sources():
    dirs = sorted(p for p in (REPO / "cases").iterdir() if (p / "case.json").is_file())
    assert len(dirs) == 32
    assert {p.name for p in dirs} == EXPECTED_CASE_IDS

    for p in dirs:
        s = spec(p.name)
        assert (s.get("expect") or {}).get("verdict") in {"PASS", "FAIL", "PENDING"}, p.name

    # 来源统计与 PLAN §20.2 固定分布一致；顺序由 SOURCE_ORDER 决定。
    sources = [rc.case_source(p, spec(p.name)) for p in dirs]
    assert all(s in rc.SOURCE_ORDER for s in sources), sorted(set(sources) - set(rc.SOURCE_ORDER))
    assert rc.source_summary([{"source": s} for s in sources]) == (
        "立创EDA导出 10；立创EDA导出 + rev2 实导 2；立创EDA导出 + 派生新板 2；"
        "立创EDA导出（含合成改动） 9；KiCad 导入真实板 2；无旧板 1；合成夹具 6"
    )
