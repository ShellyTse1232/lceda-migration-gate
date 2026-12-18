"""recheck.py 的测试：只改一份输入的对账与实际判决变化。"""

import pytest

import recheck


def test_h_to_g_changes_only_constraints():
    before = recheck.load_case("case_h_fw_can_mismatch")
    after = recheck.load_case("case_g_real_hold")
    rows = recheck.diff_fingerprints(recheck.fingerprint(before), recheck.fingerprint(after))
    assert [r["role"] for r in rows if r["changed"]] == ["constraints"]


def test_j_to_k_changes_only_constraints():
    """J 与 K 的旧板 / 新板文件路径不同，内容必须相同——否则不是「只改了一份输入」。"""
    before = recheck.load_case("case_j_real_rev2")
    after = recheck.load_case("case_k_real_rev2_declared")
    rows = recheck.diff_fingerprints(recheck.fingerprint(before), recheck.fingerprint(after))
    assert [r["role"] for r in rows if r["changed"]] == ["constraints"]


def test_render_pair_reports_verdict_change():
    text = recheck.render_pair(recheck.load_case("case_h_fw_can_mismatch"),
                               recheck.load_case("case_g_real_hold"), "CAN 500k→1M")
    assert "`FAIL` → `PASS`" in text
    assert "只改了这一份输入" in text
    assert "固件适配性" in text
    assert "FAIL | PASS" in text


def test_render_pair_reports_constraint_field_diff():
    before = recheck.load_case("case_h_fw_can_mismatch")
    after = recheck.load_case("case_g_real_hold")
    rows = recheck.constraints_diff(before, after)
    fields = {r["field"] for r in rows}
    assert "clock_requirements.can_bit_timing.baudrate_bps" in fields
    text = recheck.render_pair(before, after, "CAN 500k→1M")
    assert "约束字段级差异" in text
    assert "clock_requirements.can_bit_timing.baudrate_bps" in text
    assert "人工写" in text


def test_all_pairs_are_single_variable():
    for before_id, after_id, _ in recheck.PAIRS:
        before = recheck.load_case(before_id)
        after = recheck.load_case(after_id)
        rows = recheck.diff_fingerprints(recheck.fingerprint(before), recheck.fingerprint(after))
        assert [r["role"] for r in rows if r["changed"]] == ["constraints"], (before_id, after_id)


def test_render_all_has_every_pair():
    text = recheck.render_all(recheck.PAIRS)
    for before_id, after_id, _ in recheck.PAIRS:
        assert f"{before_id} → {after_id}" in text
    assert text.count("只改了这一份输入") == len(recheck.PAIRS)


def test_missing_case_raises():
    with pytest.raises(FileNotFoundError):
        recheck.load_case("case_not_here")


def test_new_pairs_are_declared_and_flip_fail_to_pass():
    """P2 新增两对：Y→Q（采样点目标）、AC→K（补齐声明），只改 constraints 且 FAIL→PASS。"""
    pairs = [(b, a) for b, a, _ in recheck.PAIRS]
    assert len(recheck.PAIRS) == 5
    expected = {
        ("case_y_sample_edge", "case_q_sample_point_ok"): ["固件适配性"],
        ("case_ac_partial_declare", "case_k_real_rev2_declared"): ["旧板→新板变化"],
    }
    for (before_id, after_id), flipped in expected.items():
        assert (before_id, after_id) in pairs
        before, after = recheck.load_case(before_id), recheck.load_case(after_id)
        rows = recheck.diff_fingerprints(recheck.fingerprint(before), recheck.fingerprint(after))
        assert [r["role"] for r in rows if r["changed"]] == ["constraints"], (before_id, after_id)
        rep_b, rep_a = recheck.run_gate(before), recheck.run_gate(after)
        assert (rep_b["verdict"], rep_a["verdict"]) == ("FAIL", "PASS"), (before_id, after_id)
        changes = recheck.compare_reports(rep_b, rep_a)
        assert [c["stage"] for c in changes] == flipped, (before_id, after_id, changes)
        text = recheck.render_pair(before, after, "新增对")
        assert "`FAIL` → `PASS`" in text
        assert "只改了这一份输入" in text
