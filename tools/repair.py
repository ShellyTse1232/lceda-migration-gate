#!/usr/bin/env python3
"""repair —— 把 FAIL 修到 PASS，并证明「只改了该改的那几行」。

为什么需要它：门禁只说不。工程上真正要的是三件事——改哪里、改完还能不能过、
以及「只改了那里」能不能被证明。这个工具在**临时副本**上执行修复计划，再跑一次门禁：

  * 改前 / 改后的总判决与逐环节判决；
  * 被改的输入与逐行变化（固件按行 diff，约束按 JSON 字段 diff）；
  * 不能自动修的项进 `human_eco`：体积超限、引脚冲突这类要改代码或改板的，
    不硬凑一个「修好了」。

两条纪律：
  1. 只改临时副本，仓库里的案例文件只读（跑完删临时目录）；
  2. 修不了的写进 human_eco，并写清为什么不是工具能修的。

修复计划是代码，不是魔法：每个计划写清「为什么这样改」，改的是真实产物
（CubeMX `.ioc` 或约束文件），不是把门禁调松。

用法：
    python tools/repair.py --all            # 跑全部计划，写 cases/REPAIR.md
    python tools/repair.py --list           # 列出计划
    python tools/repair.py --case case_l_sample_point   # 只跑某个案例的计划
"""

from __future__ import annotations

import argparse
import copy
import difflib
import json
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate as gate_mod

REPO = Path(__file__).resolve().parent.parent
CASES = REPO / "cases"


# ---------------------------------------------------------------- 现场

@dataclass
class FixCtx:
    case_id: str
    case_dir: Path
    tmp: Path
    constraints_original: dict
    constraints: dict
    constraints_path: Path
    firmware_original: str | None
    firmware: str | None
    firmware_path: Path | None
    old: Path | None
    new: Path | None
    elf: Path | None
    device: Path


