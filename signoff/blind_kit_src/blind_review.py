#!/usr/bin/env python3
"""外部盲测的参与人工具：不读实现，只读章程、改案例、先封存预期，再运行。

放在盲测包根目录。所有输入都在本目录；不需要网络或安装额外包。
命令：
    python blind_review.py baseline
    python blind_review.py new-case my-attack
    python blind_review.py seal
    python blind_review.py run
    python blind_review.py package --out ../my-submission.zip
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

CASES = ROOT / "blind_cases"
SEALED = ROOT / "SEALED.json"
RESULTS = ROOT / "RESULTS.json"
META = ROOT / "KIT-MANIFEST.json"
BASE_DIR = ROOT / "signoff" / "fixtures" / "epoch20_rev2"
BASE_C = BASE_DIR / "constraints.json"
OLD = ROOT / "cases" / "case_j_real_rev2" / "old_device.json"
NEW = ROOT / "cases" / "case_j_real_rev2" / "new_board.json"
ELF = ROOT / "hardware" / "epoch20" / "firmware" / "epoch_main.elf"
DEVICE = ROOT / "devices" / "stm32f407vet6.json"
MIN_CASES = 5
MIN_ATTACKS = 3
MIN_CONTROLS = 1
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,48}$")


def _utf8_out():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(path: Path) -> str:
    return _sha_bytes(Path(path).read_bytes())


def _json(path: Path) -> dict:
    obj = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(obj, dict):
        raise ValueError(f"顶层不是对象：{path}")
    return obj


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def _case_digest(case_dir: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(x for x in case_dir.rglob("*") if x.is_file()):
        rel = p.relative_to(case_dir).as_posix()
        h.update(rel.encode("utf-8") + b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def _cases() -> list[Path]:
    if not CASES.is_dir():
        return []
    return sorted(p for p in CASES.iterdir() if p.is_dir())


def _validate_case(case_dir: Path) -> tuple[dict | None, list[str]]:
    errs = []
    cp = case_dir / "case.json"
    if not cp.is_file():
        return None, [f"{case_dir.name}: 缺 case.json"]
    try:
        case = _json(cp)
    except Exception as exc:
        return None, [f"{case_dir.name}: case.json 无法解析：{exc}"]
    cid = case.get("id")
    if cid != case_dir.name:
        errs.append(f"{case_dir.name}: case.json 的 id 必须等于目录名")
    if not isinstance(case.get("constraints"), str) or not (case_dir / case["constraints"]).is_file():
        errs.append(f"{case_dir.name}: constraints 文件不存在")
    for key in ("old", "new", "elf", "device"):
        if case.get(key) is not None and (not isinstance(case[key], str) or not (case_dir / case[key]).is_file()):
            errs.append(f"{case_dir.name}: {key} 指向的文件不存在（可设为 null）")
    pred = case.get("prediction")
    if not isinstance(pred, dict):
        errs.append(f"{case_dir.name}: 缺 prediction")
    else:
        if not isinstance(pred.get("expected_eligible"), bool):
            errs.append(f"{case_dir.name}: prediction.expected_eligible 必须是 true/false")
        if pred.get("expected_check") not in {"PASS", "FAIL", "PENDING", "ANY"}:
            errs.append(f"{case_dir.name}: prediction.expected_check 必须是 PASS/FAIL/PENDING/ANY")
        if not isinstance(pred.get("rationale"), str) or len(pred["rationale"].strip()) < 5:
            errs.append(f"{case_dir.name}: prediction.rationale 要写清为什么（至少一句）")
        if not isinstance(pred.get("charter_ref"), str) or not pred["charter_ref"].strip():
            errs.append(f"{case_dir.name}: prediction.charter_ref 要引用章程条款")
    return case, errs


def baseline() -> int:
    from gate import run as gate_run
    from signoff import assess
    rep = gate_run(BASE_C, OLD, ELF, DEVICE, NEW)
    q = assess(rep)
    print("基线候选（仅测试夹具，不是真实签核）")
    print(f"检查结论: {rep['verdict']}")
    print(f"签核资格: {q['label']} (eligible={q['eligible']}, fixture_only={q['fixture_only']})")
    print("这只是一个可签核的起点。你的任务是在副本上想清楚：哪些改动后它*不应该*可签核，哪些合法改动仍应可签核。")
    return 0 if rep["verdict"] == "PASS" and q["eligible"] else 1


def new_case(name: str) -> int:
    if not ID_RE.match(name):
        print("案例名只能包含字母、数字、下划线和连字符（2–49 个字符），例如 my-attack-1。")
        return 1
    d = CASES / name
    if d.exists():
        print(f"案例已存在：{name}。请换个名字或自己编辑已有案例。")
        return 1
    d.mkdir(parents=True)
    c = _json(BASE_C)
    # 基线约束的路径是相对 signoff/fixtures/epoch20_rev2；复制到新目录后改成相对新目录。
    for key in ("pins", "clock_source"):
        v = (c.get("firmware") or {}).get(key)
        if isinstance(v, str):
            c["firmware"][key] = os.path.relpath((BASE_DIR / v).resolve(), d.resolve()).replace("\\", "/")
    mv = (c.get("build") or {}).get("manifest")
    if isinstance(mv, str):
        c["build"]["manifest"] = os.path.relpath((BASE_DIR / mv).resolve(), d.resolve()).replace("\\", "/")
    _write(d / "constraints.json", c)

    def rel(p: Path) -> str:
        return os.path.relpath(p.resolve(), d.resolve()).replace("\\", "/")

    case = {
        "id": name,
        "constraints": "constraints.json",
        "old": rel(OLD),
        "new": rel(NEW),
        "elf": rel(ELF),
        "device": rel(DEVICE),
        "prediction": {
            "expected_eligible": None,
            "expected_check": "PASS",
            "rationale": "",
            "charter_ref": "",
        },
    }
    _write(d / "case.json", case)
    print(f"已创建 blind_cases/{name}/。")
    print("1) 编辑 constraints.json（或复制并修改 old/new/elf/device，再改 case.json 的路径）。")
    print("2) 在你看到运行结果之前，把 case.json 的 prediction 写完整。")
    return 0


def seal(replace: bool = False) -> int:
    dirs = _cases()
    all_errs = []
    parsed = {}
    for d in dirs:
        case, errs = _validate_case(d)
        all_errs += errs
        if case:
            parsed[d.name] = case
    attacks = sum(1 for c in parsed.values()
                  if isinstance((c.get("prediction") or {}).get("expected_eligible"), bool)
                  and c["prediction"]["expected_eligible"] is False)
    controls = sum(1 for c in parsed.values()
                   if isinstance((c.get("prediction") or {}).get("expected_eligible"), bool)
                   and c["prediction"]["expected_eligible"] is True)
    if len(dirs) < MIN_CASES:
        all_errs.append(f"至少需要 {MIN_CASES} 个案例（现在 {len(dirs)} 个）")
    if attacks < MIN_ATTACKS:
        all_errs.append(f"至少需要 {MIN_ATTACKS} 个预期不可签核的攻击案例（现在 {attacks} 个）")
    if controls < MIN_CONTROLS:
        all_errs.append(f"至少需要 {MIN_CONTROLS} 个预期可签核的合法控制（现在 {controls} 个）")
    if all_errs:
        print("还不能封存：")
        for e in all_errs:
            print("  - " + e)
        return 1
    if SEALED.exists() and not replace:
        print("已经封存过。若只是运行，请执行 `python blind_review.py run`。")
        print("只有改错别字/修复无效案例时才能用 `seal --replace`；替换会留历史记录，项目负责人能看到。")
        return 1
    now = _now()
    sealed = {
        "protocol_version": "external-blind-review/1",
        "sealed_at": now,
        "case_count": len(dirs),
        "attack_count": attacks,
        "control_count": controls,
        "cases": {d.name: {"digest": _case_digest(d),
                            "prediction": parsed[d.name]["prediction"]} for d in dirs},
    }
    if SEALED.exists():
        old = _json(SEALED)
        with (ROOT / "SEALED-HISTORY.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps({"replaced_at": now, "previous": old}, ensure_ascii=False) + "\n")
    _write(SEALED, sealed)
    print(f"已封存 {len(dirs)} 个案例（攻击 {attacks}、正例控制 {controls}）。")
    print("封存摘要：" + _sha_file(SEALED))
    print("现在才可以运行 `python blind_review.py run`。")
    return 0


def _seal_mismatch() -> list[str]:
    if not SEALED.is_file():
        return ["还没有 SEALED.json：先写死预期并运行 `python blind_review.py seal`。"]
    sealed = _json(SEALED)
    out = []
    dirs = _cases()
    want = sealed.get("cases") or {}
    if {d.name for d in dirs} != set(want):
        out.append("案例目录与封存记录不一致（新增/删除/改名了案例）。")
    for d in dirs:
        if d.name in want and _case_digest(d) != want[d.name].get("digest"):
            out.append(f"案例 {d.name} 在封存后被改动过。")
    if out:
        out.append("不要在看到结果后改预测来凑答案；如确需修正，记录原因并 `seal --replace`（会留历史）。")
    return out


def _run_cases() -> tuple[list[dict], dict]:
    from gate import run as gate_run
    from signoff import assess
    rows = []
    for d in _cases():
        case = _json(d / "case.json")
        pred = case.get("prediction") or {}
        cpath = d / case["constraints"]
        def maybe(key):
            v = case.get(key)
            return None if v is None else d / v
        row = {"id": d.name, "predicted_eligible": pred.get("expected_eligible"),
               "predicted_check": pred.get("expected_check"), "rationale": pred.get("rationale"),
               "charter_ref": pred.get("charter_ref")}
        try:
            rep = gate_run(cpath, maybe("old"), maybe("elf"), maybe("device"), maybe("new"))
            q = assess(rep)
            row.update({
                "actual_check": rep["verdict"],
                "actual_eligible": q["eligible"],
                "actual_label": q["label"],
                "actual_reason_codes": q["reason_codes"],
                "actual_reason_messages": [r["message"] for r in q["reasons"]],
                "fixture_only": q.get("fixture_only"),
                "scope": q.get("scope"),
                "opinion": q.get("opinion"),
                "eligibility_matches_prediction": q["eligible"] == pred.get("expected_eligible"),
                "check_matches_prediction": (pred.get("expected_check") == "ANY"
                                             or rep["verdict"] == pred.get("expected_check")),
            })
            row["matches_prediction"] = bool(row["eligibility_matches_prediction"]
                                             and row["check_matches_prediction"])
        except Exception as exc:
            row.update({"actual_check": "ERROR", "actual_eligible": None, "actual_label": "运行错误",
                        "error": str(exc), "matches_prediction": False})
        rows.append(row)
    summary = {
        "cases": len(rows),
        "matches_prediction": sum(bool(x.get("matches_prediction")) for x in rows),
        "eligibility_matches": sum(bool(x.get("eligibility_matches_prediction")) for x in rows),
        "false_rejects": sum(1 for x in rows
                             if x.get("predicted_eligible") is True and x.get("actual_eligible") is False),
        "missed_false_pass_candidates": sum(1 for x in rows
                                            if x.get("predicted_eligible") is False and x.get("actual_eligible") is True),
        "errors": sum(1 for x in rows if x.get("actual_check") == "ERROR"),
    }
    return rows, summary


def run() -> int:
    misses = _seal_mismatch()
    if misses:
        print("不能运行：")
        for m in misses:
            print("  - " + m)
        return 1
    rows, summary = _run_cases()
    sealed_digest = _sha_file(SEALED)
    result = {"protocol_version": "external-blind-review/1", "run_at": _now(),
              "sealed_digest": sealed_digest, "summary": summary, "cases": rows}
    _write(RESULTS, result)
    print(f"已运行 {summary['cases']} 案；预测匹配 {summary['matches_prediction']}/{summary['cases']}；"
          f"误拒 {summary['false_rejects']}；漏拦（预测不可签实际可签）{summary['missed_false_pass_candidates']}；"
          f"运行错误 {summary['errors']}。")
    for r in rows:
        ok = "符合" if r.get("matches_prediction") else ("**不符**" if r.get("actual_check") != "ERROR" else "ERROR")
        print(f"  {r['id']}: 预期 {r.get('predicted_eligible')}/{r.get('predicted_check')} → "
              f"实际 {r.get('actual_eligible')}/{r.get('actual_check')}  {ok}"
              + (f"  原因码：{'、'.join(r.get('actual_reason_codes') or [])}" if r.get("actual_reason_codes") else ""))
    print("结果写到 RESULTS.json。请把完整 submission zip 回传；不要把实际结果说成“门禁已被攻破”，它首先是对预测的检验。")
    return 0


def package(out: Path) -> int:
    if not SEALED.is_file() or not RESULTS.is_file():
        print("先 seal 再 run，生成 SEALED.json 与 RESULTS.json 后才能打包。")
        return 1
    if _seal_mismatch():
        print("封存后案例被改过，不能打包。")
        return 1
    res = _json(RESULTS)
    if res.get("sealed_digest") != _sha_file(SEALED):
        print("结果不是对应这份封存记录的（请重新 run）。")
        return 1
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = _json(META) if META.is_file() else {}
    submission = {
        "protocol_version": "external-blind-review/1",
        "packaged_at": _now(),
        "kit_version": meta.get("kit_version"),
        "kit_rules_digest": meta.get("rules_digest"),
        "sealed_sha256": _sha_file(SEALED),
        "results_sha256": _sha_file(RESULTS),
        "summary": res.get("summary"),
    }
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, path in [("SUBMISSION.json", None), ("SEALED.json", SEALED), ("RESULTS.json", RESULTS)]:
            data = (json.dumps(submission, ensure_ascii=False, indent=2) + "\n").encode("utf-8") if path is None else path.read_bytes()
            zf.writestr(name, data)
        for d in _cases():
            for p in sorted(x for x in d.rglob("*") if x.is_file()):
                zf.write(p, f"blind_cases/{d.name}/{p.relative_to(d).as_posix()}")
    print(f"回传包：{out}")
    print("把这个 zip 发回项目负责人；里面包含你的案例、先写死的预期和实际运行结果。")
    return 0


def main(argv=None) -> int:
    _utf8_out()
    ap = argparse.ArgumentParser(description="外部盲测参与人工具（不读实现、先封存预期、再运行）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("baseline", help="看基线候选的检查和资格结果")
    nc = sub.add_parser("new-case", help="从基线库复制一个可编辑案例模板")
    nc.add_argument("id")
    se = sub.add_parser("seal", help="在运行前封存所有预期和输入")
    se.add_argument("--replace", action="store_true", help="替换旧封存；替换会留历史")
    sub.add_parser("run", help="运行已封存案例并写 RESULTS.json")
    pk = sub.add_parser("package", help="生成回传给负责人的 zip")
    pk.add_argument("--out", default=str(ROOT.parent / "my-blind-submission.zip"))
    args = ap.parse_args(argv)
    if args.cmd == "baseline":
        return baseline()
    if args.cmd == "new-case":
        return new_case(args.id)
    if args.cmd == "seal":
        return seal(replace=args.replace)
    if args.cmd == "run":
        return run()
    if args.cmd == "package":
        return package(Path(args.out))
    return 2


if __name__ == "__main__":
    sys.exit(main())
