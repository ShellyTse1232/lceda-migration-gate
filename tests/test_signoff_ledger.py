"""P4：本地授权名单、签核记录、失效与按影响范围撤销。"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import evidence_pack as ep  # noqa: E402
import signoff_ledger as sl  # noqa: E402

BASE_C = REPO / "signoff" / "fixtures" / "epoch20_rev2" / "constraints.json"
OLD = REPO / "cases" / "case_j_real_rev2" / "old_device.json"
NEW = REPO / "cases" / "case_j_real_rev2" / "new_board.json"
ELF = REPO / "hardware" / "epoch20" / "firmware" / "epoch_main.elf"
DEVICE = REPO / "devices" / "stm32f407vet6.json"
FIXTURE_PACK = REPO / "signoff" / "evidence_packs" / "epoch20-rev2-fixture.zip"


def _registry(path: Path, signers=None, revokers=None) -> Path:
    obj = {
        "schema_version": sl.REGISTRY_SCHEMA,
        "authorized_signers": signers if signers is not None else [
            {"name": "测试签字人", "role": "测试负责人", "active": True},
            {"name": "第二签字人", "role": "第二负责人", "active": True},
        ],
        "authorized_revokers": revokers if revokers is not None else [
            {"name": "测试撤销人", "role": "质量负责人", "active": True},
        ],
    }
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def nonfixture():
    """一份临时去 fixture 标记的可签核包，只供签发/撤销机制测试（不是真实签核）。"""
    with tempfile.TemporaryDirectory(dir=REPO / "signoff", prefix="_tmp_ledger_test_") as td:
        root = Path(td)
        c = json.loads(BASE_C.read_text(encoding="utf-8"))
        c["signoff"].pop("fixture_only", None)
        c["signoff"]["contract_approval"].update({
            "approver": "临时测试合同批准人", "reference": "tests/test_signoff_ledger.py",
        })
        c["firmware"]["pins"] = os.path.relpath(REPO / "hardware/epoch20/firmware/1.ioc",
                                               root).replace("\\", "/")
        c["build"]["manifest"] = "hardware/epoch20/firmware/build-full.json"
        cp = root / "constraints.json"
        cp.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        pack = root / "pack.zip"
        m = ep.build_pack(cp, OLD, NEW, ELF, DEVICE, pack)
        assert m["qualification"]["eligible"] is True and m["qualification"]["fixture_only"] is False
        assert ep.verify_pack(pack, REPO, replay=True)["ok"] is True
        yield {"pack": pack, "manifest": m, "root": root}


def test_default_registry_is_empty_and_cannot_issue(tmp_path, nonfixture):
    reg = json.loads((REPO / "signoff" / "registry.json").read_text(encoding="utf-8"))
    assert reg["authorized_signers"] == [] and reg["authorized_revokers"] == []
    with pytest.raises(PermissionError):
        sl.issue_record(nonfixture["pack"], "没有任何人被授权", REPO / "signoff" / "registry.json",
                        tmp_path / "ledger.jsonl", REPO)
    assert not (tmp_path / "ledger.jsonl").exists()


def test_fixture_only_pack_cannot_be_issued_even_with_authorized_name(tmp_path):
    reg = _registry(tmp_path / "registry.json")
    with pytest.raises(PermissionError, match="fixture_only"):
        sl.issue_record(FIXTURE_PACK, "测试签字人", reg, tmp_path / "ledger.jsonl", REPO)


def test_authorized_issue_binds_scope_rules_digest_and_owner(tmp_path, nonfixture):
    reg = _registry(tmp_path / "registry.json")
    ledger = tmp_path / "ledger.jsonl"
    rec = sl.issue_record(nonfixture["pack"], "测试签字人", reg, ledger, REPO, note="机制测试")
    assert rec["signer"] == "测试签字人" and rec["role"] == "测试负责人"
    assert rec["charter_id"] == "constraint-consistency-v1"
    assert rec["gate_version"] == "gate-2026.12.22-signoff1"
    assert rec["rules_digest"] and rec["pack_id"] == nonfixture["manifest"]["pack_id"]
    assert rec["evidence_archive"]["sha256"] == ep.sha256_file(nonfixture["pack"])
    assert rec["result_digest"] == nonfixture["manifest"]["replay"]["expected_result_digest"]
    assert set(rec["inputs"]) == {"constraints", "old_device", "new_board", "elf",
                                   "firmware_config", "build_manifest"}
    assert rec["change_types"] == ["pin_or_net_change"]
    assert "PCB" in " ".join(rec["scope"]["excluded"])
    assert rec["invalid_if"] and "证据包" in rec["invalid_if"][0]
    assert rec["local_attestation"]["identity_verified"] is False
    recs = sl.materialize_records(ledger, REPO, check_packs=True, replay=True)
    assert len(recs) == 1 and recs[0]["effective_status"] == "active"
    assert recs[0]["record_id"] == rec["record_id"]


def test_tampered_archive_invalidates_active_record(tmp_path, nonfixture):
    reg = _registry(tmp_path / "registry.json")
    ledger = tmp_path / "ledger.jsonl"
    rec = sl.issue_record(nonfixture["pack"], "测试签字人", reg, ledger, REPO)
    raw = nonfixture["pack"].read_bytes()
    nonfixture["pack"].write_bytes(raw + b"x")
    try:
        recs = sl.materialize_records(ledger, REPO, check_packs=True, replay=False)
        assert recs[0]["effective_status"] == "invalid"
        assert "evidence_archive_sha256_changed" in recs[0]["invalid_reasons"]
    finally:
        nonfixture["pack"].write_bytes(raw)
    assert rec["record_id"]


def test_unauthorized_revoke_and_false_pass_requires_regression(tmp_path, nonfixture):
    reg = _registry(tmp_path / "registry.json")
    ledger = tmp_path / "ledger.jsonl"
    rec = sl.issue_record(nonfixture["pack"], "测试签字人", reg, ledger, REPO)
    with pytest.raises(PermissionError):
        sl.revoke_record(ledger, reg, rec["record_id"], "测试签字人", "无权", REPO)
    with pytest.raises(ValueError, match="回归"):
        sl.revoke_record(ledger, reg, rec["record_id"], "测试撤销人", "假 PASS", REPO,
                         regression_case=None, false_pass=True)
    assert sl.materialize_records(ledger)[0]["effective_status"] == "active"
    sl.revoke_record(ledger, reg, rec["record_id"], "测试撤销人", "确认假 PASS", REPO,
                     regression_case="tests/test_signoff.py", false_pass=True)
    got = sl.materialize_records(ledger)[0]
    assert got["effective_status"] == "revoked"
    assert got["revocations"][-1]["false_pass"] is True
    assert got["revocations"][-1]["regression_case"] == "tests/test_signoff.py"


def test_impact_locates_only_matching_records_then_revokes_and_adds_regression(tmp_path, nonfixture):
    reg = _registry(tmp_path / "registry.json")
    ledger = tmp_path / "ledger.jsonl"
    a = sl.issue_record(nonfixture["pack"], "测试签字人", reg, ledger, REPO)
    b = sl.issue_record(nonfixture["pack"], "第二签字人", reg, ledger, REPO)
    assert a["record_id"] != b["record_id"]
    recs = sl.materialize_records(ledger, REPO)
    assert {r["record_id"] for r in sl.impact_matches(recs, rule_digest=a["rules_digest"])} == {
        a["record_id"], b["record_id"]}
    assert sl.impact_matches(recs, rule_digest="0" * 64) == []
    assert sl.impact_matches(recs, pack_sha256=a["evidence_archive"]["sha256"]) == recs
    assert sl.impact_matches(recs, input_sha256=a["inputs"]["new_board"]["sha256"]) == recs
    with pytest.raises(ValueError):
        sl.revoke_impact(ledger, reg, "测试撤销人", "规则缺陷", REPO, None, rule_digest=a["rules_digest"])
    assert all(r["effective_status"] == "active" for r in sl.materialize_records(ledger))
    ev = sl.revoke_impact(ledger, reg, "测试撤销人", "该规则版本发现可复现假 PASS", REPO,
                          "tests/test_signoff.py", rule_digest=a["rules_digest"])
    assert set(ev["record_ids"]) == {a["record_id"], b["record_id"]}
    got = sl.materialize_records(ledger)
    assert all(r["effective_status"] == "revoked" for r in got)
    assert all(r["revocations"][-1]["regression_case"] == "tests/test_signoff.py" for r in got)
    assert sl.impact_matches(got, rule_digest=a["rules_digest"]) == []
