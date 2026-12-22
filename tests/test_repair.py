"""repair.py 的测试：修复计划在副本上跑通，且只改该改的输入。"""

import json
from pathlib import Path

import pytest

import repair

REPO = Path(__file__).resolve().parent.parent


def plan(pid):
    return next(p for p in repair.PLANS if p.id == pid)


def test_sample_point_repair_reaches_pass(tmp_path):
    row = repair.run_plan(plan("fw-can-sample"), tmp_path)
    assert row["error"] is None, row
    assert row["before"] == "FAIL" and row["after"] == "PASS"
    assert set(row["touched"]) == {"constraints.json", "fw.ioc", "elf"}
    assert row["elf_after"].endswith("case_q_sample_point_ok\\fw.elf") or \
        row["elf_after"].endswith("case_q_sample_point_ok/fw.elf")
    diff = "\n".join(row["firmware_diff"])
    assert "CAN_BS1_5TQ" in diff and "CAN_BS2_1TQ" in diff
    assert any(s["stage"] == "固件适配性" and s["after"] == "PASS" for s in row["stages"])


def test_can_baud_repair_reaches_pass(tmp_path):
    row = repair.run_plan(plan("fw-can-baud"), tmp_path)
    assert row["after"] == "PASS", row
    assert set(row["touched"]) == {"constraints.json", "fw.ioc", "elf"}
    diff = "\n".join(row["firmware_diff"])
    assert "CAN1.Prescaler=\\ 12" in diff
    assert "CAN1.CalculateBaudRate=500000" in diff


def test_crystal_repair_changes_both_inputs(tmp_path):
    row = repair.run_plan(plan("fw-hse-25m"), tmp_path)
    assert row["after"] == "PASS", row
    assert set(row["touched"]) == {"constraints.json", "fw.ioc", "elf"}
    assert any("hse_hz" in x for x in row["constraints_changes"])


def test_declare_rev2_changes_only_constraints(tmp_path):
    row = repair.run_plan(plan("declare-rev2"), tmp_path)
    assert row["after"] == "PASS", row
    assert row["touched"] == ["constraints.json"]
    assert any("board_net" in x for x in row["constraints_changes"])


def test_human_eco_keeps_the_unfixable():
    cases = {item["case"] for item in repair.HUMAN_ECO}
    assert "case_c_size" in cases
    assert "case_f_pin_conflict" in cases
    assert "case_af_real_second_board" in cases


def test_unknown_find_is_an_error(tmp_path):
    bad = repair.Plan("bad", "case_l_sample_point", "找不到的替换",
                      lambda ctx: repair.unknown_find(ctx, "CAN1.NOT_THERE=1", "x"))
    row = repair.run_plan(bad, tmp_path)
    assert row["error"] and "出现 0 次" in row["error"]
    assert row["after"] is None


def test_render_lists_repairs_and_human_eco(tmp_path):
    rows = [repair.run_plan(p, tmp_path) for p in repair.PLANS]
    text = repair.render(rows)
    assert "修复复验表" in text
    assert "自动修复 13/13" in text
    assert "FAIL 案例覆盖 21/21" in text
    assert "human_eco" in text and "case_c_size" in text
    assert "不是把门禁调松" in text
    assert "改哪边" in text and "为什么不是调松" in text


def test_repair_never_writes_the_repo_cases(tmp_path):
    """计划必须只碰临时副本：跑完之后案例目录的清单与内容都不变。"""
    case_dir = REPO / "cases" / "case_l_sample_point"
    before = {p.name: p.read_bytes() for p in case_dir.iterdir() if p.is_file()}
    repair.run_plan(plan("fw-can-sample"), tmp_path)
    after = {p.name: p.read_bytes() for p in case_dir.iterdir() if p.is_file()}
    assert before == after


def test_new_repairs_reach_pass_with_field_diffs(tmp_path):
    """P2 新增两份：sample-target（Y 改回采样点目标）、board-net（U 改正声明里的网络名）。"""
    ids = {p.id for p in repair.PLANS}
    assert len(repair.PLANS) == 13
    assert {"sample-target", "board-net"} <= ids
    assert {"fw-can-sample", "fw-can-baud", "fw-hse-25m", "declare-rev2"} <= ids

    sample = repair.run_plan(plan("sample-target"), tmp_path)
    assert sample["error"] is None, sample
    assert (sample["before"], sample["after"]) == ("FAIL", "PASS")
    assert sample["touched"] == ["constraints.json"]
    assert any("sample_point_pct" in x and "87.5" in x
               for x in sample["constraints_changes"])
    assert any(s["stage"] == "固件适配性" and (s["before"], s["after"]) == ("FAIL", "PASS")
               for s in sample["stages"])

    board = repair.run_plan(plan("board-net"), tmp_path)
    assert board["error"] is None, board
    assert (board["before"], board["after"]) == ("FAIL", "PASS")
    assert board["touched"] == ["constraints.json"]
    assert any("board_net" in x and "CAN_2_TX" in x
               for x in board["constraints_changes"])
    stages = {s["stage"]: (s["before"], s["after"]) for s in board["stages"]}
    assert stages["旧板→新板变化"] == ("FAIL", "PASS")
    assert stages["引脚占用与复用"] == ("FAIL", "PASS")


def test_all_fail_cases_are_covered_by_plan_or_human_eco():
    fail_cases = []
    for case_json in sorted((REPO / "cases").glob("*/case.json")):
        spec = json.loads(case_json.read_text(encoding="utf-8"))
        if (spec.get("expect") or {}).get("verdict") == "FAIL":
            fail_cases.append(case_json.parent.name)
    covered = {p.case for p in repair.PLANS} | {x["case"] for x in repair.HUMAN_ECO}
    assert set(fail_cases) <= covered, sorted(set(fail_cases) - covered)
    assert len(fail_cases) == 21


def test_every_plan_declares_which_side_and_why_not_loosened():
    for p in repair.PLANS:
        assert p.side, p.id
        assert p.why_not_loosen, p.id


def test_new_repair_plans_reach_pass(tmp_path):
    for pid in ("old-source-kind", "old-source-sha", "new-source-sha",
                "declare-i-rev2", "add-missing-declarations",
                "revert-clock-n", "drop-unsupported-pin"):
        row = repair.run_plan(plan(pid), tmp_path)
        assert row["error"] is None, row
        assert (row["before"], row["after"]) == ("FAIL", "PASS"), (pid, row)
