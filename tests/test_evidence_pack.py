"""P2 证据包：完整镜像、原始网表链、确定性、字节/规则/复跑失效。"""

from __future__ import annotations

import json
import shutil
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import evidence_pack as ep  # noqa: E402

PACK = REPO / "signoff" / "evidence_packs" / "epoch20-rev2-fixture.zip"
BASE_C = REPO / "signoff" / "fixtures" / "epoch20_rev2" / "constraints.json"
OLD = REPO / "cases" / "case_j_real_rev2" / "old_device.json"
NEW = REPO / "cases" / "case_j_real_rev2" / "new_board.json"
ELF = REPO / "hardware" / "epoch20" / "firmware" / "epoch_main.elf"
DEVICE = REPO / "devices" / "stm32f407vet6.json"


def _manifest(path: Path = PACK) -> dict:
    with zipfile.ZipFile(path) as zf:
        return json.loads(zf.read("PACK.json"))


def _rewrite(src: Path, dst: Path, mutate) -> None:
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info)
            action = mutate(info.filename, data)
            if action == "drop":
                continue
            if isinstance(action, bytes):
                data = action
            elif isinstance(action, tuple) and action[0] == "add":
                zout.writestr(info.filename, data)
                zout.writestr(action[1], action[2])
                continue
            zout.writestr(info.filename, data)


def test_committed_pack_is_eligible_and_replays_from_isolated_payload():
    res = ep.verify_pack(PACK, REPO, replay=True)
    assert res["ok"] is True
    assert res["integrity"] is True and res["rules_ok"] is True and res["replay_ok"] is True
    assert res["eligible"] is True and res["label"] == "可签核"
    assert res["fixture_only"] is True
    assert res["reasons"] == []


def test_pack_carries_raw_netlists_source_closure_rule_versions_and_command():
    m = _manifest()
    files = m["files"]
    assert m["schema_version"] == ep.PACK_FORMAT
    assert "gate-2026.12.22-signoff1" == m["gate_version"]
    assert m["charter_id"] == "constraint-consistency-v1"
    assert m["rules"]["files"]["tools/signoff.py"] and m["rules"]["files"]["tools/evidence_pack.py"]
    assert m["replay"]["expected_result_digest"]
    assert "evidence_pack.py verify" in m["replay"]["command"]
    roles = {r for ent in files.values() for r in ent.get("roles", [])}
    for role in ("old_device_raw_netlist", "new_board_raw_netlist", "old_device", "new_board",
                 "constraints", "elf", "firmware_config", "build_manifest", "manifest_source",
                 "device_evidence", "pin_capability_data", "extra"):
        assert role in roles, role
    assert "payload/runs/eprj3/EPOCH-20/netlist-local.enet" in files
    assert "payload/runs/eprj3/EPOCH-20-rev2/netlist-rev2.enet" in files
    assert "payload/hardware/epoch20/firmware/source-snapshot/Core/Src/main.c" in files
    assert "payload/hardware/epoch20/firmware/build-full.json" in files
    assert "payload/cases/case_j_real_rev2/rev2.patch" in files
    chain = m["derivation_chain"]
    assert {c["side"] for c in chain} == {"old_device", "new_board"}
    assert all(c["source_level"] == "project_export_facts" and c["derived_fields_match"] for c in chain)
    assert len(chain) == 2
    assert all(ent["sha256"] and ent["bytes"] > 0 for ent in files.values())


def test_inspect_answers_signed_scope_version_and_replay_without_running():
    with zipfile.ZipFile(PACK) as zf:
        m = json.loads(zf.read("PACK.json"))
    text = ep.render_inspect(m, "deadbeef")
    assert "打包时签核资格：可签核" in text
    assert "fixture_only" in text and "不得作为真实签核" in text
    assert "不包括：电气兼容" in text and "最终放行决定" in text
    assert "变更类型：pin_or_net_change" in text
    assert "gate-2026.12.22-signoff1" in text
    assert "evidence_pack.py verify" in text and "--replay" in text
    assert "SHA-256 不是外部证明" in text
    assert "原始网表派生链" in text


def test_single_payload_byte_change_fails_integrity(tmp_path):
    target = "payload/signoff/fixtures/epoch20_rev2/constraints.json"
    bad = tmp_path / "bad.zip"
    _rewrite(PACK, bad, lambda n, d: d[:-1] + bytes([d[-1] ^ 1]) if n == target else None)
    res = ep.verify_pack(bad, REPO, replay=False)
    assert res["ok"] is False and res["integrity"] is False
    assert "payload_hash_mismatch" in [r["code"] for r in res["reasons"]]


def test_removed_and_extra_members_fail(tmp_path):
    rm = tmp_path / "rm.zip"
    _rewrite(PACK, rm, lambda n, d: "drop" if n == "payload/hardware/epoch20/firmware/1.ioc" else None)
    assert "missing_payload" in [r["code"] for r in ep.verify_pack(rm, REPO, replay=False)["reasons"]]
    ex = tmp_path / "ex.zip"
    _rewrite(PACK, ex, lambda n, d: ("add", "payload/evil.txt", b"x") if n == "PACK.json" else None)
    assert "extra_payload" in [r["code"] for r in ep.verify_pack(ex, REPO, replay=False)["reasons"]]


def test_changed_rule_byte_invalidates_old_pack(tmp_path):
    fake = tmp_path / "checkout"
    (fake / "tools").mkdir(parents=True)
    for name in ep.RULE_NAMES:
        shutil.copyfile(REPO / "tools" / name, fake / "tools" / name)
    with (fake / "tools" / "gate.py").open("ab") as fh:
        fh.write(b"\n# changed rule byte\n")
    res = ep.verify_pack(PACK, fake, replay=False)
    assert res["ok"] is False and res["rules_ok"] is False
    assert "rules_changed" in [x["code"] for x in res["reasons"]]


def test_pack_manifest_edit_without_updating_id_is_caught(tmp_path):
    def mutate(n, d):
        if n == "PACK.json":
            m = json.loads(d)
            m["qualification"]["label"] = "可签核（伪造）"
            return (json.dumps(m, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    bad = tmp_path / "packid.zip"
    _rewrite(PACK, bad, mutate)
    res = ep.verify_pack(bad, REPO, replay=False)
    assert res["ok"] is False
    assert any(r["code"] in ("pack_id_mismatch", "payload_hash_mismatch") for r in res["reasons"])


def test_pack_build_is_deterministic(tmp_path):
    extras = [REPO / "cases/case_j_real_rev2/rev2.patch",
              REPO / "cases/case_j_real_rev2/netlist-compare.json",
              REPO / "hardware/epoch20/PROVENANCE.md",
              REPO / "signoff/fixtures/epoch20_rev2/README.md"]
    a, b = tmp_path / "a.zip", tmp_path / "b.zip"
    ep.build_pack(BASE_C, OLD, NEW, ELF, DEVICE, a, extras)
    ep.build_pack(BASE_C, OLD, NEW, ELF, DEVICE, b, extras)
    assert a.read_bytes() == b.read_bytes()
    assert ep.sha256_file(a) == ep.sha256_file(b)


def test_missing_required_input_fails_build_cleanly(tmp_path):
    try:
        ep.build_pack(BASE_C, OLD, tmp_path / "not-there.json", ELF, DEVICE, tmp_path / "x.zip")
    except FileNotFoundError as exc:
        assert "new_board" in str(exc)
    else:
        raise AssertionError("缺少必填输入不应静默出包")