def load_ctx(case_id: str, tmp_root: Path) -> FixCtx:
    case_dir = CASES / case_id
    spec_path = case_dir / "case.json"
    if not spec_path.is_file():
        raise FileNotFoundError(f"没有案例：{case_dir}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    def resolve(key):
        rel = spec.get(key)
        return (case_dir / rel).resolve() if rel else None

    cpath = resolve("constraints")
    if cpath is None or not cpath.is_file():
        raise FileNotFoundError(f"{case_id} 没有 constraints.json")
    constraints = json.loads(cpath.read_text(encoding="utf-8"))
    constraints_original = copy.deepcopy(constraints)

    # 固件也复制一份：修复可能改它；不改时副本与原件逐字节相同，diff 为空。
    fw_path = None
    fw_text = None
    fw_orig = None
    rel = (constraints.get("firmware") or {}).get("pins")
    if rel:
        src = Path(rel)
        if not src.is_absolute():
            src = (cpath.parent / src).resolve()
        if src.is_file():
            tmp = tmp_root / case_id
            tmp.mkdir(parents=True, exist_ok=True)
            fw_path = tmp / ("fw" + src.suffix)
            shutil.copyfile(src, fw_path)
            fw_text = fw_path.read_text(encoding="utf-8", errors="replace")
            fw_orig = fw_text
            constraints["firmware"]["pins"] = str(fw_path)
            # 副本路径在两个版本里写同一个值，免得「路径被改写」被当成修复内容。
            constraints_original.setdefault("firmware", {})["pins"] = str(fw_path)

    tmp = tmp_root / case_id
    tmp.mkdir(parents=True, exist_ok=True)
    constraints_path = tmp / "constraints.json"
    constraints_path.write_text(json.dumps(constraints, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8", newline="\n")
    device = resolve("device") or (REPO / "devices" / "stm32f407vgt6.json")
    return FixCtx(case_id=case_id, case_dir=case_dir, tmp=tmp,
                  constraints_original=constraints_original, constraints=constraints,
                  constraints_path=constraints_path,
                  firmware_original=fw_orig, firmware=fw_text, firmware_path=fw_path,
                  old=resolve("old"), new=resolve("new"), elf=resolve("elf"), device=device)


def save_constraints(ctx: FixCtx) -> None:
    ctx.constraints_path.write_text(json.dumps(ctx.constraints, ensure_ascii=False, indent=2) + "\n",
                                    encoding="utf-8", newline="\n")


def save_firmware(ctx: FixCtx) -> None:
    if ctx.firmware_path is None:
        raise RuntimeError(f"{ctx.case_id} 没有固件文件，不能改固件")
    ctx.firmware_path.write_text(ctx.firmware, encoding="utf-8", newline="\n")


def unknown_find(ctx: FixCtx, old: str, new: str) -> None:
    """find/replace 必须命中且唯一，否则宁可报错也不猜。"""
    count = ctx.firmware.count(old)
    if count != 1:
        raise ValueError(f"{ctx.case_id}：固件里 {old!r} 出现 {count} 次（要求恰好 1 次）")
    ctx.firmware = ctx.firmware.replace(old, new)


# ---------------------------------------------------------------- 计划

@dataclass
class Plan:
    id: str
    case: str
    why: str
    apply: object


def plan_fw_can_sample(ctx: FixCtx) -> None:
    """案例 L：固件 CAN1 采样点 57.14% → 85.71%（BS1/BS2 3/3 → 5/1）。"""
    unknown_find(ctx, "CAN1.BS1=CAN_BS1_3TQ", "CAN1.BS1=CAN_BS1_5TQ")
    unknown_find(ctx, "CAN1.BS2=CAN_BS2_3TQ", "CAN1.BS2=CAN_BS2_1TQ")
    save_firmware(ctx)


def plan_fw_can_baud(ctx: FixCtx) -> None:
    """案例 H：固件 CAN1 预分频 6 → 12，把 1 Mbps 改成约束要的 500 kbps。"""
    unknown_find(ctx, "CAN1.Prescaler=\\ 6", "CAN1.Prescaler=\\ 12")
    # .ioc 里还写着按旧参数算出来的波特率；不改它，门禁会判「.ioc 自相矛盾」。
    unknown_find(ctx, "CAN1.CalculateBaudRate=1000000", "CAN1.CalculateBaudRate=500000")
    save_firmware(ctx)


def plan_fw_hse(ctx: FixCtx) -> None:
    """案例 M：固件按 8 MHz 写，板载 25 MHz——固件改 HSE/PLLM，声明同步改成 25 MHz。"""
    unknown_find(ctx, "RCC.HSE_VALUE=8000000", "RCC.HSE_VALUE=25000000")
    unknown_find(ctx, "RCC.PLLM=8", "RCC.PLLM=25")
    save_firmware(ctx)
    ctx.constraints["clock_requirements"]["hse_hz"] = 25000000
    ctx.constraints["clock_requirements"]["pll"]["m"] = 25
    ctx.constraints["note"] = (ctx.constraints.get("note") or "") + "（修复：HSE/PLLM 与板载 25MHz 对齐）"
    save_constraints(ctx)


def plan_declare_rev2(ctx: FixCtx) -> None:
    """案例 J：rev2 两路 CAN 收发器对调——补 4 处声明，改 2 处 board_net。"""
    mapping = ctx.constraints.get("pins_mapping") or []
    for item in mapping:
        if item.get("target_pin") == "PD1":
            item["board_net"] = "CAN_2_TX"
            item["change_kind"] = "net_swap"
            item["note"] = "rev2：PD1 改接第二路收发器（CAN_2_TX），引脚不变。"
        elif item.get("target_pin") == "PD0":
            item["board_net"] = "CAN_2_RX"
            item["change_kind"] = "net_swap"
            item["note"] = "rev2：PD0 改接第二路收发器（CAN_2_RX），引脚不变。"
    for signal, pin, net in (("CAN2_RX", "PB12", "CAN_1_RX"), ("CAN2_TX", "PB6", "CAN_1_TX")):
        if not any(x.get("target_pin") == pin for x in mapping):
            mapping.append({"signal": signal, "peripheral": "CAN2", "target_pin": pin,
                            "board_net": net, "change_kind": "net_swap",
                            "note": f"rev2：{pin} 改接第一路收发器（{net}），引脚不变。"})
    ctx.constraints["pins_mapping"] = mapping
    save_constraints(ctx)


def plan_sample_target(ctx: FixCtx) -> None:
    """案例 Y：约束把采样点目标写到 88.5%，固件 85.71% 差 2.79 个百分点；改回 87.5%。"""
    can = (ctx.constraints.get("clock_requirements") or {}).get("can_bit_timing")
    if not isinstance(can, dict) or can.get("sample_point_pct") is None:
        raise ValueError(f"{ctx.case_id}：约束里没有 can_bit_timing.sample_point_pct")
    current = can.get("sample_point_pct")
    if current != 88.5:
        raise ValueError(f"{ctx.case_id}：采样点目标写的是 {current!r}，不是预期的 88.5")
    can["sample_point_pct"] = 87.5
    save_constraints(ctx)


def plan_board_net(ctx: FixCtx) -> None:
    """案例 U：rev2 的 PD1 实际接 CAN_2_TX，约束却写回旧网络 CAN_1_TX。"""
    mapping = ctx.constraints.get("pins_mapping") or []
    hits = [item for item in mapping if item.get("signal") == "CAN1_TX"]
    if len(hits) != 1:
        raise ValueError(f"{ctx.case_id}：pins_mapping 里 CAN1_TX 有 {len(hits)} 条（要求恰好 1 条）")
    item = hits[0]
    current = (item.get("board_net") or "").strip()
    if current != "CAN_1_TX":
        raise ValueError(f"{ctx.case_id}：CAN1_TX.board_net 是 {current!r}，不是预期的 CAN_1_TX")
    item["board_net"] = "CAN_2_TX"
    save_constraints(ctx)


PLANS: list[Plan] = [
    Plan("fw-can-sample", "case_l_sample_point",
         "真固件采样点 57.14% 低于项目目标 87.5%：把 CAN1 的 BS1/BS2 从 3/3 改成 5/1，"
         "同一预分频下采样点变 85.71%", plan_fw_can_sample),
    Plan("fw-can-baud", "case_h_fw_can_mismatch",
         "约束要 500 kbps、固件是 1 Mbps：把 CAN1 预分频 6 改成 12", plan_fw_can_baud),
    Plan("fw-hse-25m", "case_m_crystal_mismatch",
         "约束与固件都按 8 MHz 写、板载是 25 MHz：固件 HSE/PLLM 改成 25，声明同步", plan_fw_hse),
    Plan("declare-rev2", "case_j_real_rev2",
         "真实 rev2 的两路 CAN 收发器对调：补 CAN2 的两条，改 CAN1 的两条 board_net",
         plan_declare_rev2),
    Plan("sample-target", "case_y_sample_edge",
         "约束把采样点目标写成 88.5%，固件 85.71% 差 2.79 个百分点；改回 87.5% 后落入 ±2.5 容差",
         plan_sample_target),
    Plan("board-net", "case_u_declared_net_wrong",
         "rev2 的 PD1 实际接 CAN_2_TX，约束却写回旧网络 CAN_1_TX：把 board_net 改正",
         plan_board_net),
]

#: 明确不自动修的：要改代码或改板，属于设计决定。
HUMAN_ECO = [
    {"case": "case_c_size", "why": "94,140 B 的固件放进 64 KB 预算——要删功能或换片，不是改声明能解决的"},
    {"case": "case_f_pin_conflict", "why": "CAN1_RX 想放 PB8，但板上 PB8 是 I2C1_SCL——要么改板、要么换脚"},
]


# ---------------------------------------------------------------- 执行与对账

def _stage_map(report: dict) -> dict:
    return {s["stage"]: ("跳过" if s.get("skipped") else s["verdict"]) for s in report["stages"]}


def _json_changes(a, b, path="") -> list[str]:
    """只报变化，不打印整份 JSON。"""
    out: list[str] = []
    if type(a) is not type(b):
        return [f"{path or '<root>'}: {type(a).__name__} → {type(b).__name__}"]
    if isinstance(a, dict):
        for key in sorted(set(a) | set(b)):
            sub = f"{path}.{key}" if path else key
            if key not in a:
                out.append(f"{sub}: （新增）")
            elif key not in b:
                out.append(f"{sub}: （删除）")
            else:
                out.extend(_json_changes(a[key], b[key], sub))
    elif isinstance(a, list):
        for i in range(max(len(a), len(b))):
            sub = f"{path}[{i}]"
            if i >= len(a):
                out.append(f"{sub}: （新增）{json.dumps(b[i], ensure_ascii=False)[:80]}")
            elif i >= len(b):
                out.append(f"{sub}: （删除）")
            else:
                out.extend(_json_changes(a[i], b[i], sub))
    elif a != b:
        out.append(f"{path}: {a!r} → {b!r}")
    return out[:40]


def _text_diff(before: str, after: str, limit: int = 16) -> list[str]:
    diff = list(difflib.unified_diff(before.splitlines(), after.splitlines(),
                                     fromfile="改前", tofile="改后", lineterm="", n=1))
    return diff[:limit] + (["…"] if len(diff) > limit else [])


def run_plan(plan: Plan, tmp_root: Path) -> dict:
    ctx = load_ctx(plan.case, tmp_root)
    before = gate_mod.run(ctx.constraints_path, ctx.old, ctx.elf, ctx.device, ctx.new)
    row = {"id": plan.id, "case": plan.case, "why": plan.why,
           "before": before["verdict"], "after": None, "error": None,
           "stages": [], "constraints_changes": [], "firmware_diff": [],
           "touched": []}
    try:
        plan.apply(ctx)
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {exc}"
        return row

    after = gate_mod.run(ctx.constraints_path, ctx.old, ctx.elf, ctx.device, ctx.new)
    row["after"] = after["verdict"]
    b, a = _stage_map(before), _stage_map(after)
    for stage in list(b) + [s for s in a if s not in b]:
        if b.get(stage) != a.get(stage):
            row["stages"].append({"stage": stage, "before": b.get(stage), "after": a.get(stage)})

    if ctx.constraints != ctx.constraints_original:
        row["touched"].append("constraints.json")
        row["constraints_changes"] = _json_changes(ctx.constraints_original, ctx.constraints)
    if ctx.firmware is not None and ctx.firmware != ctx.firmware_original:
        row["touched"].append(ctx.firmware_path.name)
        row["firmware_diff"] = _text_diff(ctx.firmware_original, ctx.firmware)
    return row


def render(rows: list[dict]) -> str:
    bt = chr(96)
    ok = [r for r in rows if r["after"] == "PASS" and not r["error"]]
    L = ["# 修复复验表", "",
         "由 " + bt * 3 + "python tools/repair.py --all" + bt * 3 + " 生成，不要手改。", "",
         "每行回答三件事：**改哪里**（哪些输入）、**改完能不能过**（判决）、"
         "**只改了那里吗**（逐行 / 逐字段差异）。", "",
         f"自动修复 {len(ok)}/{len(rows)} 项到达 PASS；不能自动修的 {len(HUMAN_ECO)} 项见文末。", "",
         "| # | 修复 | 案例 | 改前 | 改后 | 改了哪个输入 |",
         "| --- | --- | --- | --- | --- | --- |"]
    for i, r in enumerate(rows, 1):
        L.append(f"| {i} | {r['id']} | {r['case']} | {r['before']} | "
                 f"{r['after'] or '—'} | {', '.join(r['touched']) or '—'} |")
    L.append("")

    L += ["## 逐项", ""]
    for r in rows:
        L.append(f"### {r['id']} · {r['case']}")
        L.append("")
        L.append(f"为什么：{r['why']}")
        L.append("")
        if r["error"]:
            L.append(f"**修复失败**：{r['error']}")
            L.append("")
            continue
        L.append(f"判决：`{r['before']}` → `{r['after']}`")
        L.append("")
        if r["stages"]:
            L.append("| 环节 | 改前 | 改后 |")
            L.append("| --- | --- | --- |")
            for s in r["stages"]:
                L.append(f"| {s['stage']} | {s['before']} | {s['after']} |")
            L.append("")
        if r["firmware_diff"]:
            L += ["固件差异：", "", bt * 3 + "diff", *r["firmware_diff"], bt * 3, ""]
        if r["constraints_changes"]:
            L += ["约束差异：", ""]
            L += [f"- {x}" for x in r["constraints_changes"]]
            L.append("")

    L += ["## 不能自动修的（human_eco）", "",
          "| 案例 | 为什么不是工具能修的 |", "| --- | --- |"]
    for item in HUMAN_ECO:
        L.append(f"| {item['case']} | {item['why']} |")
    L += ["", "## 边界", "",
          "- 修复计划改的是真实产物（CubeMX `.ioc`、约束文件），不是把门禁调松：",
          "  每项都跑同一套 `gate.py`，判决变化与差异一起给出。",
          "- 只改临时副本；仓库里的案例文件是只读的。",
          "- 计划是代码不是魔法：新增一类缺陷，要么加一条计划，要么写进 human_eco。", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="修复复验：在副本上修，再跑门禁，证明只改了该改的")
    ap.add_argument("--all", action="store_true", help="跑全部计划并写 cases/REPAIR.md")
    ap.add_argument("--case", default=None, help="只跑某个案例的计划")
    ap.add_argument("--list", action="store_true", help="列出计划")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args(argv)

    if args.list:
        for p in PLANS:
            print(f"{p.id:<16} {p.case:<28} {p.why}")
        for item in HUMAN_ECO:
            print(f"{'human-eco':<16} {item['case']:<28} {item['why']}")
        return 0

    plans = [p for p in PLANS if not args.case or p.case == args.case]
    if not plans:
        print(f"没有匹配的修复计划：{args.case}", file=sys.stderr)
        return 2

    tmp_root = Path(tempfile.mkdtemp(prefix="gate-repair-"))
    try:
        rows = [run_plan(p, tmp_root) for p in plans]
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    if args.json:
        print(json.dumps({"rows": rows, "human_eco": HUMAN_ECO}, ensure_ascii=False, indent=2))
    else:
        print(render(rows))
        if args.all:
            (CASES / "REPAIR.md").write_text(render(rows), encoding="utf-8", newline="\n")
            print(f"已写入 {CASES / 'REPAIR.md'}")

    bad = [r for r in rows if r["error"] or r["after"] != "PASS"]
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
