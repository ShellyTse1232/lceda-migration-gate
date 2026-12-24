#!/usr/bin/env python3
"""构建外部盲测包（自包含、可离线运行、先封存预期再运行）。

    python tools/blind_kit.py build
    python tools/blind_kit.py verify signoff/blind_kit/external-blind-v1.zip

给未读实现的审阅人：解压 zip 到新目录 → 读 START-HERE.md → 改 JSON → seal → run → package。
包内故意不含 signoff/adversarial、REDTEAM、作者预期或已有结果，避免锚定。作者构造的红队记录
不能冒充这个外部盲测；收回的 submission 需由负责人人工复核后再并入 P3 记录。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import evidence_pack as pack_mod

KIT_VERSION = "external-blind-v1"
DEFAULT_OUT = REPO / "signoff" / "blind_kit" / f"{KIT_VERSION}.zip"
ZIP_TIME = (1980, 1, 1, 0, 0, 0)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _add(zf: zipfile.ZipFile, name: str, data: bytes) -> None:
    info = zipfile.ZipInfo(name, date_time=ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    info.create_system = 3
    zf.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def _charter_for_reviewer() -> bytes:
    """取下章程作为审阅人依据，但删掉作者已构造的自测形状/结果（第 8 节）。"""
    text = (REPO / "docs" / "SIGNOFF-CHARTER.md").read_text(encoding="utf-8")
    text = re.sub(r"## 8\. P3 当前状态与诚实边界.*?(?=## 9\.)", "", text, flags=re.S)
    text = text.replace("## 9. 半小时复核清单", "## 8. 复核清单（供你构造案例与回传时参考）")
    note = ("> **给外部审阅人：** 这是从项目章程抽出的判定/资格规则；作者已自测的具体攻击形状、"
            "预期和结果已移除，避免给你锚定。你只按规则构造案例，不必猜作者做过什么。\n\n")
    marker = "\n## 1. 两句话与一个固定意见"
    return (text.replace(marker, "\n" + note + marker.lstrip("\n"), 1)).encode("utf-8")


def _collect() -> dict[str, bytes]:
    files: dict[str, bytes] = {}

    def add_root(rel: str, *, optional: bool = False) -> None:
        p = REPO / rel
        if not p.is_file():
            if optional:
                return
            raise FileNotFoundError(rel)
        files[rel] = p.read_bytes()

    def add_tree(rel: str, predicate=None) -> None:
        root = REPO / rel
        if not root.is_dir():
            raise FileNotFoundError(rel)
        for p in sorted(x for x in root.rglob("*") if x.is_file()):
            if predicate and not predicate(p):
                continue
            files[p.relative_to(REPO).as_posix()] = p.read_bytes()

    files["blind_review.py"] = (REPO / "signoff" / "blind_kit_src" / "blind_review.py").read_bytes()
    files["START-HERE.md"] = (REPO / "signoff" / "blind_kit_src" / "START-HERE.md").read_bytes()
    files["CHARTER.md"] = _charter_for_reviewer()
    # runtime: gate + dependencies needed by gate/signoff; include full rule set so no import surprises.
    for name in pack_mod.RULE_NAMES:
        files[f"tools/{name}"] = (REPO / "tools" / name).read_bytes()
    add_tree("devices")
    add_root("signoff/registry.json")
    add_root("signoff/ledger.jsonl")
    for rel in (
        "hardware/epoch20/firmware/1.ioc",
        "hardware/epoch20/firmware/epoch_main.elf",
        "hardware/epoch20/firmware/build-full.json",
        "hardware/epoch20/firmware/build-src/link_f407ve.ld",
        "hardware/epoch20/PROVENANCE.md",
        "hardware/epoch20/COPYING-GPL-3.0.txt",
        "cases/case_j_real_rev2/old_device.json",
        "cases/case_j_real_rev2/new_board.json",
        "cases/case_j_real_rev2/rev2.patch",
        "cases/case_j_real_rev2/netlist-compare.json",
        "signoff/fixtures/epoch20_rev2/constraints.json",
        "signoff/fixtures/epoch20_rev2/README.md",
        "runs/eprj3/EPOCH-20/netlist-local.enet",
        "runs/eprj3/EPOCH-20-rev2/netlist-rev2.enet",
    ):
        add_root(rel)
    # full compile closure used by build-full.json sources
    add_tree("hardware/epoch20/firmware/source-snapshot")
    return files


def build(out_path: Path = DEFAULT_OUT) -> dict:
    files = _collect()
    manifest = {
        "kit_version": KIT_VERSION,
        "schema_version": "lceda-blind-kit/1",
        "rules_digest": pack_mod.rules_digest(pack_mod._rule_hashes(REPO)),
        "entry_point": "blind_review.py",
        "participant_min_cases": 5,
        "participant_min_attacks": 3,
        "participant_min_controls": 1,
        "note": "不含作者 red-team 预期/结果或实现解释；审阅人只读 START-HERE.md 与 CHARTER.md，勿读 tools/ 源码。",
        "files": {name: {"sha256": _sha(data), "bytes": len(data)} for name, data in sorted(files.items())},
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(out_path.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        _add(zf, "KIT-MANIFEST.json", (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        for name in sorted(files):
            _add(zf, name, files[name])
    tmp.replace(out_path)
    return manifest


def verify(path: Path = DEFAULT_OUT) -> dict:
    reasons = []
    with zipfile.ZipFile(path) as zf:
        names = [i.filename for i in zf.infolist()]
        if len(names) != len(set(names)):
            reasons.append("duplicate_member")
        for n in names:
            p = PurePosixPath(n)
            if p.is_absolute() or ".." in p.parts or "\\" in n:
                reasons.append(f"bad_path:{n}")
        try:
            m = json.loads(zf.read("KIT-MANIFEST.json").decode("utf-8"))
        except Exception as exc:
            return {"ok": False, "reasons": [f"manifest_unreadable:{exc}"], "files": len(names)}
        files = m.get("files") or {}
        present = set(names) - {"KIT-MANIFEST.json"}
        if present != set(files):
            for n in sorted(set(files) - present):
                reasons.append(f"missing:{n}")
            for n in sorted(present - set(files)):
                reasons.append(f"unlisted:{n}")
        for n in sorted(present & set(files)):
            data = zf.read(n)
            ent = files[n]
            if len(data) != ent.get("bytes") or _sha(data) != ent.get("sha256"):
                reasons.append(f"hash_mismatch:{n}")
        forbidden = [n for n in names if any(x in n.lower() for x in
                     ("adversarial", "redteam", "expected.json", "evidence_pack"))]
        # evidence_pack.py is runtime code, not an author's blind result; only forbid result/seed files.
        forbidden = [n for n in forbidden if not n.startswith("tools/")]
        if forbidden:
            reasons.append("contains_author_redteam_material:" + ",".join(forbidden))
        if not all(x in present for x in ("START-HERE.md", "CHARTER.md", "blind_review.py")):
            reasons.append("missing_entry_files")
        if "## 8. P3 当前状态" in zf.read("CHARTER.md").decode("utf-8"):
            reasons.append("charter_contains_seeded_result")
        if "seeds" in zf.read("CHARTER.md").decode("utf-8").lower():
            reasons.append("charter_mentions_seeds")
    return {"ok": not reasons, "reasons": reasons, "kit_version": m.get("kit_version"),
            "files": len(files), "archive_sha256": _sha(Path(path).read_bytes()),
            "bytes": Path(path).stat().st_size}


def verify_submission(submission_path: Path, kit_path: Path = DEFAULT_OUT) -> dict:
    """把回传包叠到全新解压的盲测包上，独立重跑并核对逐案结果。

    这不是额外内容生成器：它只验证参与人的密封/结果没有被改过。最终是否算外部盲测
    仍需负责人看参与人是否先前没读过实现、案例是否有意思，不能由脚本代替。
    """
    submission_path = Path(submission_path).resolve()
    issues: list[str] = []
    with tempfile.TemporaryDirectory(prefix="lceda-blind-submit-") as td:
        root = Path(td)
        with zipfile.ZipFile(kit_path) as zf:
            zf.extractall(root)
        allowed = {"SUBMISSION.json", "SEALED.json", "RESULTS.json"}
        with zipfile.ZipFile(submission_path) as zf:
            names = zf.namelist()
            if len(names) != len(set(names)):
                issues.append("submission_duplicate_member")
            for n in names:
                p = PurePosixPath(n)
                if p.is_absolute() or ".." in p.parts or "\\" in n:
                    issues.append(f"submission_bad_path:{n}")
            if not {"SUBMISSION.json", "SEALED.json", "RESULTS.json"} <= set(names):
                issues.append("submission_missing_required_files")
                return {"ok": False, "issues": issues}
            for n in names:
                if n in allowed or (n.startswith("blind_cases/") and "/" in n[len("blind_cases/"):]):
                    dest = root.joinpath(*PurePosixPath(n).parts)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(n))
                else:
                    issues.append(f"submission_unlisted_path:{n}")
        sub = json.loads((root / "SUBMISSION.json").read_text(encoding="utf-8"))
        kit_meta = json.loads((root / "KIT-MANIFEST.json").read_text(encoding="utf-8"))
        if sub.get("kit_version") != kit_meta.get("kit_version"):
            issues.append("kit_version_mismatch")
        if sub.get("kit_rules_digest") != kit_meta.get("rules_digest"):
            issues.append("kit_rules_digest_mismatch")
        if sub.get("sealed_sha256") != _sha((root / "SEALED.json").read_bytes()):
            issues.append("sealed_sha_mismatch")
        if sub.get("results_sha256") != _sha((root / "RESULTS.json").read_bytes()):
            issues.append("results_sha_mismatch")
        sealed = json.loads((root / "SEALED.json").read_text(encoding="utf-8"))
        predictions = [c.get("prediction") or {} for c in (sealed.get("cases") or {}).values()]
        attacks = sum(1 for p in predictions if p.get("expected_eligible") is False)
        controls = sum(1 for p in predictions if p.get("expected_eligible") is True)
        if len(predictions) < 5 or attacks < 3 or controls < 1:
            issues.append(f"insufficient_cases:{len(predictions)}/{attacks}/{controls}")
        submitted = json.loads((root / "RESULTS.json").read_text(encoding="utf-8"))
        before = _sha((root / "RESULTS.json").read_bytes())
        rp = subprocess.run([sys.executable, str(root / "blind_review.py"), "run"],
                            cwd=str(root), capture_output=True, text=True, encoding="utf-8",
                            errors="replace", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
        if rp.returncode != 0:
            issues.append("rerun_failed:" + (rp.stdout[-300:] or rp.stderr[-300:]))
        try:
            fresh = json.loads((root / "RESULTS.json").read_text(encoding="utf-8"))
        except Exception as exc:
            fresh = {}
            issues.append(f"rerun_results_unreadable:{exc}")
        def comparable(r):
            return {k: v for k, v in r.items() if k != "run_at"}
        if comparable(submitted) != comparable(fresh):
            issues.append("submitted_results_differ_from_rerun")
        if submitted.get("sealed_digest") != _sha((root / "SEALED.json").read_bytes()):
            issues.append("results_sealed_digest_mismatch")
        return {
            "ok": not issues,
            "issues": issues,
            "kit_version": kit_meta.get("kit_version"),
            "submission_sha256": _sha(submission_path.read_bytes()),
            "before_rerun_results_sha256": before,
            "summary": fresh.get("summary") or submitted.get("summary") or {},
            "case_ids": sorted((sealed.get("cases") or {}).keys()),
            "rerun_matched": comparable(submitted) == comparable(fresh),
        }


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    ap = argparse.ArgumentParser(description="构建/校验外部盲测包")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", default=str(DEFAULT_OUT))
    v = sub.add_parser("verify")
    v.add_argument("path", nargs="?", default=str(DEFAULT_OUT))
    s = sub.add_parser("verify-submission")
    s.add_argument("submission")
    s.add_argument("--kit", default=str(DEFAULT_OUT))
    args = ap.parse_args(argv)
    if args.cmd == "build":
        m = build(Path(args.out))
        v = verify(Path(args.out))
        print(f"已写盲测包 {args.out}（{v['bytes']} B，{v['files']} 文件）")
        print("归档 SHA-256：" + v["archive_sha256"])
        print("规则摘要：" + m["rules_digest"])
        print("校验：" + ("通过" if v["ok"] else "失败：" + "；".join(v["reasons"])))
        return 0 if v["ok"] else 1
    if args.cmd == "verify-submission":
        v = verify_submission(Path(args.submission), Path(args.kit))
        print(f"回传包复核：{'通过（机械检查，仍需负责人判断盲测是否成立）' if v['ok'] else '失败'}")
        print("提交包 SHA-256：" + v.get("submission_sha256", ""))
        print("案例：" + "、".join(v.get("case_ids") or []))
        print("结果摘要：" + json.dumps(v.get("summary") or {}, ensure_ascii=False))
        for x in v.get("issues") or []:
            print("  - " + x)
        return 0 if v["ok"] else 1
    v = verify(Path(args.path))
    print(f"盲测包校验：{'通过' if v['ok'] else '失败'}；文件 {v['files']}；字节 {v['bytes']}")
    print("归档 SHA-256：" + v["archive_sha256"])
    for r in v["reasons"]:
        print("  - " + r)
    return 0 if v["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
