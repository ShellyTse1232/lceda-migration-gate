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
    side: str = ""
    why_not_loosen: str = ""


def plan_fw_can_sample(ctx: FixCtx) -> None:
    """案例 L：固件 CAN1 采样点 57.14% → 85.71%（BS1/BS2 3/3 → 5/1）。"""
    unknown_find(ctx, "CAN1.BS1=CAN_BS1_3TQ", "CAN1.BS1=CAN_BS1_5TQ")
    unknown_find(ctx, "CAN1.BS2=CAN_BS2_3TQ", "CAN1.BS2=CAN_BS2_1TQ")
    save_firmware(ctx)
    # 改后的 fw.ioc 与案例 Q 逐字节相同；门禁要求 ELF 与该固件有构建绑定。
    ctx.elf = (REPO / "cases" / "case_q_sample_point_ok" / "fw.elf").resolve()
    ctx.constraints["build"] = {"manifest": "cases/case_q_sample_point_ok/build.json"}
    save_constraints(ctx)


def plan_fw_can_baud(ctx: FixCtx) -> None:
    """案例 H：固件 CAN1 预分频 6 → 12，把 1 Mbps 改成约束要的 500 kbps。"""
    unknown_find(ctx, "CAN1.Prescaler=\\ 6", "CAN1.Prescaler=\\ 12")
    # .ioc 里还写着按旧参数算出来的波特率；不改它，门禁会判「.ioc 自相矛盾」。
    unknown_find(ctx, "CAN1.CalculateBaudRate=1000000", "CAN1.CalculateBaudRate=500000")
    save_firmware(ctx)
    ctx.elf = (REPO / "cases" / "case_h_fw_can_mismatch" / "repair"
               / "fw-prescaler12.elf").resolve()
    ctx.constraints["build"] = {
        "manifest": "cases/case_h_fw_can_mismatch/repair/build-prescaler12.json"}
    save_constraints(ctx)


def plan_fw_hse(ctx: FixCtx) -> None:
    """案例 M：固件按 8 MHz 写，板载 25 MHz——固件改 HSE/PLLM，声明同步改成 25 MHz。"""
    ctx.firmware = "\n".join(
        line for line in ctx.firmware.splitlines()
        if not (line.startswith("# 派生自") or line.startswith("# 这是合成缺陷件"))
    ) + "\n"
    unknown_find(ctx, "RCC.HSE_VALUE=8000000", "RCC.HSE_VALUE=25000000")
    unknown_find(ctx, "RCC.PLLM=8", "RCC.PLLM=25")
    save_firmware(ctx)
    ctx.constraints["clock_requirements"]["hse_hz"] = 25000000
    ctx.constraints["clock_requirements"]["pll"]["m"] = 25
    ctx.constraints["note"] = (ctx.constraints.get("note") or "") + "（修复：HSE/PLLM 与板载 25MHz 对齐）"
    ctx.elf = (REPO / "hardware" / "epoch20" / "firmware" / "epoch_main.elf").resolve()
    ctx.constraints["build"] = {"manifest": "hardware/epoch20/firmware/build.json"}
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


def plan_old_source_kind(ctx: FixCtx) -> None:
    """案例 V：约束把 project 旧板错标成 synthetic；按 old_device 的实际来源类型改正。"""
    if ctx.old is None or not Path(ctx.old).is_file():
        raise ValueError(f"{ctx.case_id}：没有 old_device.json")
    old = json.loads(Path(ctx.old).read_text(encoding="utf-8"))
    kind = (old.get("_provenance") or {}).get("kind")
    if not kind:
        raise ValueError(f"{ctx.case_id}：old_device 没有 _provenance.kind")
    ctx.constraints.setdefault("old_source", {})["kind"] = kind
    save_constraints(ctx)


def plan_old_source_sha(ctx: FixCtx) -> None:
    """案例 T：约束引用的是上一版快照；对齐到 old_device._provenance.enet_sha256。"""
    if ctx.old is None or not Path(ctx.old).is_file():
        raise ValueError(f"{ctx.case_id}：没有 old_device.json")
    old = json.loads(Path(ctx.old).read_text(encoding="utf-8"))
    sha = (old.get("_provenance") or {}).get("enet_sha256")
    if not sha:
        raise ValueError(f"{ctx.case_id}：old_device 没有 enet_sha256")
    ctx.constraints.setdefault("old_source", {})["enet_sha256"] = sha
    save_constraints(ctx)


