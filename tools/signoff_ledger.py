#!/usr/bin/env python3
"""签核记录、授权名单与撤销/失效登记（P4）。

它不是 PKI。这里的「授权」只来自本仓库外的组织治理：registry.json 中列出的
有名字的人。工具只做本地审计记录，不验证真人身份，更不能替人签字。默认仓库的
名单是空的——没有真实授权人时，任何记录都签发不了。

    python tools/signoff_ledger.py issue --pack <zip> --signer <name> \
        --registry signoff/registry.json --ledger signoff/ledger.jsonl
    python tools/signoff_ledger.py verify --ledger signoff/ledger.jsonl --replay
    python tools/signoff_ledger.py revoke --record <id> --by <name> --reason ...
    python tools/signoff_ledger.py impact --rule-digest <sha> [--pack-sha256 ...]
    python tools/signoff_ledger.py revoke-impact --rule-digest <sha> --by <name> \
        --reason ... --regression tests/test_x.py

记录不继承：verify 每次都重新检查归档 SHA、规则字节、证据复跑。规则/输入/归档任
一改变，原来的 active 记录会显示 invalid；假 PASS 可凭 rule digest / pack sha 定
位所有受影响记录，并要求补一个存在的回归案例路径后再撤销这一批。
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import evidence_pack as pack_mod
import signoff as signoff_mod

REGISTRY_SCHEMA = "lceda-signoff-registry/1"
LEDGER_SCHEMA = "lceda-signoff-ledger-event/1"


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _canonical(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def load_registry(path: Path) -> dict:
    try:
        obj = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"授权名单不可读：{path}：{exc}") from exc
    if not isinstance(obj, dict) or obj.get("schema_version") != REGISTRY_SCHEMA:
        raise ValueError(f"授权名单格式不对：{path}")
    return obj


def _people(registry: dict, key: str) -> list[dict]:
    items = registry.get(key)
    return [x for x in items if isinstance(x, dict) and x.get("active", True) and x.get("name")] \
        if isinstance(items, list) else []


def _find_person(registry: dict, key: str, name: str) -> dict | None:
    for person in _people(registry, key):
        if person.get("name") == name:
            return person
    return None


def read_events(path: Path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    out = []
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"ledger 第 {n} 行不是合法 JSON：{exc}") from exc
        if not isinstance(obj, dict) or obj.get("schema") != LEDGER_SCHEMA:
            raise ValueError(f"ledger 第 {n} 行 schema 不对")
        out.append(obj)
    return out


def _append(path: Path, event: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")


def _role_ok(person: dict, charter_id: str) -> bool:
    scopes = person.get("charter_ids")
    return not scopes or charter_id in scopes


def issue_record(pack_path: Path, signer: str, registry_path: Path, ledger_path: Path,
                 repo: Path = REPO, note: str = "") -> dict:
    registry = load_registry(registry_path)
    person = _find_person(registry, "authorized_signers", signer)
    if person is None:
        raise PermissionError(f"'{signer}' 不在授权签字人名单中；工具不能自行授权或代人签字")
    vr = pack_mod.verify_pack(Path(pack_path), Path(repo), replay=True)
    if not vr.get("ok"):
        raise PermissionError("证据包校验/复跑未通过：" + "；".join(r["code"] for r in vr.get("reasons") or []))
    if not vr.get("eligible"):
        raise PermissionError("证据包不是可签核状态：" + "、".join(vr.get("reason_codes") or []))
    manifest = vr["manifest"]
    if (manifest.get("qualification") or {}).get("fixture_only"):
        raise PermissionError("fixture_only 测试夹具不允许签发真实签核记录")
    if not _role_ok(person, manifest["charter_id"]):
        raise PermissionError("该签字人不具备此章程范围的授权")
    pack = Path(pack_path)
    try:
        stored_pack = pack.resolve().relative_to(Path(repo).resolve()).as_posix()
    except ValueError:
        stored_pack = str(pack.resolve())
    files = manifest.get("files") or {}
    inputs = {}
    for ent_name, ent in files.items():
        for role in ent.get("roles") or []:
            if role in {"constraints", "old_device", "new_board", "elf", "firmware_config", "build_manifest"}:
                inputs[role] = {"path": ent_name[len("payload/"):], "sha256": ent["sha256"]}
    record = {
        "record_id": "", "event": "issue", "schema": LEDGER_SCHEMA,
        "issued_at": _now(), "signer": signer, "role": person.get("role", ""),
        "charter_id": manifest["charter_id"], "policy_version": manifest["policy_version"],
        "gate_version": manifest["gate_version"],
        "rules_digest": manifest["rules"]["digest"], "pack_id": manifest["pack_id"],
        "evidence_archive": {"path": stored_pack, "sha256": vr["archive_sha256"]},
        "result_digest": manifest["replay"]["expected_result_digest"],
        "inputs": inputs,
        "change_types": manifest["qualification"].get("change_types") or [],
        "scope": manifest["qualification"].get("scope") or {},
        "opinion": manifest["qualification"].get("opinion") or signoff_mod.OPINION,
        "invalid_if": signoff_mod.INVALID_IF,
        "source_levels": manifest.get("source_levels") or {},
        "approval": manifest.get("result", {}).get("qualification", {}).get("approval") or {},
        "note": note,
        "local_attestation": {
            "type": "repository ledger registration only",
            "identity_verified": False,
            "note": "名单来自本地 registry；这不是密码学签名，也不替代组织授权",
        },
    }
    record["record_id"] = hashlib.sha256(_canonical({
        k: v for k, v in record.items() if k != "record_id"
    })).hexdigest()[:16]
    _append(Path(ledger_path), record)
    return record


def _pack_for_record(record: dict, repo: Path) -> Path:
    p = Path(record["evidence_archive"]["path"])
    return p if p.is_absolute() else Path(repo) / p


def materialize_records(ledger_path: Path, repo: Path = REPO, check_packs: bool = False,
                         replay: bool = False) -> list[dict]:
    events = read_events(ledger_path)
    records: dict[str, dict] = {}
    order = []
    for e in events:
        rid = e.get("record_id")
        if e.get("event") == "issue":
            if rid in records:
                continue
            records[rid] = {**e, "revocations": [], "effective_status": "active",
                            "invalid_reasons": []}
            order.append(rid)
        elif e.get("event") == "revoke":
            if rid in records:
                records[rid]["revocations"].append(e)
                records[rid]["effective_status"] = "revoked"
        elif e.get("event") == "revoke_impact":
            for target in e.get("record_ids") or []:
                if target in records:
                    records[target]["revocations"].append(e)
                    records[target]["effective_status"] = "revoked"
    out = [records[x] for x in order]
    if check_packs:
        for rec in out:
            if rec["effective_status"] == "revoked":
                continue
            pack = _pack_for_record(rec, Path(repo))
            if not pack.is_file():
                rec["effective_status"] = "invalid"
                rec["invalid_reasons"].append("evidence_archive_missing")
                continue
            if pack_mod.sha256_file(pack) != rec["evidence_archive"].get("sha256"):
                rec["effective_status"] = "invalid"
                rec["invalid_reasons"].append("evidence_archive_sha256_changed")
                continue
            vr = pack_mod.verify_pack(pack, Path(repo), replay=replay)
            if not vr.get("integrity") or not vr.get("rules_ok"):
                rec["effective_status"] = "invalid"
                rec["invalid_reasons"].extend(r["code"] for r in vr.get("reasons") or []
                                                if r["code"] in {"rules_changed", "payload_hash_mismatch",
                                                                  "pack_id_mismatch", "rules_digest_mismatch"})
            elif not vr.get("eligible"):
                rec["effective_status"] = "invalid"
                rec["invalid_reasons"].append("evidence_no_longer_eligible")
            elif replay and not vr.get("replay_ok"):
                rec["effective_status"] = "invalid"
                rec["invalid_reasons"].append("replay_mismatch")
            if (vr.get("manifest", {}).get("rules", {}).get("digest") != rec.get("rules_digest")):
                rec["effective_status"] = "invalid"
                rec["invalid_reasons"].append("rules_digest_changed")
    return out


def impact_matches(records: list[dict], *, rule_digest: str | None = None,
                   pack_sha256: str | None = None, pack_id: str | None = None,
                   gate_version: str | None = None, input_sha256: str | None = None) -> list[dict]:
    out = []
    for rec in records:
        if rec.get("effective_status") == "revoked":
            continue
        match = False
        if rule_digest:
            match = match or rec.get("rules_digest") == rule_digest
        if pack_sha256:
            match = match or rec.get("evidence_archive", {}).get("sha256") == pack_sha256
        if pack_id:
            match = match or rec.get("pack_id") == pack_id
        if gate_version:
            match = match or rec.get("gate_version") == gate_version
        if input_sha256:
            match = match or any((v or {}).get("sha256") == input_sha256
                                 for v in (rec.get("inputs") or {}).values())
        out.append(rec) if match else None
    return out


def revoke_record(ledger_path: Path, registry_path: Path, record_id: str, by: str,
                  reason: str, repo: Path = REPO, regression_case: str | None = None,
                  false_pass: bool = False) -> dict:
    registry = load_registry(registry_path)
    if _find_person(registry, "authorized_revokers", by) is None:
        raise PermissionError(f"'{by}' 不在授权撤销人名单中")
    records = {r["record_id"]: r for r in materialize_records(ledger_path)}
    if record_id not in records:
        raise ValueError(f"记录不存在：{record_id}")
    if not reason.strip():
        raise ValueError("撤销必须写原因")
    if false_pass:
        if not regression_case or not (Path(repo) / regression_case).exists():
            raise ValueError("确认假 PASS 的撤销必须补一个已存在、可运行的回归案例/测试路径")
    event = {"schema": LEDGER_SCHEMA, "event": "revoke", "revoked_at": _now(),
             "record_id": record_id, "revoked_by": by, "reason": reason}
    if false_pass:
        event.update({"false_pass": True, "regression_case": regression_case})
    _append(ledger_path, event)
    return event


def revoke_impact(ledger_path: Path, registry_path: Path, by: str, reason: str,
                  repo: Path = REPO, regression_case: str | None = None,
                  **criteria) -> dict:
    if not any(criteria.get(x) for x in ("rule_digest", "pack_sha256", "pack_id", "gate_version", "input_sha256")):
        raise ValueError("至少给一个影响范围条件（rule_digest / pack_sha256 / pack_id / gate_version / input_sha256）")
    registry = load_registry(registry_path)
    if _find_person(registry, "authorized_revokers", by) is None:
        raise PermissionError(f"'{by}' 不在授权撤销人名单中")
    if not reason.strip():
        raise ValueError("撤销必须写原因")
    if not regression_case or not (Path(repo) / regression_case).exists():
        raise ValueError("按影响范围撤销必须同时补一个已存在的回归案例/测试路径")
    records = materialize_records(ledger_path, repo)
    targets = impact_matches(records, **criteria)
    ids = [r["record_id"] for r in targets if r["effective_status"] == "active"]
    event = {"schema": LEDGER_SCHEMA, "event": "revoke_impact", "revoked_at": _now(),
             "record_ids": ids, "revoked_by": by, "reason": reason,
             "criteria": {k: v for k, v in criteria.items() if v},
             "regression_case": regression_case}
    _append(ledger_path, event)
    return event


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    ap = argparse.ArgumentParser(description="签核记录、授权名单与撤销（本地审计，不是 PKI）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    iss = sub.add_parser("issue")
    iss.add_argument("--pack", required=True)
    iss.add_argument("--signer", required=True)
    iss.add_argument("--registry", default=str(REPO / "signoff" / "registry.json"))
    iss.add_argument("--ledger", default=str(REPO / "signoff" / "ledger.jsonl"))
    iss.add_argument("--note", default="")
    ver = sub.add_parser("verify")
    ver.add_argument("--ledger", default=str(REPO / "signoff" / "ledger.jsonl"))
    ver.add_argument("--repo", default=str(REPO))
    ver.add_argument("--replay", action="store_true")
    ver.add_argument("--json", action="store_true")
    rev = sub.add_parser("revoke")
    rev.add_argument("--record", required=True)
    rev.add_argument("--by", required=True)
    rev.add_argument("--reason", required=True)
    rev.add_argument("--registry", default=str(REPO / "signoff" / "registry.json"))
    rev.add_argument("--ledger", default=str(REPO / "signoff" / "ledger.jsonl"))
    rev.add_argument("--regression", default=None)
    rev.add_argument("--false-pass", action="store_true")
    imp = sub.add_parser("impact")
    imp.add_argument("--ledger", default=str(REPO / "signoff" / "ledger.jsonl"))
    imp.add_argument("--repo", default=str(REPO))
    imp.add_argument("--rule-digest")
    imp.add_argument("--pack-sha256")
    imp.add_argument("--pack-id")
    imp.add_argument("--gate-version")
    imp.add_argument("--input-sha256")
    imp.add_argument("--json", action="store_true")
    ri = sub.add_parser("revoke-impact")
    ri.add_argument("--by", required=True)
    ri.add_argument("--reason", required=True)
    ri.add_argument("--regression", required=True)
    ri.add_argument("--registry", default=str(REPO / "signoff" / "registry.json"))
    ri.add_argument("--ledger", default=str(REPO / "signoff" / "ledger.jsonl"))
    ri.add_argument("--rule-digest")
    ri.add_argument("--pack-sha256")
    ri.add_argument("--pack-id")
    ri.add_argument("--gate-version")
    ri.add_argument("--input-sha256")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "issue":
            rec = issue_record(Path(args.pack), args.signer, Path(args.registry),
                               Path(args.ledger), REPO, args.note)
            print(f"已签发本地审计记录 {rec['record_id']}（签字人 {rec['signer']}；非 PKI 签名）")
            print("这是按本地授权名单登记的签核记录，不是最终放行决定，也不证明身份真实。")
            return 0
        if args.cmd == "verify":
            recs = materialize_records(Path(args.ledger), Path(args.repo),
                                       check_packs=True, replay=args.replay)
            if args.json:
                print(json.dumps(recs, ensure_ascii=False, indent=2))
            else:
                if not recs:
                    print("台账为空；没有签核记录。")
                for r in recs:
                    print(f"{r['record_id']}  {r['effective_status']:8} {r['signer']}  "
                          f"规则 {r.get('gate_version')}  archive {r['evidence_archive']['sha256'][:12]}… "
                          f"{' '.join(r.get('invalid_reasons') or [])}")
            bad = [r for r in recs if r.get("effective_status") == "invalid"]
            return 1 if bad else 0
        if args.cmd == "revoke":
            ev = revoke_record(Path(args.ledger), Path(args.registry), args.record, args.by,
                               args.reason, REPO, args.regression, args.false_pass)
            print(f"已登记撤销：{args.record}（by {args.by}）")
            return 0
        if args.cmd == "impact":
            recs = materialize_records(Path(args.ledger), Path(args.repo))
            criteria = {"rule_digest": args.rule_digest, "pack_sha256": args.pack_sha256,
                        "pack_id": args.pack_id, "gate_version": args.gate_version,
                        "input_sha256": args.input_sha256}
            hits = impact_matches(recs, **criteria)
            if args.json:
                print(json.dumps([{"record_id": r["record_id"], "status": r["effective_status"],
                                   "signer": r.get("signer"), "pack_id": r.get("pack_id"),
                                   "rules_digest": r.get("rules_digest")} for r in hits],
                                 ensure_ascii=False, indent=2))
            else:
                print(f"受影响记录 {len(hits)} 条")
                for r in hits:
                    print(f"  {r['record_id']}  {r['effective_status']}  签字人 {r.get('signer')}  "
                          f"pack {str(r.get('pack_id'))[:12]}…  {r.get('evidence_archive', {}).get('path')}")
            return 0
        if args.cmd == "revoke-impact":
            crit = {k: getattr(args, k) for k in ("rule_digest", "pack_sha256", "pack_id",
                                                  "gate_version", "input_sha256") if getattr(args, k)}
            ev = revoke_impact(Path(args.ledger), Path(args.registry), args.by, args.reason,
                               REPO, args.regression, **crit)
            print(f"已按影响范围撤销 {len(ev['record_ids'])} 条；补回归 {args.regression}")
            return 0
    except (PermissionError, ValueError, OSError) as exc:
        print(f"失败：{exc}")
        return 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
