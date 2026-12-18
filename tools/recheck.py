#!/usr/bin/env python3
"""recheck —— 改声明之后复验，并证明「只改了声明」。

为什么需要它：门禁判 FAIL 之后，工程上要么改固件、要么改声明。改完再跑一次是常识，
但「结论变了」和「只改了该改的那一处」是两件事。这个工具把两件事都写进对账表：

  1. 两侧输入的指纹：按角色（约束 / 旧板 / 新板 / ELF / 固件 / 器件）各算 sha256；
  2. 先列出哪些角色变了——不是只有约束变时，明确标注「不止声明变了」；
  3. 两侧各跑一次 `gate.py`，逐环节列出判决变化与总判决变化。

不做的事：不改固件、不改工程、不生成修复代码。修复建议仍由 `tools/migrate.py` 出，
本工具只负责「改完能证明只改了声明」。

用法：
    python tools/recheck.py --before case_h_fw_can_mismatch --after case_g_real_hold
    python tools/recheck.py --all            # 跑内置五对，写 cases/RECHECK.md
    python tools/recheck.py --all --out /tmp/recheck.md
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate as gate_mod

REPO = Path(__file__).resolve().parent.parent
CASES = REPO / "cases"

#: 内置配对：同一条真实迁移链上的「改前 / 改后」。
PAIRS = [
    ("case_h_fw_can_mismatch", "case_g_real_hold", "CAN 目标 500 kbps → 1 Mbps"),
    ("case_j_real_rev2", "case_k_real_rev2_declared", "补 4 处 rev2 网络对调声明"),
    ("case_l_sample_point", "case_g_real_hold", "去掉采样点目标 87.5%"),
    ("case_y_sample_edge", "case_q_sample_point_ok", "采样点目标 88.5% → 87.5%"),
    ("case_ac_partial_declare", "case_k_real_rev2_declared", "只声明 2 根 → 补齐 4 根"),
]

ROLES = ("constraints", "old", "new", "elf", "firmware", "device")


def load_case(case_id: str) -> dict:
    case_dir = CASES / case_id
    spec_path = case_dir / "case.json"
    if not spec_path.is_file():
        raise FileNotFoundError(f"没有案例：{case_dir}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    def resolve(key):
        rel = spec.get(key)
        return (case_dir / rel).resolve() if rel else None

    constraints = resolve("constraints")
    cdata = json.loads(constraints.read_text(encoding="utf-8")) if constraints and constraints.is_file() else {}
    fw_rel = (cdata.get("firmware") or {}).get("pins")
    fw = None
    if fw_rel:
        fw = Path(fw_rel)
        if not fw.is_absolute() and constraints is not None:
            fw = (constraints.parent / fw).resolve()
    return {"id": case_id, "dir": case_dir, "spec": spec,
            "constraints": constraints, "old": resolve("old"), "new": resolve("new"),
            "elf": resolve("elf"), "device": resolve("device"), "firmware": fw}


def _sha(path: Path | None) -> str | None:
    if path is None or not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(case: dict) -> dict:
    """按角色记录 (路径, sha256)。路径不同但内容相同，视为同一份。"""
    out = {}
    for role in ROLES:
        path = case.get(role)
        out[role] = {"path": str(path) if path else None, "sha256": _sha(path)}
    return out


def diff_fingerprints(before: dict, after: dict) -> list[dict]:
    rows = []
    for role in ROLES:
        b, a = before[role], after[role]
        if b["sha256"] is None and a["sha256"] is None:
            continue
        if b["sha256"] == a["sha256"]:
            rows.append({"role": role, "changed": False,
                         "note": "同一份（路径不同）" if b["path"] != a["path"] else "同一份"})
        else:
            rows.append({"role": role, "changed": True,
                         "before": b["sha256"][:12] if b["sha256"] else "（无）",
                         "after": a["sha256"][:12] if a["sha256"] else "（无）"})
    return rows


def _flatten_leaves(obj, prefix: str = ""):
    """把 JSON 展开成 {路径: 叶子值}；数组按下标展开，空数组也保留为叶子。"""
    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{prefix}.{key}" if prefix else str(key)
            yield from _flatten_leaves(value, child)
    elif isinstance(obj, list):
        if not obj:
            yield prefix, []
        for index, value in enumerate(obj):
            yield from _flatten_leaves(value, f"{prefix}[{index}]")
    else:
        yield prefix, obj


def _leaf_text(value) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return text if len(text) <= 90 else text[:87] + "…"


def constraints_diff(before: dict, after: dict) -> list[dict]:
    """constraints.json 的字段级差异：不止看「哪份文件变了」，也看「哪些字段变了」。"""
    bp, ap = before.get("constraints"), after.get("constraints")
    if not bp or not ap or not Path(bp).is_file() or not Path(ap).is_file():
        return []
    try:
        b = dict(_flatten_leaves(json.loads(Path(bp).read_text(encoding="utf-8"))))
        a = dict(_flatten_leaves(json.loads(Path(ap).read_text(encoding="utf-8"))))
    except (OSError, json.JSONDecodeError):
        return []
    rows = []
    for field in sorted(set(b) | set(a)):
        if b.get(field) == a.get(field) and field in b and field in a:
            continue
        rows.append({
            "field": field,
            "before": _leaf_text(b[field]) if field in b else "（无）",
            "after": _leaf_text(a[field]) if field in a else "（无）",
        })
    return rows


def run_gate(case: dict) -> dict:
    return gate_mod.run(case["constraints"], case["old"], case["elf"], case["device"], case["new"])


def _stage_map(report: dict) -> dict:
    return {s["stage"]: ("跳过" if s.get("skipped") else s["verdict"]) for s in report["stages"]}


def compare_reports(before: dict, after: dict) -> list[dict]:
    b, a = _stage_map(before), _stage_map(after)
    rows = []
    for stage in list(b) + [s for s in a if s not in b]:
        vb, va = b.get(stage), a.get(stage)
        if vb == va:
            continue
        rows.append({"stage": stage, "before": vb or "（未执行）", "after": va or "（未执行）"})
    return rows


def render_pair(before: dict, after: dict, label: str) -> str:
    fp_rows = diff_fingerprints(fingerprint(before), fingerprint(after))
    changed = [r["role"] for r in fp_rows if r["changed"]]
    rep_b, rep_a = run_gate(before), run_gate(after)
    stage_rows = compare_reports(rep_b, rep_a)
    only_constraints = changed == ["constraints"]
    field_rows = constraints_diff(before, after)

    L = [f"## {before['id']} → {after['id']}", "",
         f"改动说明（人工写，供阅读；证据是下面的字段级差异）：{label}", ""]
    L.append("| 输入角色 | 是否变化 | 说明 |")
    L.append("| --- | --- | --- |")
    for r in fp_rows:
        note = r.get("note") or f"{r['before']}… → {r['after']}…"
        L.append(f"| {r['role']} | {'变了' if r['changed'] else '没变'} | {note} |")
    L.append("")
    if only_constraints:
        L.append("只改了这一份输入：`constraints.json`；板级事实、固件、ELF、器件文件都是同一份。")
    elif changed:
        L.append(f"**注意：不止声明变了**（变了：{', '.join(changed)}），"
                 "结论不能当成「只改了说明」。")
    L.append("")
    if field_rows:
        L.append(f"### 约束字段级差异（自动计算，共 {len(field_rows)} 处）")
        L.append("")
        L.append("| 字段 | 改前 | 改后 |")
        L.append("| --- | --- | --- |")
        for row in field_rows:
            L.append(f"| `{row['field']}` | {row['before']} | {row['after']} |")
        L.append("")
    else:
        L.append("约束文件没有可比较的字段级差异。")
        L.append("")
    L.append(f"总判决：`{rep_b['verdict']}` → `{rep_a['verdict']}`")
    L.append("")
    if stage_rows:
        L.append("| 环节 | 改前 | 改后 |")
        L.append("| --- | --- | --- |")
        for row in stage_rows:
            L.append(f"| {row['stage']} | {row['before']} | {row['after']} |")
    else:
        L.append("逐环节判决没有变化。")
    L.append("")
    if rep_a.get("migration"):
        mig = rep_a["migration"]
        L.append(f"迁移结论（改后）：`{mig['verdict']}` — {mig['reason']}")
        L.append("")
    return "\n".join(L)


def render_all(pairs: list[tuple[str, str, str]]) -> str:
    bt = chr(96)
    L = ["# 复验对账", "",
         "由 " + bt * 3 + "python tools/recheck.py --all" + bt * 3 + " 生成，不要手改。", "",
         "每条对账回答两件事：**只改了声明吗**（按角色比对输入指纹），"
         "**判决怎么变**（两侧各跑一次门禁）。", ""]
    for before_id, after_id, label in pairs:
        L.append(render_pair(load_case(before_id), load_case(after_id), label))
        L.append("---")
        L.append("")
    L += ["## 边界", "",
          "- 对账只比较本仓库里的案例输入；真实工程改版还要先重新导出网表（`tools/enet_facts.py`）。",
          "- 指纹相同不代表导出时间相同：时间与来源写在 `_provenance` / `old_source` 里，这里只比内容。",
          "- 字段级差异是按 JSON 路径自动展开的；它说明声明改了什么，不判断「该改固件还是改约束」。",
          "- 本工具不改任何文件；修复动作由人执行，或由 `tools/migrate.py` 出方案。", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="复验对账：只改了声明吗，判决怎么变")
    ap.add_argument("--before", help="改前的案例 id")
    ap.add_argument("--after", help="改后的案例 id")
    ap.add_argument("--label", default="手动指定的一对", help="改动说明")
    ap.add_argument("--all", action="store_true", help="跑内置五对并写 cases/RECHECK.md")
    ap.add_argument("--out", default=None, help="输出路径；--all 默认 cases/RECHECK.md")
    args = ap.parse_args(argv)

    try:
        if args.all:
            text = render_all(PAIRS)
            out = Path(args.out) if args.out else (CASES / "RECHECK.md")
            out.write_text(text, encoding="utf-8", newline="\n")
            print(text)
            print(f"已写入 {out}")
            return 0
        if not args.before or not args.after:
            ap.error("要么 --all，要么同时给 --before 与 --after")
        text = render_pair(load_case(args.before), load_case(args.after), args.label)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8", newline="\n")
            print(f"已写入 {args.out}")
        else:
            print(text)
        return 0
    except FileNotFoundError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
