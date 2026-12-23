#!/usr/bin/env python3
"""可复核证据包：把事实、源码、规则与报告绑成一个确定性 zip。

    python tools/evidence_pack.py build --constraints ... --old ... --new ... \
        --elf ... --device ... --out signoff/evidence_packs/demo.zip
    python tools/evidence_pack.py verify signoff/evidence_packs/demo.zip --replay
    python tools/evidence_pack.py inspect signoff/evidence_packs/demo.zip

包内保存仓库相对镜像（payload/<原仓库相对路径>），不是绝对路径。verify 把 payload
和**当前 checkout 的规则代码**复制到隔离临时目录，重新跑 gate + 签核资格层，比较
语义结果摘要；因此不需要相信上次报告。规则字节、任一输入字节、归档成员或复跑结果
不同都会失败。SHA-256 只证明字节一致，不证明外部来源或批准真实。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import shutil
import subprocess
import sys
import tempfile
import textwrap
import zipfile
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gate as gate_mod
import signoff as signoff_mod

PACK_FORMAT = "lceda-evidence-pack/1"
RULE_NAMES = ["gate.py", "clock_tree.py", "fw_size.py", "fw_pins.py", "pin_check.py",
              "enet_facts.py", "signoff.py", "signoff_ledger.py", "evidence_pack.py"]
ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def canonical_bytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _repo_rel(path: Path, repo: Path = REPO) -> str:
    p = Path(path).resolve()
    try:
        return p.relative_to(repo.resolve()).as_posix()
    except ValueError as exc:
        raise ValueError(f"证据包只接受仓库内文件（先复制进仓库或显式放行）：{p}") from exc


def _load(path: Path) -> dict:
    obj = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError(f"不是 JSON 对象：{path}")
    return obj


def _rule_hashes(repo: Path) -> dict:
    return {f"tools/{name}": sha256_file(repo / "tools" / name) for name in RULE_NAMES}


def rules_digest(files: dict) -> str:
    h = hashlib.sha256()
    for name in sorted(files):
        h.update(name.encode("utf-8"))
        h.update(b"\0")
        h.update(bytes.fromhex(files[name]))
    return h.hexdigest()


def semantic_result(report: dict, qual: dict) -> dict:
    """复跑只比较语义：三态、逐环节、迁移结论、资格原因码与范围；不含临时路径。"""
    q = {k: qual.get(k) for k in (
        "layer", "charter_id", "policy_version", "gate_version", "eligible", "label",
        "reason_codes", "change_types", "observed_hardware_changes", "criteria", "scope",
        "opinion", "approval", "source_levels", "fixture_only", "binding_effect",
        "approval_authenticated", "evidence_limit", "invalid_if",
    )}
    ms = qual.get("manifest_source_set") or {}
    q["manifest_source_set"] = {k: v for k, v in ms.items() if k != "manifest"}
    q["derivation_chain"] = [
        {k: v for k, v in item.items() if k != "raw_enet"}
        for item in qual.get("derivation_chain") or []
    ]
    q["checks"] = [(x.get("id"), x.get("ok")) for x in qual.get("checks") or []]
    stages = [{k: s.get(k) for k in ("stage", "verdict", "skipped", "summary")}
              for s in report.get("stages") or []]
    mig = report.get("migration") or {}
    return {
        "check": {
            "verdict": report.get("verdict"),
            "stages": stages,
            "migration": {k: mig.get(k) for k in ("requested", "verdict")},
            "board_change": report.get("board_change") or [],
        },
        "qualification": q,
    }


def _add(files: dict[str, set], path: Path | None, role: str) -> None:
    if path is None:
        return
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"必填输入不存在（{role}）：{p}")
    files.setdefault(str(p.resolve()), set()).add(role)


def collect_files(constraints_path: Path, old_path: Path | None, new_path: Path | None,
                  elf_path: Path | None, device_path: Path | None,
                  extras: list[Path] | None = None) -> tuple[dict[str, set], dict]:
    files: dict[str, set] = {}
    _add(files, constraints_path, "constraints")
    for p, role in ((old_path, "old_device"), (new_path, "new_board"),
                    (elf_path, "elf"), (device_path, "device")):
        _add(files, p, role)
    constraints = _load(constraints_path)
    dev = _load(device_path) if device_path else {}
    firmware = constraints.get("firmware") or {}
    if firmware.get("pins"):
        fp = Path(firmware["pins"])
        if not fp.is_absolute():
            fp = constraints_path.parent / fp
        _add(files, fp, "firmware_config")
    if firmware.get("clock_source"):
        cp = Path(firmware["clock_source"])
        if not cp.is_absolute():
            cp = constraints_path.parent / cp
        _add(files, cp, "firmware_clock_source")
    manifest_path = gate_mod._resolve_build_path(constraints_path, str((constraints.get("build") or {}).get("manifest") or "")) \
        if (constraints.get("build") or {}).get("manifest") else None
    manifest = {}
    if manifest_path and manifest_path.is_file():
        _add(files, manifest_path, "build_manifest")
        manifest = _load(manifest_path)
        for item in manifest.get("sources") or []:
            if not isinstance(item, dict) or not item.get("path"):
                continue
            p = Path(item["path"])
            if not p.is_absolute():
                p = REPO / p
            _add(files, p, "manifest_source")
        linker = manifest.get("linker")
        if isinstance(linker, dict) and linker.get("path"):
            p = Path(linker["path"])
            if not p.is_absolute():
                p = REPO / p
            _add(files, p, "linker")
        mfw = manifest.get("firmware")
        if isinstance(mfw, dict) and mfw.get("path"):
            p = Path(mfw["path"])
            if not p.is_absolute():
                p = REPO / p
            _add(files, p, "manifest_firmware")
    for key in ("irq_dma", "af_map", "afio_remap"):
        rel = dev.get(key)
        if isinstance(rel, str) and rel:
            _add(files, (REPO / rel) if not Path(rel).is_absolute() else Path(rel), "device_evidence")
    family = ((dev.get("device") or "")[:9]).upper()
    pin_data = gate_mod.PIN_DATA_BY_FAMILY.get(family)
    if pin_data:
        _add(files, pin_data, "pin_capability_data")
    for p, side in ((old_path, "old_device"), (new_path, "new_board")):
        if not p:
            continue
        obj = _load(p)
        rel = ((obj.get("_source") or {}).get("enet"))
        if rel:
            rp = Path(rel)
            if not rp.is_absolute():
                rp = REPO / rp
            _add(files, rp, f"{side}_raw_netlist")
    for p in extras or []:
        _add(files, p, "extra")
    summary = {"constraints": constraints, "device": dev, "manifest": manifest,
               "manifest_path": manifest_path}
    return files, summary


def _derivation(old_path, new_path) -> list[dict]:
    chain = []
    for label, path in (("old_device", old_path), ("new_board", new_path)):
        if not path:
            continue
        obj = _load(path)
        raw, errs = signoff_mod._raw_snapshot(obj, label)
        item = {"side": label, "facts_file": _repo_rel(path),
                "provenance": obj.get("_provenance") or {},
                "source_level": signoff_mod._source_level(obj),
                "checked_errors": [e["code"] for e in errs]}
        if raw:
            rp = Path(raw["raw_enet"])
            try:
                rel = _repo_rel(rp)
            except ValueError:
                rel = str(rp)
            item.update({"raw_netlist": rel, "raw_file_sha256": raw["raw_file_sha256"],
                         "content_sha256": raw["content_sha256"],
                         "facts_derived_by": "tools/enet_facts.py",
                         "derived_fields_match": raw["derived_fields_match"]})
        chain.append(item)
    return chain


def _add_entry(zf: zipfile.ZipFile, name: str, data: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    info.create_system = 3
    zf.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def build_pack(constraints_path: Path, old_path: Path, new_path: Path, elf_path: Path,
               device_path: Path, out_path: Path, extras: list[Path] | None = None) -> dict:
    constraints_path = Path(constraints_path).resolve()
    old_path, new_path = Path(old_path).resolve(), Path(new_path).resolve()
    elf_path, device_path = Path(elf_path).resolve(), Path(device_path).resolve()
    out_path = Path(out_path)
    files, ctx = collect_files(constraints_path, old_path, new_path, elf_path, device_path, extras)
    report = gate_mod.run(constraints_path, old_path, elf_path, device_path, new_path)
    qual = signoff_mod.assess(report)
    qual["check_verdict"] = report["verdict"]
    semantic = semantic_result(report, qual)
    result_digest = sha256_bytes(canonical_bytes(semantic))
    rule_files = _rule_hashes(REPO)
    relfiles = {}
    payload = {}
    for absolute, roles in sorted(files.items()):
        p = Path(absolute)
        rel = _repo_rel(p)
        data = p.read_bytes()
        name = f"payload/{rel}"
        relfiles[name] = {"sha256": sha256_bytes(data), "bytes": len(data),
                          "roles": sorted(roles)}
        payload[name] = data
    run_rel = {
        "constraints": _repo_rel(constraints_path),
        "old": _repo_rel(old_path),
        "new": _repo_rel(new_path),
        "elf": _repo_rel(elf_path),
        "device": _repo_rel(device_path),
    }
    base = {
        "schema_version": PACK_FORMAT,
        "charter_id": signoff_mod.CHARTER_ID,
        "policy_version": signoff_mod.POLICY_VERSION,
        "gate_version": getattr(gate_mod, "GATE_VERSION", "unknown"),
        "rules": {"digest": rules_digest(rule_files), "files": rule_files},
        "source_levels": qual["source_levels"],
        "derivation_chain": _derivation(old_path, new_path),
        "files": relfiles,
        "run": run_rel,
        "replay": {
            "command": "python tools/evidence_pack.py verify <这个 zip> --repo <干净 checkout> --replay",
            "expected_result_digest": result_digest,
            "rule_requirement": "当前 checkout 的 tools 规则文件 SHA-256 必须与本包 rules.files 完全一致",
        },
        "result": semantic,
        "qualification": {
            "eligible": qual["eligible"], "label": qual["label"],
            "reason_codes": qual["reason_codes"], "fixture_only": qual["fixture_only"],
            "change_types": qual["change_types"],
            "opinion": qual["opinion"], "scope": qual["scope"],
        },
        "limits": [
            "SHA-256 仅防误改，不证明外部来源真实；批准记录为自述，未做身份认证",
            "包不替代有名字、有授权的人作出最终放行决定",
            "可签核仅在本包资格范围内成立；规则/输入/解释器之外的运行环境变化不在证书保证内",
        ],
    }
    pack_id = sha256_bytes(canonical_bytes(base))
    manifest = {"pack_id": pack_id, **base}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        _add_entry(zf, "PACK.json", (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        for name in sorted(payload):
            _add_entry(zf, name, payload[name])
    tmp.replace(out_path)
    return manifest


def _safe_members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    out = []
    for info in zf.infolist():
        if info.is_dir():
            continue
        name = info.filename
        p = PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or "\\" in name or not p.parts:
            raise ValueError(f"非法归档路径：{name}")
        out.append(info)
    return out


def _normalize_replay(report: dict, qual: dict) -> dict:
    return semantic_result(report, qual)


def replay_pack(extract_root: Path, manifest: dict, rules_repo: Path = REPO) -> tuple[bool, str, dict | None]:
    """在已解包的镜像目录用隔离拷贝的规则复跑；返回 (match, message, semantic)。"""
    tmp_tools = extract_root / "tools"
    tmp_tools.mkdir(parents=True, exist_ok=True)
    # 用被复核 checkout 的规则；verify 已比较哈希，若不同这里也会给出不同结果。
    for name in RULE_NAMES:
        shutil.copyfile(Path(rules_repo) / "tools" / name, tmp_tools / name)
    driver = extract_root / "_replay_driver.py"
    driver.write_text(textwrap.dedent("""
        import json, pathlib, sys
        root = pathlib.Path(sys.argv[1]).resolve()
        sys.path.insert(0, str(root / "tools"))
        import gate, signoff
        spec = json.loads(sys.argv[2])
        report = gate.run(root / spec["constraints"], root / spec["old"],
                          root / spec["elf"], root / spec["device"], root / spec["new"])
        qual = signoff.assess(report)
        qual["check_verdict"] = report["verdict"]
        print(json.dumps({"report": report, "qualification": qual}, ensure_ascii=False))
    """), encoding="utf-8")
    rp = subprocess.run([sys.executable, str(driver), str(extract_root),
                         json.dumps(manifest["run"], ensure_ascii=True)],
                        cwd=str(extract_root), capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=120,
                        env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    if rp.returncode != 0:
        return False, f"复跑进程失败：{rp.stderr[-600:] or rp.stdout[-600:]}", None
    try:
        data = json.loads(rp.stdout.strip().splitlines()[-1])
        sem = _normalize_replay(data["report"], data["qualification"])
    except Exception as exc:
        return False, f"复跑输出无法解析：{exc}；{rp.stdout[-300:]}", None
    got = sha256_bytes(canonical_bytes(sem))
    want = manifest.get("replay", {}).get("expected_result_digest")
    if got != want:
        return False, f"复跑结果摘要不一致：期望 {str(want)[:12]}…，实际 {got[:12]}…", sem
    return True, "隔离目录复跑 gate + 签核资格层，语义摘要一致", sem


def verify_pack(pack_path: Path, repo: Path = REPO, replay: bool = True) -> dict:
    pack_path = Path(pack_path)
    repo = Path(repo).resolve()
    reasons: list[dict] = []

    def bad(code, msg):
        reasons.append({"code": code, "message": msg})

    try:
        zf = zipfile.ZipFile(pack_path)
    except (OSError, zipfile.BadZipFile) as exc:
        return {"ok": False, "eligible": False, "integrity": False, "rules_ok": False,
                "replay_ok": None, "reasons": [{"code": "archive_unreadable", "message": str(exc)}]}
    with zf:
        names = [i.filename for i in zf.infolist()]
        if len(names) != len(set(names)):
            bad("duplicate_member", "归档有重复成员")
        try:
            members = _safe_members(zf)
            manifest = json.loads(zf.read("PACK.json").decode("utf-8"))
        except Exception as exc:
            bad("manifest_or_path_invalid", str(exc))
            return {"ok": False, "eligible": False, "integrity": False, "rules_ok": False,
                    "replay_ok": None, "reasons": reasons}
        files = manifest.get("files") if isinstance(manifest.get("files"), dict) else {}
        present = {i.filename for i in members if i.filename != "PACK.json"}
        if present != set(files):
            for n in sorted(set(files) - present):
                bad("missing_payload", f"缺少归档成员：{n}")
            for n in sorted(present - set(files)):
                bad("extra_payload", f"未登记/多余归档成员：{n}")
        for info in members:
            if info.filename == "PACK.json" or info.filename not in files:
                continue
            data = zf.read(info)
            ent = files[info.filename]
            if len(data) != ent.get("bytes") or sha256_bytes(data) != ent.get("sha256"):
                bad("payload_hash_mismatch", f"成员字节/长度变了：{info.filename}")
        base = {k: v for k, v in manifest.items() if k != "pack_id"}
        try:
            calc_id = sha256_bytes(canonical_bytes(base))
        except Exception:
            calc_id = ""
        if calc_id != manifest.get("pack_id"):
            bad("pack_id_mismatch", "PACK.json 的 pack_id 与内容不一致")

        # 当前 checkout 的规则版本必须与打包时逐字节一致。
        try:
            now_rules = _rule_hashes(repo)
            want_rules = manifest.get("rules", {}).get("files", {})
            if now_rules != want_rules:
                changed = sorted(set(now_rules) | set(want_rules))
                changed = [n for n in changed if now_rules.get(n) != want_rules.get(n)]
                bad("rules_changed", "规则/门禁文件与打包时不一致：" + "、".join(changed))
            if rules_digest(now_rules) != manifest.get("rules", {}).get("digest"):
                bad("rules_digest_mismatch", "规则集合摘要不一致")
        except OSError as exc:
            bad("rules_unreadable", str(exc))

        replay_ok = None
        replay_msg = "未请求复跑"
        if replay and not any(r["code"].startswith(("archive", "manifest", "duplicate")) for r in reasons):
            try:
                with tempfile.TemporaryDirectory(prefix="lceda-evidence-replay-") as td:
                    root = Path(td)
                    # 只解 payload 的仓库相对镜像到临时根，随后由当前 checkout 的规则代码读取它。
                    for info in members:
                        if not info.filename.startswith("payload/"):
                            continue
                        rel = info.filename[len("payload/"):]
                        dest = root.joinpath(*PurePosixPath(rel).parts)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        dest.write_bytes(zf.read(info))
                    replay_ok, replay_msg, _ = replay_pack(root, manifest, repo)
            except Exception as exc:
                replay_ok, replay_msg = False, f"复跑异常：{exc}"
            if not replay_ok:
                bad("replay_mismatch", replay_msg)

        # 资格判定以包内结果为准；verify 的 ok 只表示完整/规则未变/复跑一致。
        q = manifest.get("qualification") or {}
        eligible = bool(q.get("eligible"))
        if not eligible:
            bad("not_eligible", "打包时的签核资格为不可签核：" + "、".join(q.get("reason_codes") or []))
    ok_integrity = not any(r["code"] in {
        "archive_unreadable", "manifest_or_path_invalid", "duplicate_member",
        "missing_payload", "extra_payload", "payload_hash_mismatch", "pack_id_mismatch"} for r in reasons)
    rules_ok = not any(r["code"] in {"rules_changed", "rules_digest_mismatch", "rules_unreadable"} for r in reasons)
    structural_ok = ok_integrity and rules_ok and (replay_ok is not False)
    return {
        "ok": structural_ok,
        "eligible": eligible,
        "pack_id": manifest.get("pack_id"),
        "archive_sha256": sha256_file(pack_path),
        "integrity": ok_integrity,
        "rules_ok": rules_ok,
        "replay_ok": replay_ok,
        "replay_message": replay_msg,
        "label": q.get("label"),
        "reason_codes": q.get("reason_codes") or [],
        "fixture_only": bool(q.get("fixture_only")),
        "reasons": reasons,
        "manifest": manifest,
    }


def render_inspect(manifest: dict, archive_sha256: str | None = None) -> str:
    q = manifest.get("qualification") or {}
    r = manifest.get("result", {}).get("check", {})
    L = ["=" * 66,
         "  签核包速览（不执行复跑）",
         "=" * 66,
         f"包格式：{manifest.get('schema_version')}   pack_id：{str(manifest.get('pack_id'))[:16]}…",
         f"归档 SHA-256：{archive_sha256 or '（未知）'}",
         f"打包时检查结论：{r.get('verdict', '见 manifest.result')}",
         f"打包时签核资格：{q.get('label', '未知')}",
         f"变更类型：{'、'.join(q.get('change_types') or []) or '未声明'}"]
    if q.get("fixture_only"):
        L.append("范围标记：fixture_only；不得作为真实签核或放行依据。")
    if q.get("reason_codes"):
        L.append("不可签核原因码：" + " · ".join(q["reason_codes"]))
    else:
        L.append("固定意见：" + str(q.get("opinion") or ""))
        for x in (q.get("scope") or {}).get("excluded") or []:
            L.append("  不包括：" + x)
    L.extend(["", "输入与来源（每项都有 SHA-256；只防误改，不证明外部真实性）："])
    for name, ent in sorted((manifest.get("files") or {}).items()):
        L.append(f"  {ent['sha256'][:12]}… {ent['bytes']:>8} B  {name[len('payload/'):]}  [{','.join(ent.get('roles') or [])}]")
    if manifest.get("derivation_chain"):
        L.append("")
        L.append("原始网表派生链：")
        for c in manifest["derivation_chain"]:
            L.append(f"  {c['side']}: {c.get('raw_netlist') or '无原始 .enet（非 project）'} → {c.get('facts_file')}"
                     f"；重新导出一致={c.get('derived_fields_match')}")
    L.extend(["", f"规则：gate {manifest.get('gate_version')}；章程 {manifest.get('charter_id')}；"
                   f"policy {manifest.get('policy_version')}",
              f"规则摘要：{manifest.get('rules', {}).get('digest')}",
              f"报告结果摘要：{manifest.get('replay', {}).get('expected_result_digest')}",
              "", "独立复核：" + str(manifest.get("replay", {}).get("command")),
              "SHA-256 不是外部证明；批准记录是自述；最终放行仍由授权的人签字。"])
    return "\n".join(L)


def main(argv=None) -> int:
    # Windows 控制台常用 GBK，输出含破折号/中文；固定 utf-8 避免 JSON 或符号崩溃。
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    ap = argparse.ArgumentParser(description="可复核签核证据包：build / verify / inspect")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    for flag in ("constraints", "old", "new", "elf", "device", "out"):
        b.add_argument("--" + flag, required=True)
    b.add_argument("--extra", action="append", default=[], help="额外绑定/追溯文件，可多次")
    b.add_argument("--require-eligible", action="store_true")
    v = sub.add_parser("verify")
    v.add_argument("pack")
    v.add_argument("--repo", default=str(REPO))
    v.add_argument("--no-replay", action="store_true")
    v.add_argument("--replay", action="store_true", help="明确要求隔离复跑（默认已启用；保留此开关给复核者）")
    v.add_argument("--json", action="store_true")
    v.add_argument("--require-eligible", action="store_true")
    i = sub.add_parser("inspect")
    i.add_argument("pack")
    i.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "build":
        try:
            manifest = build_pack(Path(args.constraints), Path(args.old), Path(args.new),
                                  Path(args.elf), Path(args.device), Path(args.out),
                                  [Path(x) for x in args.extra])
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"构建证据包失败：{exc}")
            return 1
        q = manifest["qualification"]
        print(f"已写 {args.out}")
        print(f"pack_id: {manifest['pack_id']}")
        print(f"检查结论: {manifest['result']['check']['verdict']}；签核资格: {q['label']}；原因码: {', '.join(q['reason_codes']) or '无'}")
        if args.require_eligible and not q["eligible"]:
            return 1
        return 0

    if args.cmd == "verify":
        res = verify_pack(Path(args.pack), Path(args.repo), replay=not args.no_replay)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"包完整性: {'通过' if res['integrity'] else '失败'}；规则一致: {'通过' if res['rules_ok'] else '失败'}；"
                  f"复跑: {'一致' if res['replay_ok'] else ('未做' if res['replay_ok'] is None else '不一致')}")
            print(f"签核资格: {res.get('label', '未知')}；" +
                  ("仅夹具" if res.get("fixture_only") else "需授权人签字") + "；不是最终放行")
            for r in res.get("reasons") or []:
                print(f"  · [{r['code']}] {r['message']}")
        if not res.get("ok"):
            return 1
        if args.require_eligible and not res.get("eligible"):
            return 1
        return 0

    if args.cmd == "inspect":
        try:
            with zipfile.ZipFile(args.pack) as zf:
                manifest = json.loads(zf.read("PACK.json").decode("utf-8"))
            if args.json:
                print(json.dumps({"archive_sha256": sha256_file(Path(args.pack)), "manifest": manifest},
                                 ensure_ascii=False, indent=2))
            else:
                print(render_inspect(manifest, sha256_file(Path(args.pack))))
            return 0
        except Exception as exc:
            print(f"无法读取签核包：{exc}")
            return 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