def plan_new_source_sha(ctx: FixCtx) -> None:
    """案例 W：new_source 摘要写回旧板；对齐到 new_board._provenance.enet_sha256。"""
    if ctx.new is None or not Path(ctx.new).is_file():
        raise ValueError(f"{ctx.case_id}：没有 new_board.json")
    board = json.loads(Path(ctx.new).read_text(encoding="utf-8"))
    sha = (board.get("_provenance") or {}).get("enet_sha256")
    if not sha:
        raise ValueError(f"{ctx.case_id}：new_board 没有 enet_sha256")
    ctx.constraints.setdefault("new_source", {})["enet_sha256"] = sha
    save_constraints(ctx)


def plan_declare_i(ctx: FixCtx) -> None:
    """案例 I：新板把 PA2/PA3 的 R232 网络对调；补两条声明（不改板级事实）。"""
    mapping = ctx.constraints.setdefault("pins_mapping", [])
    wanted = [
        {"signal": "USART2_TX", "peripheral": "USART2", "target_pin": "PA2",
         "board_net": "U2_R232_RX", "change_kind": "net_swap",
         "note": "rev2：PA2 改接 U2_R232_RX（与旧板 U2_R232_TX 对调）"},
        {"signal": "USART2_RX", "peripheral": "USART2", "target_pin": "PA3",
         "board_net": "U2_R232_TX", "change_kind": "net_swap",
         "note": "rev2：PA3 改接 U2_R232_TX（与旧板 U2_R232_RX 对调）"},
    ]
    present = {x.get("target_pin") for x in mapping}
    for item in wanted:
        if item["target_pin"] not in present:
            mapping.append(item)
    ctx.constraints["pins_mapping"] = mapping
    save_constraints(ctx)


def plan_add_missing_declarations(ctx: FixCtx) -> None:
    """案例 AC：rev2 已经把 PD0/PD1 对调到 CAN_2_*，补齐两条缺失的声明。"""
    mapping = ctx.constraints.setdefault("pins_mapping", [])
    wanted = [
        {"signal": "CAN1_TX", "peripheral": "CAN1", "target_pin": "PD1",
         "board_net": "CAN_2_TX", "change_kind": "net_swap",
         "note": "rev2：PD1 改接 CAN_2_TX，引脚不变"},
        {"signal": "CAN1_RX", "peripheral": "CAN1", "target_pin": "PD0",
         "board_net": "CAN_2_RX", "change_kind": "net_swap",
         "note": "rev2：PD0 改接 CAN_2_RX，引脚不变"},
    ]
    present = {x.get("target_pin") for x in mapping}
    for item in wanted:
        if item["target_pin"] not in present:
            mapping.append(item)
    ctx.constraints["pins_mapping"] = mapping
    save_constraints(ctx)


def plan_revert_clock_n(ctx: FixCtx) -> None:
    """案例 P：把 PLL_N 从合成超频值 360 改回 336（168MHz，器件上限内）。"""
    pll = ((ctx.constraints.get("clock_requirements") or {}).get("pll") or {})
    current = pll.get("n")
    if current != 360:
        raise ValueError(f"{ctx.case_id}：PLL_N 是 {current!r}，不是预期的 360")
    pll["n"] = 336
    save_constraints(ctx)


def plan_drop_unsupported_pin(ctx: FixCtx) -> None:
    """案例 R：PB9 不支持 CAN2_RX；撤销这条强行复用声明，保留原设计。"""
    mapping = ctx.constraints.get("pins_mapping") or []
    kept = [x for x in mapping
            if not (x.get("signal") == "CAN2_RX" and x.get("target_pin") == "PB9")]
    if len(kept) == len(mapping):
        raise ValueError(f"{ctx.case_id}：没有找到 CAN2_RX→PB9 的声明")
    ctx.constraints["pins_mapping"] = kept
    save_constraints(ctx)


