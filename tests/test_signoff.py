"""签核资格层：不改三态，但检查 PASS 不再自动等于可签核。"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import gate  # noqa: E402
import signoff  # noqa: E402

BASE = REPO / "signoff" / "fixtures" / "epoch20_rev2" / "constraints.json"
OLD = REPO / "cases" / "case_j_real_rev2" / "old_device.json"
NEW = REPO / "cases" / "case_j_real_rev2" / "new_board.json"
ELF = REPO / "hardware" / "epoch20" / "firmware" / "epoch_main.elf"
DEVICE = REPO / "devices" / "stm32f407vet6.json"


def _base() -> dict:
    return json.loads(BASE.read_text(encoding="utf-8"))


def _run(cpath, old=OLD, new=NEW, elf=ELF, device=DEVICE):
    rep = gate.run(Path(cpath), Path(old), Path(elf), Path(device), Path(new) if new else None)
    return rep, signoff.assess(rep)


def _variant(tmp_path: Path, mutate=None, name="c.json") -> Path:
    c = _base()
    # 临时约束在仓库外；不依赖约束目录解析的输入应给绝对路径（本测试不做证据包复跑）。
    c["firmware"]["pins"] = str((REPO / "hardware/epoch20/firmware/1.ioc").resolve())
    c["build"]["manifest"] = str((REPO / "hardware/epoch20/firmware/build-full.json").resolve())
    if mutate:
        mutate(c)
    p = tmp_path / name
    p.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    return p


def test_gate_pass_is_only_check_conclusion_not_release():
    case = REPO / "cases" / "case_g_real_hold"
    rep = gate.run(case / "constraints.json", case / "old_device.json", ELF, DEVICE, None)
    assert rep["verdict"] == "PASS"
    assert rep["migration"]["verdict"] == "PENDING"
    q = signoff.assess(rep)
    assert q["eligible"] is False and q["label"] == "不可签核"
    assert q["reasons"][0]["code"] == "migration_not_established"
    assert "只验约束方案" in q["reasons"][0]["message"]
    text = gate.render(rep)
    assert "检查结论（三态）：PASS" in text
    assert "总判决" not in text
    assert "不等于可签核或放行" in text


def test_fixture_is_eligible_but_explicitly_only_fixture():
    rep, q = _run(BASE)
    assert rep["verdict"] == "PASS"
    assert q["eligible"] is True and q["label"] == "可签核"
    assert q["fixture_only"] is True and q["binding_effect"] == "none_fixture_only"
    assert q["approval"]["evidence_level"] == "self_asserted"
    assert q["approval_authenticated"] is False
    assert q["change_types"] == ["pin_or_net_change"]
    assert q["reason_codes"] == []
    assert len(q["criteria"]) == 8 and all(x["verdict"] == "PASS" and x["executed"] for x in q["criteria"])
    assert q["derivation_chain"] and all(x["derived_fields_match"] for x in q["derivation_chain"])
    assert q["manifest_source_set"]["compile_units"] == 36
    assert "不包括电气兼容" in q["opinion"]
    assert "PCB" in q["opinion"] and "烧录一致性" in q["opinion"]
    assert any("最终放行" in x for x in q["scope"]["excluded"])


def test_signoff_mode_exit_is_nonzero_for_pass_without_new(capsys):
    case = REPO / "cases" / "case_g_real_hold"
    argv = ["--constraints", str(case / "constraints.json"), "--old", str(case / "old_device.json"),
            "--elf", str(ELF), "--device", str(DEVICE), "--signoff", "--json"]
    assert gate.main(argv) == 3
    out = json.loads(capsys.readouterr().out)
    assert out["verdict"] == "PASS" and out["signoff"]["eligible"] is False


def test_signoff_mode_exit_zero_only_for_eligible_fixture(capsys):
    argv = ["--constraints", str(BASE), "--old", str(OLD), "--new", str(NEW),
            "--elf", str(ELF), "--device", str(DEVICE), "--signoff", "--json"]
    assert gate.main(argv) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["signoff"]["eligible"] is True and out["signoff"]["fixture_only"] is True


def test_signoff_cli_reports_reasons_and_nonzero(capsys):
    case = REPO / "cases" / "case_g_real_hold"
    assert signoff.main(["--constraints", str(case / "constraints.json"),
                         "--old", str(case / "old_device.json"), "--elf", str(ELF),
                         "--device", str(DEVICE), "--brief"]) == 3
    out = capsys.readouterr().out
    assert "签核资格：不可签核" in out and "migration_not_established" in out


def test_scope_overreach_extra_field_is_rejected(tmp_path):
    def mutate(c):
        c["signoff"]["requested_opinion"] = "板子可投产并最终放行"
    rep, q = _run(_variant(tmp_path, mutate))
    assert rep["verdict"] == "PASS" and q["eligible"] is False
    assert "signoff_scope_overreach" in q["reason_codes"]


def test_missing_approver_and_missing_change_types_are_not_silent(tmp_path):
    def no_appr(c):
        c["signoff"].pop("contract_approval")
    q = _run(_variant(tmp_path, no_appr, "a.json"))[1]
    assert q["eligible"] is False and "contract_approval_missing" in q["reason_codes"]

    def no_types(c):
        c["signoff"].pop("change_types")
    q2 = _run(_variant(tmp_path, no_types, "b.json"))[1]
    assert q2["eligible"] is False and "change_types_missing" in q2["reason_codes"]


def test_underdeclared_change_type_rejected(tmp_path):
    def mutate(c):
        c["signoff"]["change_types"] = ["firmware_rebuild"]
    rep, q = _run(_variant(tmp_path, mutate))
    assert rep["verdict"] == "PASS"
    assert q["eligible"] is False and "change_type_underdeclared" in q["reason_codes"]


def test_self_asserted_cannot_claim_external_level(tmp_path):
    def mutate(c):
        c["signoff"]["contract_approval"]["evidence_level"] = "external_certified"
    q = _run(_variant(tmp_path, mutate))[1]
    assert q["eligible"] is False
    assert "contract_approval_evidence_level" in q["reason_codes"]


def test_manifest_missing_compile_unit_gate_pass_signoff_rejects(tmp_path):
    m = json.loads((REPO / "hardware/epoch20/firmware/build-full.json").read_text(encoding="utf-8"))
    m["sources"] = [s for s in m["sources"] if not s["path"].endswith("startup_stm32f407xx.s")]
    mp = tmp_path / "manifest.json"
    mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    def mutate(c):
        c["build"]["manifest"] = str(mp)
    rep, q = _run(_variant(tmp_path, mutate))
    assert rep["verdict"] == "PASS"
    assert q["eligible"] is False and "source_set_complete" in q["reason_codes"]
    assert q["manifest_source_set"] == {} or q["manifest_source_set"].get("compile_units") is None


def test_manifest_missing_firmware_in_sources_gate_pass_signoff_rejects(tmp_path):
    m = json.loads((REPO / "hardware/epoch20/firmware/build-full.json").read_text(encoding="utf-8"))
    m["sources"] = [s for s in m["sources"] if not s["path"].endswith("/1.ioc")]
    mp = tmp_path / "manifest.json"
    mp.write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    def mutate(c):
        c["build"]["manifest"] = str(mp)
    rep, q = _run(_variant(tmp_path, mutate))
    assert rep["verdict"] == "PASS"
    assert q["eligible"] is False and "source_set_complete" in q["reason_codes"]


def test_synthetic_fixture_can_pass_check_but_not_signoff():
    case = REPO / "cases" / "case_b_clock"
    rep = gate.run(case / "constraints.json", case / "old_device.json", case / "fw.elf",
                   REPO / "devices/stm32f407vgt6.json", case / "new_board.json")
    q = signoff.assess(rep)
    assert rep["verdict"] == "PASS"
    assert q["eligible"] is False and "source_level_not_signable" in q["reason_codes"]


def test_old_fact_tamper_gate_still_pass_but_raw_derivation_rejects(tmp_path):
    old = json.loads(OLD.read_text(encoding="utf-8"))
    old.pop("crystals", None)
    op = tmp_path / "old.json"
    op.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
    rep, q = _run(BASE, old=op)
    assert rep["verdict"] == "PASS"
    assert q["eligible"] is False and "raw_netlist_derivation_mismatch" in q["reason_codes"]


def test_missing_new_board_pin_table_never_eligible(tmp_path):
    n = json.loads(NEW.read_text(encoding="utf-8"))
    n.pop("board_pins", None)
    np = tmp_path / "new.json"
    np.write_text(json.dumps(n, ensure_ascii=False), encoding="utf-8")
    rep, q = _run(BASE, new=np)
    assert rep["verdict"] == "FAIL" and q["eligible"] is False
    assert "criterion_not_passed:引脚占用与复用" in q["reason_codes"]


def test_required_stage_omission_is_caught_even_if_report_says_pass():
    rep, q = _run(BASE)
    broken = copy.deepcopy(rep)
    broken["stages"] = [s for s in broken["stages"] if s["stage"] != "固件体积"]
    q2 = signoff.assess(broken)
    assert q2["eligible"] is False
    assert "criterion_not_passed:固件体积" in q2["reason_codes"]
    assert "all_required_criteria_executed" in q2["reason_codes"]
