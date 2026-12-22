#!/usr/bin/env python3
"""mutate —— 往案例输入里注入已知缺陷，量门禁抓不抓得到。

为什么需要它：案例证明的是「门禁对已知坏输入说 FAIL」，回答不了「门禁会漏什么」。
变异测试把这个问题的答案变成每次都能复现的击杀率。

三条纪律：
  1. 每个变异必须是一次真实缺陷（改变语义），不是等价改写；每条都写清「为什么这是缺陷」。
  2. 击杀 = 指定环节判 FAIL 或 PENDING；预期击杀却判 PASS（或环节不存在）= 漏判，写进
     `cases/MUTATION.md` 的「已知漏判」，不许藏。
  3. 所有变异都在临时目录里做；仓库里的案例文件只读，跑完删临时目录。

结论与退出码：全部击杀（或只出现语义偏差）时 0；有漏判时 1。
语义偏差 = 变异被抓到了，但抓它的环节/判决与三态语义不符（例如缺证据时判 FAIL）。
它不算漏判，但要在表里单列——把「抓到了」和「抓对了」分开记。

用法：
    python tools/mutate.py            # 跑全部，写 cases/MUTATION.md
    python tools/mutate.py --json     # 只输出 JSON
    python tools/mutate.py --list     # 只列出变异目录
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate as gate_mod

REPO = Path(__file__).resolve().parent.parent
CASES = REPO / "cases"


@dataclass
class MutCtx:
    """一次变异的现场：案例的输入，加上一份可改的临时副本。"""

    name: str
    case_dir: Path
    tmp: Path
    constraints: dict
    old: Path | None
    new: Path | None
    elf: Path | None
    device: Path
    notes: list[str] = field(default_factory=list)

    @property
    def constraints_path(self) -> Path:
        return self.tmp / "constraints.json"

    def save_constraints(self) -> None:
        self.constraints_path.write_text(
            json.dumps(self.constraints, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8", newline="\n")

    def copy_in(self, path: Path, name: str) -> Path:
        dest = self.tmp / name
        shutil.copyfile(path, dest)
        return dest

    def write_json(self, name: str, obj: dict) -> Path:
        dest = self.tmp / name
        dest.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8", newline="\n")
        return dest


def load_ctx(case_name: str, root: Path) -> MutCtx:
    case_dir = CASES / case_name
    spec = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))

    def resolve(key):
        rel = spec.get(key)
        return (case_dir / rel).resolve() if rel else None

    constraints_path = resolve("constraints")
    if constraints_path is None or not constraints_path.is_file():
        raise FileNotFoundError(f"{case_name} 没有 constraints.json")
    constraints = json.loads(constraints_path.read_text(encoding="utf-8"))

    # 固件路径：约束里写的是相对案例目录的路径；拷到临时目录后改成绝对路径。
    fw = (constraints.get("firmware") or {}).get("pins")
    if fw:
        fw_path = Path(fw)
        if not fw_path.is_absolute():
            fw_path = (constraints_path.parent / fw_path).resolve()
        constraints["firmware"]["pins"] = str(fw_path)

    device = resolve("device") or (REPO / "devices" / "stm32f407vgt6.json")
    tmp = root / case_name
    tmp.mkdir(parents=True, exist_ok=True)
    return MutCtx(name=case_name, case_dir=case_dir, tmp=tmp,
                  constraints=constraints, old=resolve("old"), new=resolve("new"),
                  elf=resolve("elf"), device=device)


def baseline_verdicts(case_name: str) -> dict:
    """原案例（未变异）的逐环节判决：用来判断这条变异是不是隔离的。"""
    case_dir = CASES / case_name
    spec = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))

    def resolve(key):
        rel = spec.get(key)
        return (case_dir / rel).resolve() if rel else None

    report = gate_mod.run(resolve("constraints"), resolve("old"), resolve("elf"),
                          resolve("device") or (REPO / "devices" / "stm32f407vgt6.json"),
                          resolve("new"))
    return {s["stage"]: ("跳过" if s.get("skipped") else s["verdict"])
            for s in report["stages"]}


# ---------------------------------------------------------------- 变异目录
#
# 每条：id / 案例 / 目标环节 / 预期判决 / 为什么这是缺陷 / 怎么改。
# 「预期判决」是这条变异应该被抓住的方式；实际判决不在其中时按三态语义归类。

@dataclass
class Mutation:
    id: str
    case: str
    stage: str
    expect: tuple[str, ...]
    why: str
    apply: object


def _fw_text(ctx: MutCtx) -> str:
    return Path(ctx.constraints["firmware"]["pins"]).read_text(encoding="utf-8", errors="replace")


def _put_fw(ctx: MutCtx, text: str, name: str) -> None:
    p = ctx.tmp / name
    p.write_text(text, encoding="utf-8", newline="\n")
    ctx.constraints["firmware"]["pins"] = str(p)


def m_fw_pin_to_pb8(ctx: MutCtx) -> None:
    """固件把 CAN1_RX 从 PD0 挪到 PB8；约束仍写 PD0。"""
    text = _fw_text(ctx).replace("PD0.Signal=CAN1_RX", "PB8.Signal=CAN1_RX")
    _put_fw(ctx, text, "fw-pin-move.ioc")


def m_fw_hse_8m(ctx: MutCtx) -> None:
    """固件按 8 MHz 晶振写 HSE 与 PLLM；约束与板载仍是 25 MHz。"""
    text = (_fw_text(ctx)
            .replace("RCC.HSE_VALUE=25000000", "RCC.HSE_VALUE=8000000")
            .replace("RCC.PLLM=25", "RCC.PLLM=8"))
    _put_fw(ctx, text, "fw-hse8.ioc")


def m_both_hse_8m(ctx: MutCtx) -> None:
    """约束与固件一致地按 8 MHz 设计，板载晶振是 25 MHz——两边一起错。"""
    m_fw_hse_8m(ctx)
    ctx.constraints["clock_requirements"]["hse_hz"] = 8000000
    ctx.constraints["clock_requirements"]["pll"]["m"] = 8


def m_board_crystal_8m(ctx: MutCtx) -> None:
    """板载晶振改成 8 MHz；约束与固件仍按 25 MHz 设计。"""
    old = json.loads(ctx.old.read_text(encoding="utf-8"))
    old["crystals"] = [{"designator": "X1", "value": "8MHz ±10ppm 12pF"}]
    ctx.old = ctx.write_json("old-crystal8.json", old)


def m_fw_can_psc(ctx: MutCtx) -> None:
    """固件 CAN1 预分频 6→12：波特率从 1 Mbps 掉到 500 kbps。"""
    text = _fw_text(ctx).replace("CAN1.Prescaler=\\ 6", "CAN1.Prescaler=\\ 12")
    _put_fw(ctx, text, "fw-can-psc.ioc")


def m_ioc_sysclk(ctx: MutCtx) -> None:
    """`.ioc` 声明的 SYSCLK 改成 160 MHz，与它自己的 PLL 参数复算结果矛盾。"""
    text = _fw_text(ctx).replace("RCC.SYSCLKFreq_VALUE=168000000",
                                 "RCC.SYSCLKFreq_VALUE=160000000")
    _put_fw(ctx, text, "fw-ioc-sysclk.ioc")


def m_device_apb1(ctx: MutCtx) -> None:
    """器件上限 APB1 42→30 MHz：设计值 42 MHz 变成越界。"""
    dev = json.loads(ctx.device.read_text(encoding="utf-8"))
    dev["clock"]["apb1_max_hz"] = 30000000
    ctx.device = ctx.write_json("device-apb1.json", dev)


def m_device_unverified(ctx: MutCtx) -> None:
    """器件常数改成未核实：门禁必须转 PENDING，不许照常签 PASS。"""
    dev = json.loads(ctx.device.read_text(encoding="utf-8"))
    dev["source"]["verified"] = False
    ctx.device = ctx.write_json("device-unverified.json", dev)


def m_old_sha(ctx: MutCtx) -> None:
    """旧板事实的来源摘要改一位：与约束引用的快照不再是同一次。"""
    old = json.loads(ctx.old.read_text(encoding="utf-8"))
    sha = (old.get("_provenance") or {}).get("enet_sha256") or "0" * 64
    old["_provenance"]["enet_sha256"] = sha[:-1] + ("0" if sha[-1] != "0" else "1")
    ctx.old = ctx.write_json("old-bad-sha.json", old)


def m_new_swap_undeclared(ctx: MutCtx) -> None:
    """新板上 PA2/PA3 网络对调，约束没有声明。"""
    board = json.loads(ctx.new.read_text(encoding="utf-8"))
    pins = {p["name"]: p for p in board.get("board_pins") or []}
    if "PA2" not in pins or "PA3" not in pins:
        raise ValueError("新板事实里没有 PA2/PA3")
    pins["PA2"]["net"], pins["PA3"]["net"] = pins["PA3"]["net"], pins["PA2"]["net"]
    ctx.new = ctx.write_json("new-swap.json", board)


def m_new_declared_net(ctx: MutCtx) -> None:
    """新板上已声明的 PD0 换成另一根网络：与约束里写的 board_net 不符。"""
    board = json.loads(ctx.new.read_text(encoding="utf-8"))
    for p in board.get("board_pins") or []:
        if p.get("name") == "PD0":
            p["net"] = "CAN_1_RX"
            break
    else:
        raise ValueError("新板事实里没有 PD0")
    ctx.new = ctx.write_json("new-declared-net.json", board)


def m_pin_boardnet(ctx: MutCtx) -> None:
    """约束把 CAN1_RX 的板级网络写成 CAN_2_RX：旧板事实里它接的是 CAN_1_RX。"""
    for item in ctx.constraints.get("pins_mapping") or []:
        if item.get("signal") == "CAN1_RX":
            item["board_net"] = "CAN_2_RX"
            return
    raise ValueError("约束里没有 CAN1_RX")


def m_elf_bigger(ctx: MutCtx) -> None:
    """换一份更大的真实 ELF：94 KB 的固件放进 64 KB 预算。"""
    ctx.elf = (CASES / "case_c_size" / "fw.elf").resolve()


def m_model_other(ctx: MutCtx) -> None:
    """目标型号改成另一颗：数据源还停在旧芯片，后续计算无意义。"""
    ctx.constraints["target_mcu_model"]["part_number"] = "STM32F407VGT6"


def m_pin_boot0(ctx: MutCtx) -> None:
    """把 CAN1_TX 指到 BOOT0：官方数据里 BOOT0 存在但没有任何可复用信号，不能当 CAN。"""
    ctx.constraints.setdefault("pins_mapping", []).append(
        {"signal": "CAN1_TX", "target_pin": "BOOT0", "board_net": "BOOT0"})


def m_new_source_sha(ctx: MutCtx) -> None:
    """新板事实的来源摘要换回旧板摘要：约束引用的新板快照与文件不是同一次。"""
    old = json.loads(ctx.old.read_text(encoding="utf-8"))
    old_sha = ((old.get("_provenance") or {}).get("enet_sha256")
               or (ctx.constraints.get("old_source") or {}).get("enet_sha256"))
    if not old_sha:
        raise ValueError("旧板事实里没有可用的 enet_sha256")
    new_source = ctx.constraints.get("new_source")
    if not isinstance(new_source, dict) or not new_source.get("enet_sha256"):
        raise ValueError("约束里没有 new_source.enet_sha256")
    new_source["enet_sha256"] = old_sha


def m_new_source_missing(ctx: MutCtx) -> None:
    """约束把 new_source 整段删掉：给了 --new 却没声明它引用的是哪次快照。"""
    if "new_source" not in ctx.constraints:
        raise ValueError("约束里没有 new_source")
    ctx.constraints.pop("new_source")


def m_new_unreadable(ctx: MutCtx) -> None:
    """新板事实文件不是合法 JSON：--new 读不出来时不能退回「没给新板」。"""
    bad = ctx.tmp / "new-bad.json"
    bad.write_text("{ this is not json", encoding="utf-8")
    ctx.new = bad


def m_new_board_crystal_8m(ctx: MutCtx) -> None:
    """新板晶振改成 8 MHz，约束与固件仍按 25 MHz 设计（换晶振没读新板）。"""
    board = json.loads(ctx.new.read_text(encoding="utf-8"))
    crystals = board.get("crystals") or []
    if not crystals:
        raise ValueError("新板事实里没有晶振记录")
    crystals[0]["value"] = "8MHz ±10ppm 12pF"
    ctx.new = ctx.write_json("new-crystal8.json", board)


def m_new_board_wrong_mcu(ctx: MutCtx) -> None:
    """新板主控改成另一颗，约束目标没变（换主控没读新板）。"""
    board = json.loads(ctx.new.read_text(encoding="utf-8"))
    board.setdefault("mcu", {})["part_number"] = "STM32F407VGT6"
    ctx.new = ctx.write_json("new-mcu-wrong.json", board)


def m_build_manifest_elf(ctx: MutCtx) -> None:
    """构建清单里的 ELF 摘要改掉：旧 ELF 与清单对不上，固件适配性必须 FAIL。"""
    build = ctx.constraints.get("build") or {}
    manifest_rel = build.get("manifest")
    if not manifest_rel:
        raise ValueError("约束里没有 build.manifest")
    manifest_path = Path(manifest_rel)
    if not manifest_path.is_absolute():
        for candidate in (ctx.case_dir / manifest_path, REPO / manifest_path):
            if candidate.is_file():
                manifest_path = candidate
                break
        else:
            raise ValueError(f"构建清单不存在：{manifest_rel}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sha = ((manifest.get("elf") or {}).get("sha256") or "0" * 64)
    manifest.setdefault("elf", {})["sha256"] = sha[:-1] + ("0" if sha[-1] != "0" else "1")
    bad = ctx.write_json("build-bad-elf.json", manifest)
    ctx.constraints["build"] = {"manifest": str(bad)}


def m_kicad_source_sha(ctx: MutCtx) -> None:
    """KiCad 来源摘要改一位：旧板事实不再与声明的原理图一致。"""
    old_source = ctx.constraints.get("old_source")
    if not isinstance(old_source, dict) or not old_source.get("design_sha256"):
        raise ValueError("约束里没有 old_source.design_sha256")
    sha = old_source["design_sha256"]
    old_source["design_sha256"] = sha[:-1] + ("0" if sha[-1] != "0" else "1")


def m_pin_alt_wrong(ctx: MutCtx) -> None:
    """约束把 USB_DM 在 PA11 的 AF 写成 AF0；DS8626 Table 9 是 AF10。"""
    for item in ctx.constraints.get("pins_mapping") or []:
        if item.get("signal") == "USB_DM":
            if item.get("alt_function") != 10:
                raise ValueError("案例夹具的 USB_DM.alt_function 不是 10")
            item["alt_function"] = 0
            return
    raise ValueError("约束里没有 USB_DM")


def m_fw_c_af_wrong(ctx: MutCtx) -> None:
    """C 固件把 USB_DM 的 AF 写成 AF0；同脚同信号的 Table 9 要求 AF10。"""
    before = '{"USB_DM", "PA11", 10}'
    if before not in _fw_text(ctx):
        raise ValueError("固件 C 引脚表里没有 USB_DM/PA11 AF10")
    _put_fw(ctx, _fw_text(ctx).replace(before, '{"USB_DM", "PA11", 0}'),
            "fw-af-wrong.c")


def m_ioc_sh_wrong(ctx: MutCtx) -> None:
    """约束要求 TIM1_CH1=PA8；.ioc 的 SH 记录却把 S_TIM1_CH1 指向 TIM2_CH1。"""
    mapping = ctx.constraints.setdefault("pins_mapping", [])
    if not any(x.get("signal") == "TIM1_CH1" for x in mapping):
        mapping.append({"signal": "TIM1_CH1", "target_pin": "PA8",
                        "board_net": "WS2812", "alt_function": 1})
    before = "SH.S_TIM1_CH1.0=TIM1_CH1"
    if before not in _fw_text(ctx):
        raise ValueError(".ioc 里没有 SH.S_TIM1_CH1.0=TIM1_CH1")
    _put_fw(ctx, _fw_text(ctx).replace(before, "SH.S_TIM1_CH1.0=TIM2_CH1"),
            "fw-sh-wrong.ioc")


def m_af_map_missing(ctx: MutCtx) -> None:
    """器件文件的 af_map 丢失：约束声明了 AF 编号，但没有表可核对，必须 PENDING。"""
    dev = json.loads(ctx.device.read_text(encoding="utf-8"))
    if not dev.get("af_map"):
        raise ValueError("器件文件没有 af_map")
    dev.pop("af_map")
    ctx.device = ctx.write_json("device-no-af-map.json", dev)


def _crystal_hz(value) -> int:
    """从晶振描述里取频率；与 gate.board_hse 的 MHz 判定同口径。"""
    m = re.search(r"(\d+(?:\.\d+)?)\s*(M|k)Hz", str(value or ""), re.I)
    if not m:
        return 0
    scale = 1_000_000 if m.group(2).upper() == "M" else 1_000
    return int(round(float(m.group(1)) * scale))


def m_crystal_two(ctx: MutCtx) -> None:
    """板上再加一颗 8 MHz 晶振：两颗 MHz 级晶振，无法判定哪颗接在 OSC_IN 上。"""
    old = json.loads(ctx.old.read_text(encoding="utf-8"))
    crystals = list(old.get("crystals") or [])
    if not any(_crystal_hz(c.get("value")) >= 1_000_000 for c in crystals):
        raise ValueError("旧板事实里没有 MHz 级晶振")
    crystals.append({"designator": "X2", "value": "8MHz ±20ppm 20pF"})
    old["crystals"] = crystals
    ctx.old = ctx.write_json("old-two-crystals.json", old)


def m_ram_over(ctx: MutCtx) -> None:
    """RAM 预算压到 2048 B：真实 ELF 实占 3072 B，超出预算。"""
    budget = ctx.constraints.setdefault("memory_budget", {})
    ram = budget.setdefault("ram_bytes", {})
    ram["capacity"] = 2048


def m_old_kind(ctx: MutCtx) -> None:
    """约束把旧板来源类型写成 synthetic，而 old_device 的来源实际是 project。"""
    old_source = ctx.constraints.get("old_source")
    if not isinstance(old_source, dict) or not old_source.get("kind"):
        raise ValueError("约束里没有 old_source.kind")
    old_source["kind"] = "synthetic"


def m_sample_edge(ctx: MutCtx) -> None:
    """采样点目标从 87.5 挪到 88.5：固件 85.71% 偏离 2.79 个百分点，超出 ±2.5 容差。"""
    can = (ctx.constraints.get("clock_requirements") or {}).get("can_bit_timing")
    if not isinstance(can, dict) or can.get("sample_point_pct") is None:
        raise ValueError("约束里没有 can_bit_timing.sample_point_pct")
    can["sample_point_pct"] = 88.5


MUTATIONS: list[Mutation] = [
    Mutation("fw-pin-move", "case_g_real_hold", "固件适配性", ("FAIL",),
             "固件把 CAN1_RX 从 PD0 挪到 PB8，约束仍声明 PD0", m_fw_pin_to_pb8),
    Mutation("fw-hse-8m", "case_g_real_hold", "固件适配性", ("FAIL",),
             "固件按 8 MHz 晶振配 PLL，约束与板载是 25 MHz", m_fw_hse_8m),
    Mutation("both-hse-8m", "case_g_real_hold", "板载晶振", ("FAIL",),
             "约束与固件一致地按 8 MHz 设计，板载晶振是 25 MHz（两边一起错）", m_both_hse_8m),
    Mutation("board-crystal-8m", "case_g_real_hold", "板载晶振", ("FAIL",),
             "板载晶振改成 8 MHz，约束与固件仍按 25 MHz 设计", m_board_crystal_8m),
    Mutation("fw-can-psc", "case_g_real_hold", "固件适配性", ("FAIL",),
             "固件 CAN1 预分频 6→12：实际波特率是约束的一半", m_fw_can_psc),
    Mutation("ioc-sysclk", "case_g_real_hold", "固件适配性", ("FAIL",),
             "`.ioc` 的 SYSCLK 声明与它自己的 PLL 参数复算结果矛盾", m_ioc_sysclk),
    Mutation("device-apb1", "case_g_real_hold", "时钟与 CAN 位时序", ("FAIL",),
             "器件上限 APB1 降到 30 MHz，设计值 42 MHz 越界", m_device_apb1),
    Mutation("device-unverified", "case_g_real_hold", "时钟与 CAN 位时序", ("PENDING",),
             "器件常数未核实：门禁必须转 PENDING 而不是照常签 PASS", m_device_unverified),
    Mutation("old-sha", "case_g_real_hold", "旧板事实来源", ("FAIL",),
             "旧板事实的来源摘要改一位，与约束引用的快照不一致", m_old_sha),
    Mutation("new-undeclared", "case_k_real_rev2_declared", "旧板→新板变化", ("FAIL",),
             "新板 PA2/PA3 网络对调，约束没有声明这次变化", m_new_swap_undeclared),
    Mutation("new-declared-net", "case_k_real_rev2_declared", "旧板→新板变化", ("FAIL",),
             "新板上已声明的 PD0 接的不是约束写的网络", m_new_declared_net),
    Mutation("pin-boardnet", "case_g_real_hold", "引脚占用与复用", ("FAIL",),
             "约束把 CAN1_RX 的板级网络写成 CAN_2_RX", m_pin_boardnet),
    Mutation("elf-bigger", "case_d_fit", "固件体积", ("FAIL",),
             "94 KB 的真实固件放进 64 KB 预算", m_elf_bigger),
    Mutation("model-other", "case_g_real_hold", "型号一致性", ("FAIL",),
             "目标型号与工程实际型号不是同一颗", m_model_other),
    Mutation("pin-boot0", "case_g_real_hold", "引脚占用与复用", ("FAIL",),
             "目标脚 BOOT0 在官方数据里没有任何可复用信号：不能当 CAN1_TX", m_pin_boot0),
    Mutation("new-source-sha", "case_k_real_rev2_declared", "旧板→新板变化", ("FAIL",),
             "约束里的新板快照摘要换回旧板摘要：新板事实与声明不是同一次导出", m_new_source_sha),
    Mutation("crystal-two", "case_g_real_hold", "板载晶振", ("PENDING",),
             "板上多了一颗 8 MHz 晶振：两颗 MHz 级晶振，无法判定哪颗是 HSE", m_crystal_two),
    Mutation("ram-over", "case_b_clock", "固件体积", ("FAIL",),
             "RAM 预算只有 2048 B，真实 ELF 实占 3072 B，超出预算", m_ram_over),
    Mutation("old-kind", "case_g_real_hold", "旧板事实来源", ("FAIL",),
             "约束按 synthetic 引用旧板，old_device 的来源实际是 project（类型不一致）", m_old_kind),
    Mutation("sample-edge", "case_q_sample_point_ok", "固件适配性", ("FAIL",),
             "采样点目标挪到 88.5%：固件 85.71% 差 2.79 个百分点，超出 ±2.5 容差", m_sample_edge),
    Mutation("new-source-missing", "case_k_real_rev2_declared", "旧板→新板变化", ("PENDING",),
             "约束删掉 new_source：给了新板却没声明它引用的是哪次快照 / 哪种事实",
             m_new_source_missing),
    Mutation("new-unreadable", "case_k_real_rev2_declared", "旧板→新板变化", ("PENDING",),
             "新板事实文件不是合法 JSON：读不出新板时不能当成「没给新板」放行",
             m_new_unreadable),
    Mutation("new-board-crystal-8m", "case_k_real_rev2_declared", "板载晶振", ("FAIL",),
             "新板晶振写成 8 MHz，约束与固件仍是 25 MHz：换晶振必须读新板",
             m_new_board_crystal_8m),
    Mutation("new-board-mcu-wrong", "case_k_real_rev2_declared", "型号一致性", ("FAIL",),
             "新板主控改成 VGT6，约束目标是 VET6TR：换主控必须读新板",
             m_new_board_wrong_mcu),
    Mutation("build-manifest-elf", "case_g_real_hold", "固件适配性", ("FAIL",),
             "构建清单的 ELF 摘要改一位：旧 ELF 与清单不一致，构建绑定必须拦住",
             m_build_manifest_elf),
    Mutation("kicad-source-sha", "case_c_size", "旧板事实来源", ("FAIL",),
             "真实 Blue Pill 的 KiCad 原理图摘要改一位：旧板事实与声明不是同一版",
             m_kicad_source_sha),
    Mutation("pin-alt-wrong", "case_s_size_exact", "引脚占用与复用", ("FAIL",),
             "约束把 USB_DM 在 PA11 的 AF 写成 AF0，数据手册是 AF10",
             m_pin_alt_wrong),
    Mutation("fw-c-af-wrong", "case_s_size_exact", "固件适配性", ("FAIL",),
             "C 固件引脚表把 USB_DM/PA11 的 AF 写成 0，但 Table 9 要求 AF10",
             m_fw_c_af_wrong),
    Mutation("ioc-sh-wrong", "case_g_real_hold", "固件适配性", ("FAIL",),
             "约束要求 TIM1_CH1=PA8，.ioc 的 SH 记录却把 S_TIM1_CH1 指向 TIM2_CH1",
             m_ioc_sh_wrong),
    Mutation("af-map-missing", "case_s_size_exact", "引脚占用与复用", ("PENDING",),
             "器件缺 af_map：约束声明了 AF 编号却没有数据手册表，不能签 PASS",
             m_af_map_missing),
]


# ---------------------------------------------------------------- 执行

def run_one(mut: Mutation, tmp_root: Path) -> dict:
    base = baseline_verdicts(mut.case)
    ctx = load_ctx(mut.case, tmp_root)
    row = {"id": mut.id, "case": mut.case, "stage": mut.stage,
           "expect": list(mut.expect), "why": mut.why, "actual": None,
           "baseline_stage": base.get(mut.stage), "overall": None, "verdicts": {},
           "reasons": [], "result": None, "error": None}
    try:
        mut.apply(ctx)
        ctx.save_constraints()
        report = gate_mod.run(ctx.constraints_path, ctx.old, ctx.elf, ctx.device, ctx.new)
    except Exception as exc:  # 变异本身写错，也要如实记，不算击杀
        row["error"] = f"{type(exc).__name__}: {exc}"
        row["result"] = "变异失败"
        return row

    stages = {s["stage"]: s for s in report["stages"]}
    row["overall"] = report["verdict"]
    row["verdicts"] = {s["stage"]: ("跳过" if s.get("skipped") else s["verdict"])
                       for s in report["stages"]}
    stage = stages.get(mut.stage)
    if stage is None:
        row["actual"] = "环节不存在"
        row["result"] = "漏判"
        return row

    row["actual"] = "跳过" if stage.get("skipped") else stage["verdict"]
    row["reasons"] = [r for r in stage.get("reasons") or []][:3]
    if row["actual"] in mut.expect:
        # 基线同判说明这条变异没有改变目标环节的判决，不能算「有牙」。
        row["result"] = "未隔离" if row["baseline_stage"] == row["actual"] else "击杀"
    elif row["actual"] in ("FAIL", "PENDING"):
        row["result"] = "语义偏差"
    else:
        row["result"] = "漏判"
    return row


def summarize(rows: list[dict]) -> dict:
    killed = [r for r in rows if r["result"] == "击杀"]
    survived = [r for r in rows if r["result"] == "漏判"]
    semantic = [r for r in rows if r["result"] == "语义偏差"]
    unisolated = [r for r in rows if r["result"] == "未隔离"]
    broken = [r for r in rows if r["result"] == "变异失败"]
    total = len([r for r in rows if r["result"] != "变异失败"])
    return {
        "total": total,
        "killed": len(killed),
        "survived": len(survived),
        "semantic": len(semantic),
        "unisolated": len(unisolated),
        "broken": len(broken),
        "kill_rate": round(len(killed) / total, 4) if total else 0.0,
    }


def render(rows: list[dict]) -> str:
    s = summarize(rows)
    bt = chr(96)
    L = ["# 变异击杀表", "",
         "由 " + bt * 3 + "python tools/mutate.py" + bt * 3 + " 生成，不要手改。", "",
         f"击杀 {s['killed']}/{s['total']}（{s['kill_rate'] * 100:.1f}%）；"
         f"漏判 {s['survived']}；语义偏差 {s['semantic']}；"
         f"未隔离 {s['unisolated']}；变异失败 {s['broken']}。", "",
         "| # | 变异 | 案例 | 目标环节 | 基线 | 预期 | 实际 | 结论 |",
         "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for i, r in enumerate(rows, 1):
        L.append(f"| {i} | {r['id']} | {r['case']} | {r['stage']} | "
                 f"{r.get('baseline_stage') or '-'} | "
                 f"{'/'.join(r['expect'])} | {r['actual'] or '-'} | {r['result']} |")
    L.append("")

    L += ["## 每条变异在证明什么", "", "| 变异 | 为什么这是缺陷 |", "| --- | --- |"]
    for r in rows:
        L.append(f"| {r['id']} | {r['why']} |")
    L.append("")

    if s["survived"]:
        L += ["## 已知漏判（预期击杀却存活或环节不存在）", ""]
        for r in rows:
            if r["result"] == "漏判":
                L.append(f"- **{r['id']}**（{r['case']}，目标环节 {r['stage']}）："
                         f"实际 {r['actual']}，总判决 {r['overall']}。{r['why']}")
        L.append("")
    if s["semantic"]:
        L += ["## 语义偏差（抓到了，但抓法不符合三态纪律）", ""]
        for r in rows:
            if r["result"] == "语义偏差":
                why = "；".join(r["reasons"][:1]) or "无理由"
                L.append(f"- **{r['id']}**：预期 {'/'.join(r['expect'])}，实际 {r['actual']}（{why}）")
        L.append("")
    if s["unisolated"]:
        L += ["## 未隔离（基线目标环节已同判）", ""]
        for r in rows:
            if r["result"] == "未隔离":
                L.append(f"- **{r['id']}**（{r['case']}，目标环节 {r['stage']}）："
                         f"基线已是 {r.get('baseline_stage')}，变异后仍是 {r['actual']}；"
                         "不能作为这条判据独立的证据。")
        L.append("")
    if s["broken"]:
        L += ["## 变异失败（脚本或夹具问题，不是门禁的结论）", ""]
        for r in rows:
            if r["result"] == "变异失败":
                L.append(f"- **{r['id']}**：{r['error']}")
        L.append("")

    L += ["## 边界", "",
          "- 变异只改案例输入，不改 `tools/` 的代码；门禁的判定函数保持原样。",
          f"- 击杀率不是覆盖率：目录里只有 {len(rows)} 条，新增判据时应同步加变异。",
          "- 每条变异先跑原案例做基线；目标环节基线已同判的变异计入「未隔离」，不算击杀。",
          "- 等价变异会虚高击杀率；每条变异都写清「为什么这是缺陷」，可逐条复核。", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="变异自证：注入已知缺陷，量门禁的击杀率")
    ap.add_argument("--json", action="store_true", help="只输出 JSON")
    ap.add_argument("--list", action="store_true", help="只列出变异目录")
    ap.add_argument("--only", default=None, help="只跑指定 id，逗号分隔")
    args = ap.parse_args(argv)

    if args.list:
        for m in MUTATIONS:
            print(f"{m.id:<20} {m.case:<28} {m.stage:<14} 预期 {'/'.join(m.expect)}")
        return 0

    selected = MUTATIONS
    if args.only:
        wanted = {x.strip() for x in args.only.split(",") if x.strip()}
        selected = [m for m in MUTATIONS if m.id in wanted]
        missing = wanted - {m.id for m in selected}
        if missing:
            print(f"没有这些变异：{', '.join(sorted(missing))}", file=sys.stderr)
            return 2

    tmp_root = Path(tempfile.mkdtemp(prefix="gate-mutants-"))
    try:
        rows = [run_one(m, tmp_root) for m in selected]
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    s = summarize(rows)
    if args.json:
        print(json.dumps({"summary": s, "rows": rows}, ensure_ascii=False, indent=2))
    else:
        print(render(rows))
        if not args.only:
            (CASES / "MUTATION.md").write_text(render(rows), encoding="utf-8", newline="\n")
            print(f"已写入 {CASES / 'MUTATION.md'}")

    return 1 if s["survived"] or s["unisolated"] or s["broken"] else 0


if __name__ == "__main__":
    sys.exit(main())