PLANS: list[Plan] = [
    Plan("fw-can-sample", "case_l_sample_point",
         "真固件采样点 57.14% 低于项目目标 87.5%：把 CAN1 的 BS1/BS2 从 3/3 改成 5/1，"
         "同一预分频下采样点变 85.71%", plan_fw_can_sample,
         side="固件 + ELF 重建", why_not_loosen="目标是约束里的 87.5%；改固件到 85.71% 落进 ±2.5 容差，并用重建 ELF 绑定，没有改目标或容差"),
    Plan("fw-can-baud", "case_h_fw_can_mismatch",
         "约束要 500 kbps、固件是 1 Mbps：把 CAN1 预分频 6 改成 12", plan_fw_can_baud,
         side="固件 + ELF 重建", why_not_loosen="约束 500k 是本案例目标；改固件预分频并同步 .ioc 派生波特率，并用重建 ELF 绑定，不改约束"),
    Plan("fw-hse-25m", "case_m_crystal_mismatch",
         "约束与固件都按 8 MHz 写、板载是 25 MHz：固件 HSE/PLLM 改成 25，声明同步", plan_fw_hse,
         side="固件 + 约束声明 + ELF",
         why_not_loosen="板载 25MHz 是物理事实；把固件与时钟声明同步到事实，并使用上游 25MHz 构建产物，不是改晶振或改门禁"),
    Plan("declare-rev2", "case_j_real_rev2",
         "真实 rev2 的两路 CAN 收发器对调：补 CAN2 的两条，改 CAN1 的两条 board_net",
         plan_declare_rev2, side="约束声明",
         why_not_loosen="rev2 网表是真实导出；只让 pins_mapping 覆盖已经存在的 4 处网络变化，不改板级事实"),
    Plan("sample-target", "case_y_sample_edge",
         "约束把采样点目标写成 88.5%，固件 85.71% 差 2.79 个百分点；改回 87.5% 后落入 ±2.5 容差",
         plan_sample_target, side="约束声明",
         why_not_loosen="88.5% 是合成缺陷，87.5% 是项目原目标；改回原目标不是放宽容差"),
    Plan("board-net", "case_u_declared_net_wrong",
         "rev2 的 PD1 实际接 CAN_2_TX，约束却写回旧网络 CAN_1_TX：把 board_net 改正",
         plan_board_net, side="约束声明",
         why_not_loosen="新板 PD1 接 CAN_2_TX 是网表事实；把写错的 board_net 改对"),
    Plan("old-source-kind", "case_v_old_source_kind",
         "约束把 project 旧板错标成 synthetic：按 old_device._provenance.kind 改正",
         plan_old_source_kind, side="约束声明",
         why_not_loosen="old_device 的来源类型是文件事实；改声明引用类型，不是修改来源校验"),
    Plan("old-source-sha", "case_t_stale_source",
         "old_source.enet_sha256 指向上一版快照：对齐到 old_device._provenance 摘要",
         plan_old_source_sha, side="约束声明",
         why_not_loosen="old_device 是当前导出的旧板事实；把摘要对齐，不是放宽摘要校验"),
    Plan("new-source-sha", "case_w_new_snapshot_stale",
         "new_source.enet_sha256 写回旧板：对齐到 new_board._provenance 摘要",
         plan_new_source_sha, side="约束声明",
         why_not_loosen="new_board 是 rev2 的导出事实；修正声明摘要，不是停用 new_source 校验"),
    Plan("declare-i-rev2", "case_i_board_change",
         "新板 PA2/PA3 的 R232 网络对调，约束没有声明：补两条 pins_mapping",
         plan_declare_i, side="约束声明",
         why_not_loosen="PA2/PA3 对调是合成新板事实；补声明让它被覆盖，不改 new_board 或门禁"),
    Plan("add-missing-declarations", "case_ac_partial_declare",
         "rev2 的 PD0/PD1 已对调但只声明了 PB12/PB6：补齐 PD0/PD1 两条",
         plan_add_missing_declarations, side="约束声明",
         why_not_loosen="PD0/PD1 对调是真实 rev2 事实；补齐缺失声明，不是删除未声明变化"),
    Plan("revert-clock-n", "case_p_clock_overclock",
         "PLL_N=360 使 SYSCLK 180MHz 超出 168MHz 上限：改回 336（168MHz）",
         plan_revert_clock_n, side="约束声明",
         why_not_loosen="360 是合成超频缺陷；336 在器件上限内，改回有效设计，不是调高上限"),
    Plan("drop-unsupported-pin", "case_r_pin_capability",
         "PB9 不支持 CAN2_RX：撤销这条强行复用声明，保留原设计",
         plan_drop_unsupported_pin, side="约束声明",
         why_not_loosen="PB9 不支持 CAN2_RX 是 ST 官方引脚数据；撤销不可能成立的声明，不是改芯片能力"),
]

