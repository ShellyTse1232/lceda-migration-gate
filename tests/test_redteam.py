"""P3 的作者构造对抗（不是外部人工盲测）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import redteam  # noqa: E402


def test_expected_is_frozen_before_run_and_declares_not_human_blind():
    exp = json.loads((REPO / "signoff" / "adversarial" / "expected.json").read_text(encoding="utf-8"))
    assert exp["frozen_before_run"] is True
    assert exp["human_blind"] is False
    assert len(exp["controls"]) >= 1 and len(exp["attacks"]) >= 10
    ids = [x["id"] for x in exp["attacks"]]
    assert len(ids) == len(set(ids))
    # 首次运行的一条非安全观察（PENDING vs FAIL）已保留原记录并写明校准。
    first = json.loads((REPO / "signoff" / "REDTEAM.first-run.json").read_text(encoding="utf-8"))
    assert first["summary"]["attacks_detected"] == 13 and first["summary"]["attacks_total"] == 14
    assert any("attack_missing_required_pin_table" == a["id"] and not a["passed"]
               for a in first["attacks"])


def test_seeded_redteam_all_matches_expectations_and_has_positive_control():
    res = redteam.run_all()
    s = res["summary"]
    assert s["all_expected_met"] is True
    assert s["controls_total"] == 1 and s["controls_passed"] == 1 and s["false_rejects"] == 0
    assert s["attacks_total"] == 14 and s["attacks_detected"] == 14
    assert res["human_blind"] is False
    assert res["shadow_only"] is True
    assert "pending" in res["external_human_blind"]
    # 至少这些形状确实被签核层而不是三态 PASS 拦住。
    direct = {a["id"]: a for a in res["attacks"] if a["kind"] == "gate+signoff"}
    for name in ("attack_missing_new_g", "attack_scope_claim_release", "attack_missing_approver",
                 "attack_underdeclare_change", "attack_manifest_missing_compile_unit",
                 "attack_missing_required_pin_table"):
        assert direct[name]["eligible"] is False, name
    assert direct["attack_manifest_missing_compile_unit"]["check_verdict"] == "PASS"
    assert direct["attack_synthetic_board"]["check_verdict"] == "PASS"


def test_written_report_marks_limits_and_counts():
    md = (REPO / "signoff" / "REDTEAM.md").read_text(encoding="utf-8")
    assert "不是外部人工盲测" in md and "human_blind=false" in md
    assert "攻击拦截：**14/14**" in md
    assert "正例控制：**1/1**，误拒 **0**" in md
    assert "外部人工盲测仍待完成" in md
    data = json.loads((REPO / "signoff" / "REDTEAM.json").read_text(encoding="utf-8"))
    assert data["expected_sha256"] == redteam.pack_mod.sha256_file(redteam.EXPECTED)
    assert data["summary"]["all_expected_met"] is True