#: 明确不自动修的：要改代码或改板，属于设计决定。
HUMAN_ECO = [
    {"case": "case_c_size", "why": "94,140 B 的固件放进 64 KB 预算——要删功能或换片，不是改声明能解决的"},
    {"case": "case_f_pin_conflict", "why": "CAN1_RX 想放 PB8，但板上 PB8 是 I2C1_SCL——要么改板、要么换脚"},
    {"case": "case_a", "why": "目标是 VGT6、板子是 VET6TR，是错误输入示例；案例没有可用固件/ELF，改目标也到不了 PASS，应补证据而不是自动改"},
    {"case": "case_aa_new_source_kind", "why": "AA 把「new_source 类型写错」与 I 的「PA2/PA3 未声明」叠在一起；只改来源类型仍 FAIL，不属于单项自动修复"},
    {"case": "case_ab_flash_over_by_one", "why": "447 B 是刻意构造的超 1 字节边界；放宽到 448 B 会变成 S 的重复，预算应由设计决定"},
    {"case": "case_x_ram_over", "why": "RAM 预算 2048 B 是刻意构造的不足；要改预算或删功能，预算不是验证工具能决定的"},
    {"case": "case_ae_irq_dma", "why": "固件仍用 F103 的中断名/DMA 映射；要修必须把固件改到 F407 并重编 ELF，不是改声明或门禁能解决的"},
    {"case": "case_af_real_second_board", "why": "上游 LED 示例固件只初始化 GPIOC13（GPIO_PC13），未声明 pins_mapping 的 USB/I2C/TIM2/ADC 六个目标；要 PASS 必须补固件外设初始化并重编，或由设计决定换目标，不是改声明能修的"},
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
    elf_before = ctx.elf
    before = gate_mod.run(ctx.constraints_path, ctx.old, ctx.elf, ctx.device, ctx.new)
    row = {"id": plan.id, "case": plan.case, "why": plan.why,
           "before": before["verdict"], "after": None, "error": None,
           "stages": [], "constraints_changes": [], "firmware_diff": [],
           "touched": [], "elf_before": str(elf_before) if elf_before else None,
           "elf_after": None}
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
    if ctx.elf != elf_before:
        row["touched"].append("elf")
        row["elf_after"] = str(ctx.elf) if ctx.elf else None
    return row


def render(rows: list[dict]) -> str:
    bt = chr(96)
    ok = [r for r in rows if r["after"] == "PASS" and not r["error"]]
    fail_cases = []
    for case_json in sorted(CASES.glob("*/case.json")):
        spec = json.loads(case_json.read_text(encoding="utf-8"))
        if (spec.get("expect") or {}).get("verdict") == "FAIL":
            fail_cases.append(case_json.parent.name)
    covered = {p.case for p in PLANS} | {item["case"] for item in HUMAN_ECO}
    uncovered = [c for c in fail_cases if c not in covered]
    L = ["# 修复复验表", "",
         "由 " + bt * 3 + "python tools/repair.py --all" + bt * 3 + " 生成，不要手改。", "",
         "每行回答三件事：**改哪里**（哪些输入）、**改完能不能过**（判决）、"
         "**只改了那里吗**（逐行 / 逐字段差异）。", "",
         f"自动修复 {len(ok)}/{len(rows)} 项到达 PASS；不能自动修的 {len(HUMAN_ECO)} 项见文末。", "",
         f"**FAIL 案例覆盖 {len(fail_cases) - len(uncovered)}/{len(fail_cases)}**："
         f"自动计划 {len(PLANS)} 项 + human_eco {len(HUMAN_ECO)} 项"
         + (f"；**未覆盖：{', '.join(uncovered)}**" if uncovered else "") + "。", "",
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
        plan = next((p for p in PLANS if p.id == r["id"]), None)
        if plan is not None:
            L.append(f"改哪边：{plan.side or '—'}")
            L.append("")
            L.append(f"为什么不是调松：{plan.why_not_loosen or '—'}")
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
        if r.get("elf_after"):
            L += [f"ELF 切换：`{r.get('elf_before')}` → `{r['elf_after']}`（构建清单随之绑定）", ""]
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
