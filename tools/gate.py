#!/usr/bin/env python3
"""gate —— 把八道判据串成一条流水线，出一个总判决。

判据顺序：型号一致性 → 旧板事实来源 → 板载晶振 → 引脚占用与复用 → 固件适配性 →
时钟与 CAN 位时序 → 固件体积；给了新板网表时，在「板载晶振」之后插入
「旧板→新板变化」。缺输入的一律 PENDING，不允许降级为 PASS。

判决规则（唯一的真相来源，别处不许自己下结论）：
    任一项 FAIL     → 总体 FAIL      （证伪优先，一票否决）
    否则任一项 PENDING → 总体 PENDING （无知不等于通过）
    全部 PASS       → 总体 PASS

退出码：PASS=0  FAIL=1  PENDING=2

用法：
    python tools/gate.py --constraints constraints.json --old cases/xxx/old_device.json
    python tools/gate.py --constraints ... --old ... --elf build/app.elf --json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import clock_tree as clock_mod
import fw_pins as fw_pins_mod
import fw_size as size_mod
import pin_check as pin_mod

PASS, FAIL, PENDING = "PASS", "FAIL", "PENDING"
EXIT = {PASS: 0, FAIL: 1, PENDING: 2}
RANK = {PASS: 0, PENDING: 1, FAIL: 2}
GATE_VERSION = "gate-2026.12.22-signoff1"

REPO = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- 第一道：型号

def check_model(constraints: dict, old_device: dict | None,
                new_board: dict | None = None) -> dict:
    """型号一致性。不一致=证伪，直接 FAIL；一致但没来源=PENDING。

    「工程实际」以当前要交付的板子为准：给了新板事实（--new）就比新板，
    否则比旧板。跨主控迁移时旧板与目标本来就可以不是同一颗，不能拿旧板
    去否定新板；但新板读不到 / 没写主控时仍是 PENDING，不退回旧板猜。
    """
    target = (constraints.get("target_mcu_model") or {})
    target_pn = (target.get("part_number") or "").strip()
    board = new_board if new_board is not None else old_device
    label = "新板" if new_board is not None else "工程"
    board_pn = (((board or {}).get("mcu") or {}).get("part_number") or "").strip()
    old_pn = (((old_device or {}).get("mcu") or {}).get("part_number") or "").strip()

    if not target_pn or not board_pn:
        missing = "目标型号" if not target_pn else f"{label}型号"
        return {"verdict": PENDING,
                "summary": f"{missing}缺失，无法比对",
                "detail": [f"目标={target_pn or '<空>'}  {label}={board_pn or '<空>'}"],
                "reasons": [f"{missing}未填写"]}

    detail = [f"目标型号 = {target_pn}", f"{label}实际 = {board_pn}"]
    if new_board is not None and old_pn and old_pn.upper() != board_pn.upper():
        detail.append(f"旧板实际 = {old_pn}（迁移前，不参与目标比对）")
    # 订货码末尾的 TR（tape and reel）只是包装，和固件侧 normalize_mcu 同一口径。
    if fw_pins_mod.normalize_mcu(target_pn) != fw_pins_mod.normalize_mcu(board_pn):
        return {"verdict": FAIL,
                "summary": "型号错配，阻断",
                "detail": detail,
                "reasons": [f"{board_pn} ≠ {target_pn}：{label}的 MCU 与目标不一致，"
                            "后续计算无意义"]}

    if not target.get("verified"):
        return {"verdict": PENDING,
                "summary": "型号一致，但未经手册核实",
                "detail": detail,
                "reasons": ["target_mcu_model.verified=false"]}

    return {"verdict": PASS, "summary": "型号一致且已核实", "detail": detail, "reasons": []}


# ---------------------------------------------------------------- 旧板事实来源

def check_old_source(constraints: dict, old_device: dict | None) -> dict:
    """旧板事实的新鲜度：约束声明的是哪次快照，文件里是不是同一次。"""
    decl = constraints.get("old_source") or {}
    prov = (old_device or {}).get("_provenance") or {}

    if not decl:
        return {"verdict": PENDING, "summary": "未声明旧板事实的来源快照",
                "detail": [], "reasons": ["constraints.old_source 缺失：无法判断旧板事实是否过期"]}
    if not prov:
        return {"verdict": PENDING, "summary": "旧硬件描述缺少来源信息",
                "detail": [], "reasons": ["old_device._provenance 缺失"]}

    kind = prov.get("kind")
    want = decl.get("kind")
    detail = [f"约束声明：{want or '<空>'}",
              f"文件实际：{kind or '<空>'}"]
    if not kind:
        return {"verdict": PENDING, "summary": "旧硬件描述未声明来源类型",
                "detail": detail, "reasons": ["old_device._provenance.kind 缺失"]}
    if want == "project_modified":
        if kind != "project":
            return {"verdict": FAIL, "summary": "旧板事实来源类型不一致",
                    "detail": detail,
                    "reasons": [f"约束按 project_modified 引用，文件却是 {kind}"]}
        base_want = (decl.get("base_enet_sha256") or "").strip()
        base_got = (prov.get("enet_sha256") or "").strip()
        detail.append(f"基线摘要：{base_want[:12] or '<空>'}…  文件摘要：{base_got[:12] or '<空>'}…")
        if not base_want or not base_got:
            return {"verdict": PENDING, "summary": "缺少基线的工程快照摘要",
                    "detail": detail, "reasons": ["base_enet_sha256 缺失"]}
        if base_want != base_got:
            return {"verdict": FAIL, "summary": "旧板事实的工程基线不一致",
                    "detail": detail,
                    "reasons": ["base_enet_sha256 不同：旧板基线不是声明的工程快照"]}
        mods = decl.get("modifications") or (old_device or {}).get("_synthetic_note")
        if not mods:
            return {"verdict": PENDING, "summary": "声明了修改版旧板但没写改了什么",
                    "detail": detail, "reasons": ["old_source.modifications / old_device._synthetic_note 缺失"]}
        detail.append(f"合成改动：{mods}")
        return {"verdict": PASS,
                "summary": "真实工程快照 + 已声明的合成改动（不是原始未改快照）",
                "detail": detail, "reasons": []}
    if kind != want:
        return {"verdict": FAIL, "summary": "旧板事实来源类型不一致",
                "detail": detail,
                "reasons": [f"约束按 {want} 引用，文件却是 {kind}"]}

    if kind == "synthetic":
        return {"verdict": PASS, "summary": "已显式声明为合成件，新鲜度不适用",
                "detail": detail, "reasons": []}

    if kind == "project":
        a = (decl.get("enet_sha256") or "").strip()
        b = (prov.get("enet_sha256") or "").strip()
        detail.append(f"声明摘要：{a[:12] or '<空>'}…  文件摘要：{b[:12] or '<空>'}…")
        if not a or not b:
            return {"verdict": PENDING, "summary": "缺少工程快照摘要，无法判断新鲜度",
                    "detail": detail, "reasons": ["enet_sha256 缺失"]}
        if a != b:
            return {"verdict": FAIL, "summary": "旧板事实与声明的工程快照不一致",
                    "detail": detail,
                    "reasons": ["sha256 不同：旧板事实可能过期，或导出的是另一版工程"]}
        return {"verdict": PASS, "summary": "与声明的工程快照一致",
                "detail": detail, "reasons": []}

    if kind == "kicad":
        a = (decl.get("design_sha256") or "").strip()
        b = (prov.get("design_sha256") or "").strip()
        detail.append(f"源码树摘要：{a[:12] or '<空>'}…  文件摘要：{b[:12] or '<空>'}…")
        if not a or not b:
            return {"verdict": PENDING, "summary": "缺少 KiCad 原理图摘要，无法判断新鲜度",
                    "detail": detail, "reasons": ["design_sha256 缺失"]}
        if a != b:
            return {"verdict": FAIL, "summary": "旧板事实与声明的 KiCad 原理图不一致",
                    "detail": detail,
                    "reasons": ["design_sha256 不同：旧板事实可能过期，或来自另一版原理图"]}
        return {"verdict": PASS, "summary": "与声明的 KiCad 原理图一致",
                "detail": detail, "reasons": []}

    return {"verdict": PENDING, "summary": f"未知的来源类型：{kind}",
            "detail": detail, "reasons": ["只认识 synthetic / project / kicad"]}


# ---------------------------------------------------------------- 板载晶振

#: 晶振值里的频率：25MHz / 8 MHz / 32.768kHz。与 enet_facts.CRYSTAL_RE 同一口径。
_HZ_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(M|k)Hz", re.I)


def _hz_of(value) -> int | None:
    m = _HZ_RE.search(str(value or ""))
    if not m:
        return None
    number = float(m.group(1))
    scale = 1_000_000 if m.group(2).upper() == "M" else 1_000
    return int(round(number * scale))


def board_hse(old_device: dict | None) -> dict:
    """从板级事实里取 HSE 候选：优先 crystals，其次 mcu.hse_hz。

    只认 MHz 级晶振（HSE 的典型范围）；32.768 kHz 的 LSE 不参与。
    多于一颗 MHz 级晶振时返回 PENDING 的理由——不猜哪颗接在 OSC_IN 上。
    """
    found = []
    for c in (old_device or {}).get("crystals") or []:
        hz = _hz_of(c.get("value"))
        if hz and hz >= 1_000_000:
            found.append({"designator": c.get("designator"), "value": c.get("value"), "hz": hz})
    if not found:
        hz = ((old_device or {}).get("mcu") or {}).get("hse_hz")
        if hz:
            found.append({"designator": None, "value": f"{int(hz)} Hz", "hz": int(hz)})
    if not found:
        return {"hz": None,
                "reason": "板级事实里没有晶振记录（crystals / mcu.hse_hz 都为空）"}

    unique = {x["hz"] for x in found}
    if len(unique) > 1:
        return {"hz": None, "candidates": found,
                "reason": "板上有 %d 种 MHz 级晶振，无法判定哪颗是 HSE：%s"
                          % (len(unique),
                             "、".join(f"{x['designator'] or '?'}={x['hz']}Hz" for x in found))}
    return {"hz": found[0]["hz"], "candidates": found, "reason": ""}


def check_crystal(constraints: dict, old_device: dict | None,
                  new_board: dict | None = None) -> dict:
    """板载晶振 vs 约束里的 HSE。

    晶振是网表/BOM 里的物理事实，HSE 是「设计以为板子上的晶振是多少」。
    两者不符时整套时钟树与所有波特率都建立在错的晶振上，且与手册常数无关：
    这是两份事实的比对，不需要任何页码证据。

    给了新板事实（--new）就以新板上的晶振为准——换晶振之后要核对的是新板。
    新板没有晶振记录时是 PENDING，不退回旧板猜。

    固件里的 HSE 不在这里比——它与约束的比对在「固件适配性」里；
    板载与约束一致时，三者一致是传递成立的；约束没写 HSE 时本判据 PENDING，
    而时钟判据同样 PENDING，不会出现「没人比过却签 PASS」。
    """
    source = new_board if new_board is not None else old_device
    prefix = "新板" if new_board is not None else "板载"
    board = board_hse(source)
    if board.get("hz") is None:
        return {"verdict": PENDING, "summary": f"{prefix}晶振无法判定", "detail": [],
                "reasons": [board.get("reason") or "板级事实里没有晶振"]}

    first = board["candidates"][0]
    label = first.get("designator") or "板载"
    detail = [f"{prefix}晶振 {label} = {first['value']}（{board['hz']} Hz）"]
    if new_board is not None:
        detail.append("晶振比对的依据是 --new 给的新板事实（迁移前旧板不参与）")

    want = (constraints.get("clock_requirements") or {}).get("hse_hz")
    if want is None:
        return {"verdict": PENDING, "summary": "约束没有声明 HSE",
                "detail": detail,
                "reasons": ["clock_requirements.hse_hz 为空：无法核对板载晶振与设计目标"]}

    if int(want) != board["hz"]:
        return {"verdict": FAIL, "summary": f"约束的 HSE 与{prefix}晶振不符",
                "detail": detail + [f"约束 HSE = {int(want)} Hz"],
                "reasons": [f"HSE 约束 {int(want)} Hz ≠ {prefix}晶振 {board['hz']} Hz："
                            "整套时钟树与所有波特率都建立在错的晶振上"]}

    return {"verdict": PASS, "summary": f"约束的 HSE 与{prefix}晶振一致",
            "detail": detail + [f"约束 HSE = {int(want)} Hz"], "reasons": []}


# ---------------------------------------------------------------- 引脚占用与复用

PIN_DATA_BY_FAMILY = {
    "STM32F407": REPO / "devices" / "evidence" / "STM32F407VGTx.pin-data.xml",
    "STM32F103": REPO / "devices" / "evidence" / "STM32F103C8Tx.pin-data.xml",
}


def _pin_capability_data(device: dict):
    name = (device.get("device") or "").upper()
    for family, path in PIN_DATA_BY_FAMILY.items():
        if name.startswith(family) and path.is_file():
            return pin_mod.load_pin_data(path)
    return None


def _load_af_map(device: dict) -> dict | None:
    """读器件文件指向的数据手册复用表（DS8626 Table 9），缺文件按无证据处理。"""
    rel = device.get("af_map")
    if not rel:
        return None
    path = Path(rel)
    if not path.is_absolute():
        path = REPO / path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _load_afio_remap(device: dict) -> dict | None:
    """读 F1 的 AFIO_MAPR 重映射证据（RM0008 Table 44-46）。"""
    rel = device.get("afio_remap")
    if not rel:
        return None
    path = Path(rel)
    if not path.is_absolute():
        path = REPO / path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def check_pins(constraints: dict, device: dict, board_facts: list | None = None) -> dict:
    """目标脚在旧板上是否已被占用；这颗片子能否把它复用成该信号。

    给了新板事实（--new）时以新板为准：迁移后要判的是「新板上这个脚接什么」，
    旧板只用来判断「这次改动有没有被声明」（见 check_board_change）。
    """
    mapping = constraints.get("pins_mapping") or []
    if not mapping:
        return {"verdict": PENDING, "summary": "未声明引脚映射",
                "detail": [], "reasons": ["constraints.pins_mapping 为空"]}

    if board_facts is None:
        board_facts = constraints.get("board_pins") or []
    board = {}
    for p in board_facts:
        key = pin_mod.canonical_pin(p.get("name"))
        if key and key not in board:
            # 官方 F103/F407 pin 表写 PA0-WKUP / PC13-TAMPER-RTC，约束使用 PA0 / PC13。
            board[key] = (p.get("net") or "")
    pin_data = _pin_capability_data(device)
    af_map = _load_af_map(device)
    problems: list[str] = []
    pending: list[str] = []
    detail: list[str] = []
    seen: dict[str, str] = {}

    for item in mapping:
        sig = item.get("signal")
        pin = item.get("target_pin")
        if not sig or not pin:
            pending.append("引脚映射条目缺 signal/target_pin")
            continue
        if pin in seen:
            problems.append(f"{pin} 同时分配给 {seen[pin]} 与 {sig}")
            continue
        seen[pin] = sig

        if pin not in board:
            pending.append(f"板级事实里没有 {pin}，无法判断它是否已被占用")
            continue
        old_net = (board.get(pin) or "").strip()
        expected = (item.get("board_net") or "").strip()
        if old_net and expected and old_net != expected:
            problems.append(f"{pin} 在板级事实里接的是 {old_net}，本次要接 {sig}（期望网络 {expected}）")
        elif old_net and not expected:
            problems.append(f"{pin} 已被 {old_net} 占用，约束没有声明它要换成什么")
        elif not old_net:
            pending.append(f"{pin} 在板级事实里未连线：要不要补线，不在已有事实里")

        if pin_data is None:
            pending.append(f"没有 {device.get('device')} 的官方引脚数据，无法核对 {sig}={pin}")
            continue
        cap = pin_mod.check(pin_data, sig, pin)
        if cap["ok"]:
            detail.append(f"{sig} = {pin}：{cap['reason']}")
        else:
            problems.append(cap["reason"])

        claimed_af = item.get("alt_function")
        hit = pin_mod.find_af(af_map, pin, sig) if af_map else None
        if claimed_af is not None:
            if af_map is None:
                pending.append(
                    f"约束给 {sig}={pin} 声明 AF{claimed_af}，但 {device.get('device')} 没有 AF 编号表，无法核对")
            elif hit is None:
                problems.append(
                    f"约束给 {sig}={pin} 声明 AF{claimed_af}，但数据手册 Table 9 里这个脚没有该复用功能")
            else:
                try:
                    claimed = int(claimed_af)
                except (TypeError, ValueError):
                    pending.append(f"{sig}={pin} 的 alt_function 不是整数：{claimed_af!r}")
                else:
                    if claimed != hit["af"]:
                        problems.append(
                            f"{sig}={pin} 的 alt_function 写 AF{claimed}，"
                            f"数据手册 Table 9 是 AF{hit['af']}（p.{hit.get('page')}）")
                    else:
                        detail.append(
                            f"{sig}={pin}：AF{claimed} 与 {hit.get('document')} "
                            f"{hit.get('table')} p.{hit.get('page')} 一致")
        elif hit is not None:
            detail.append(
                f"{sig}={pin}：数据手册复用编号 AF{hit['af']}（p.{hit.get('page')}）")

    if problems:
        return {"verdict": FAIL, "summary": "引脚占用/复用不成立",
                "detail": detail, "reasons": problems}
    if pending:
        return {"verdict": PENDING, "summary": "引脚判据缺输入",
                "detail": detail, "reasons": pending}
    return {"verdict": PASS, "summary": "引脚占用与复用均成立",
            "detail": detail, "reasons": []}


# ---------------------------------------------------------------- 固件适配性

def _sha256_file(path) -> str | None:
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def _resolve_build_path(constraints_path: Path, rel: str) -> Path:
    p = Path(rel)
    if p.is_absolute():
        return p
    for candidate in (constraints_path.parent / p, REPO / p):
        if candidate.is_file():
            return candidate
    return constraints_path.parent / p


def check_build_binding(constraints: dict, constraints_path: Path,
                        elf_path) -> dict:
    """ELF 与固件文件/构建清单的绑定。

    构建清单由构建脚本生成（记录固件/源码/ELF 的 SHA-256 与构建命令）。
    缺清单、缺 ELF、缺摘要 → PENDING；任一项摘要对不上 → FAIL。
    没有构建清单的 PASS 不允许出现——旧 ELF + 改过的 .ioc 会在这里被拦住。
    """
    if elf_path is None or not Path(elf_path).is_file():
        return {"verdict": PENDING, "summary": "没有 ELF，构建绑定未验证",
                "detail": [], "reasons": ["构建绑定需要 ELF 产物"]}
    build = constraints.get("build")
    if not isinstance(build, dict) or not build.get("manifest"):
        return {"verdict": PENDING, "summary": "未声明构建绑定清单",
                "detail": [], "reasons": ["constraints.build.manifest 缺失"]}
    manifest_path = _resolve_build_path(constraints_path, str(build["manifest"]))
    if not manifest_path.is_file():
        return {"verdict": PENDING, "summary": "构建绑定清单不存在",
                "detail": [], "reasons": [f"清单不存在：{manifest_path}"]}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {"verdict": PENDING, "summary": "构建绑定清单无法解析",
                "detail": [], "reasons": [f"{manifest_path}: {exc}"]}
    if not isinstance(manifest, dict):
        return {"verdict": PENDING, "summary": "构建绑定清单格式不对",
                "detail": [], "reasons": ["清单顶层不是对象"]}

    detail = [f"构建清单：{manifest_path}"]
    actual_elf = _sha256_file(elf_path)
    want_elf = ((manifest.get("elf") or {}).get("sha256") or "").strip()
    if not want_elf:
        return {"verdict": PENDING, "summary": "构建清单缺 ELF 摘要",
                "detail": detail, "reasons": ["manifest.elf.sha256 缺失"]}
    if actual_elf != want_elf:
        return {"verdict": FAIL, "summary": "ELF 与构建清单不一致",
                "detail": detail + [f"实际 ELF：{actual_elf[:12]}…", f"清单 ELF：{want_elf[:12]}…"],
                "reasons": ["ELF 摘要与构建清单不一致：可能用了旧 ELF，或清单不是这次构建的"]}

    rel = (constraints.get("firmware") or {}).get("pins")
    if not rel:
        return {"verdict": PENDING, "summary": "约束没有固件文件，无法核对构建绑定",
                "detail": detail, "reasons": ["constraints.firmware.pins 缺失"]}
    fw_path = Path(rel)
    if not fw_path.is_absolute():
        fw_path = (constraints_path.parent / fw_path).resolve()
    actual_fw = _sha256_file(fw_path)
    want_fw = ((manifest.get("firmware") or {}).get("sha256") or "").strip()
    if not want_fw:
        return {"verdict": PENDING, "summary": "构建清单缺固件摘要",
                "detail": detail, "reasons": ["manifest.firmware.sha256 缺失"]}
    if actual_fw != want_fw:
        return {"verdict": FAIL, "summary": "固件文件与构建清单不一致",
                "detail": detail + [f"实际固件：{actual_fw[:12] if actual_fw else '<无>'}…",
                                    f"清单固件：{want_fw[:12]}…"],
                "reasons": ["固件摘要与构建清单不一致：固件文件改过但 ELF 没重编，或清单不是这次构建的"]}

    source_items = manifest.get("sources")
    if not isinstance(source_items, list) or not source_items:
        return {"verdict": PENDING, "summary": "构建清单缺源码摘要",
                "detail": detail, "reasons": ["manifest.sources 为空或缺失"]}
    for item in source_items:
        if not isinstance(item, dict) or not item.get("path") or not item.get("sha256"):
            return {"verdict": PENDING, "summary": "构建清单的源码条目缺字段",
                    "detail": detail,
                    "reasons": ["manifest.sources 的条目必须同时有 path 与 sha256"]}
    linker = manifest.get("linker")
    if linker is not None:
        if not isinstance(linker, dict) or not linker.get("path") or not linker.get("sha256"):
            return {"verdict": PENDING, "summary": "构建清单的链接脚本条目缺字段",
                    "detail": detail,
                    "reasons": ["manifest.linker 必须同时有 path 与 sha256"]}
    for item in list(source_items) + ([linker] if linker is not None else []):
        src = Path(item["path"])
        if not src.is_absolute():
            src = REPO / src
        actual = _sha256_file(src)
        if actual is None:
            return {"verdict": PENDING, "summary": "构建清单里的源码文件不存在",
                    "detail": detail, "reasons": [f"清单列出的源码不存在：{src}"]}
        if actual != item["sha256"]:
            return {"verdict": FAIL, "summary": "构建源码与清单不一致",
                    "detail": detail + [f"源码：{item['path']}",
                                        f"实际：{actual[:12]}…  清单：{item['sha256'][:12]}…"],
                    "reasons": [f"构建输入已变：{item['path']}"]}

    detail.append(f"ELF SHA-256：{actual_elf[:12]}…")
    detail.append(f"固件 SHA-256：{actual_fw[:12]}…")
    return {"verdict": PASS, "summary": "ELF 与固件/构建清单绑定一致",
            "detail": detail, "reasons": []}


def _load_irq_dma(device: dict) -> dict | None:
    rel = device.get("irq_dma")
    if not rel:
        return None
    path = Path(rel)
    if not path.is_absolute():
        path = REPO / path
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def check_irq_dma(info: dict, device: dict) -> dict:
    """固件声明的 IRQ/DMA 是否在目标器件上有带页码的证据。

    IRQ 名不在目标器件向量表 → FAIL；DMA 句柄的 controller/stream/channel 与
    目标器件的 DMA 请求映射不符 → FAIL；没有该外设的 DMA 映射证据 → PENDING。
    """
    irqs = info.get("irqs") or []
    dma = info.get("dma") or []
    unmapped = info.get("dma_unmapped") or []
    if not irqs and not dma and not unmapped:
        return {"detail": ["固件未声明中断/DMA，未比对"], "problems": [], "pending": []}
    data = _load_irq_dma(device)
    if data is None:
        return {"detail": [], "problems": [],
                "pending": ["器件缺少 IRQ/DMA 证据文件：无法核对固件里的中断/DMA"]}
    interrupts = data.get("interrupts") or {}
    system = set(data.get("system_interrupts") or [])
    dma_map = data.get("dma") or {}
    src = data.get("source") or {}
    doc = src.get("document") or "reference manual"
    detail, problems, pending = [], [], []

    for irq in irqs:
        name = irq[:-5] if irq.endswith("_IRQn") else irq
        if name in system:
            detail.append(f"IRQ {irq}：内核系统异常，目标器件适用")
        elif name in interrupts:
            e = interrupts[name]
            detail.append(f"IRQ {irq}：目标器件 IRQ {e.get('irq')}（{e.get('doc')} {e.get('table')} p.{e.get('page')}）")
        else:
            problems.append(
                f"固件声明中断 {irq} 不在目标器件 {device.get('device')} 的向量表里（{doc}）")

    for item in dma:
        request = item.get("request") or ""
        entries = dma_map.get(request)
        if not entries:
            pending.append(f"DMA 请求 {request} 没有目标器件的映射证据（{doc}），无法判定")
            continue
        target_uses_streams = any(e.get("stream") is not None for e in entries)
        if target_uses_streams:
            if item.get("stream") is None and item.get("channel") is None:
                pending.append(f"DMA 请求 {request} 缺 stream/channel 证据，无法判定")
                continue
            if item.get("stream") is not None and item.get("channel") is None:
                pending.append(f"DMA 请求 {request} 缺 stream 对应的 channel 证据，无法判定")
                continue
        elif item.get("channel") is None:
            pending.append(f"DMA 请求 {request} 缺 channel 证据，无法判定")
            continue
        if target_uses_streams and item.get("stream") is None:
            ok, why = False, "目标器件需要 stream+channel，固件只给了 channel"
        elif not target_uses_streams and item.get("stream") is not None:
            ok, why = False, "目标器件只有 channel，固件给的却是 stream 映射"
        else:
            ok = False
            for e in entries:
                if e.get("controller") != item.get("controller"):
                    continue
                if target_uses_streams and e.get("stream") != item.get("stream"):
                    continue
                if e.get("channel") is not None and e.get("channel") != item.get("channel"):
                    continue
                ok = True
                break
            why = "" if ok else "controller/stream/channel 与目标器件映射不符"
        if ok:
            e = next(e for e in entries if e.get("controller") == item.get("controller")
                     and (not target_uses_streams or e.get("stream") == item.get("stream"))
                     and (e.get("channel") is None or e.get("channel") == item.get("channel")))
            detail.append(f"DMA {request}：固件 {item.get('controller')}"
                          f"{' stream ' + str(item.get('stream')) if item.get('stream') is not None else ''}"
                          f"{' channel ' + str(item.get('channel')) if item.get('channel') is not None else ''}"
                          f" 与目标一致（{e.get('doc')} {e.get('table')} p.{e.get('page')}）")
        else:
            allowed = "；".join(
                f"{e.get('controller')}"
                f"{' stream ' + str(e.get('stream')) if e.get('stream') is not None else ''}"
                f"{' channel ' + str(e.get('channel')) if e.get('channel') is not None else ''}"
                for e in entries)
            problems.append(f"DMA 映射 {request}：{why}（目标允许：{allowed}）")
    for request in unmapped:
        pending.append(f".ioc 声明了 DMA 请求 {request}，但没有实例/通道映射，无法判定")
    return {"detail": detail, "problems": problems, "pending": pending}

def _declares_clock(c: dict) -> bool:
    pll = c.get("pll") or {}
    return any([c.get("hse_hz"), c.get("sysclk_hz"), pll.get("m"), pll.get("n"),
                c.get("ahb_prescaler"), c.get("apb1_prescaler"), c.get("apb2_prescaler")])


def _compare_clock(fw_clock: dict | None, c: dict,
                   problems: list[str], detail: list[str], pending: list[str]) -> None:
    """约束里的时钟目标 vs 固件里声明的时钟配置（三方对账的第一、二方）。"""
    if not _declares_clock(c):
        if fw_clock and (fw_clock.get("pll") or {}).get("m"):
            detail.append("提示：约束未声明时钟目标，固件时钟配置未比对")
        return
    if not fw_clock or not (fw_clock.get("pll") or {}).get("m"):
        pending.append("约束声明了时钟目标，但固件里抽不到时钟配置"
                       "（.ioc 的 RCC.* / C 的 RCC_PLLCFGR 赋值）")
        return

    pll, req = fw_clock.get("pll") or {}, c.get("pll") or {}
    pairs = [
        ("HSE", fw_clock.get("hse_hz"), c.get("hse_hz"), " Hz"),
        ("PLL_M", pll.get("m"), req.get("m"), ""),
        ("PLL_N", pll.get("n"), req.get("n"), ""),
        ("PLL_P", pll.get("p"), req.get("p"), ""),
        ("PLL_Q", pll.get("q"), req.get("q"), ""),
        ("AHB 分频", fw_clock.get("ahb_prescaler"), c.get("ahb_prescaler"), ""),
        ("APB1 分频", fw_clock.get("apb1_prescaler"), c.get("apb1_prescaler"), ""),
        ("APB2 分频", fw_clock.get("apb2_prescaler"), c.get("apb2_prescaler"), ""),
    ]
    for label, got, want, unit in pairs:
        if got is None or want is None:
            continue
        if int(got) != int(want):
            problems.append(f"{label}：固件 {got}{unit} ≠ 约束 {want}{unit}")
        else:
            detail.append(f"{label}：固件 {got}{unit} 与约束一致")

    # .ioc 里的派生频率必须能被 HSE/M/N/P 复算出来，否则是配置过期或自相矛盾。
    if fw_clock.get("source") == "ioc" and fw_clock.get("hse_hz") \
            and pll.get("m") and pll.get("n") and pll.get("p"):
        hse, m, n, p = int(fw_clock["hse_hz"]), int(pll["m"]), int(pll["n"]), int(pll["p"])
        if hse % m:
            problems.append(f".ioc 自相矛盾：HSE {hse} Hz 不能被 PLLM {m} 整除")
            return
        vco_in = hse // m
        vco_out = vco_in * n
        sysclk = vco_out // p if vco_out % p == 0 else None
        checks = [
            ("VCOInputFreq_Value", fw_clock.get("vco_in_hz"), vco_in),
            ("VCOOutputFreq_Value", fw_clock.get("vco_out_hz"), vco_out),
            ("SYSCLKFreq_VALUE", fw_clock.get("sysclk_hz"), sysclk),
        ]
        ahb = fw_clock.get("ahb_prescaler")
        if sysclk and ahb:
            hclk = sysclk // int(ahb)
            checks.append(("AHBFreq_Value", fw_clock.get("hclk_hz"), hclk))
            if fw_clock.get("apb1_prescaler"):
                checks.append(("APB1Freq_Value", fw_clock.get("pclk1_hz"),
                               hclk // int(fw_clock["apb1_prescaler"])))
            if fw_clock.get("apb2_prescaler"):
                checks.append(("APB2Freq_Value", fw_clock.get("pclk2_hz"),
                               hclk // int(fw_clock["apb2_prescaler"])))
        if pll.get("q"):
            checks.append(("PLLQCLKFreq_Value", fw_clock.get("pll48_hz"),
                           vco_out // int(pll["q"])))
        for label, declared, computed in checks:
            if declared is None or computed is None:
                continue
            if int(declared) != int(computed):
                problems.append(f".ioc 自相矛盾：{label} 声明 {declared} Hz，"
                                f"按 HSE/M/N/P 复算是 {computed} Hz")
            else:
                detail.append(f".ioc 自洽：{label} = {computed} Hz")


def _compare_can(fw_clock: dict | None, fw_can: dict | None, c: dict,
                 problems: list[str], detail: list[str], pending: list[str]) -> bool:
    """固件里声明的 CAN 位时序 vs 约束里的 CAN 目标。返回是否真的比对过。"""
    req = c.get("can_bit_timing") or {}
    baud = req.get("baudrate_bps")
    if not baud:
        if fw_can:
            detail.append("提示：固件声明了 CAN 配置，但约束未声明 CAN 波特率")
        return False
    if not fw_can:
        detail.append("提示：固件未声明 CAN 配置，波特率未比对（不作为匹配证据）")
        return False

    inst = "CAN1" if "CAN1" in fw_can else next(iter(fw_can))
    got = fw_can[inst]
    psc, bs1, bs2 = got.get("prescaler"), got.get("bs1_tq"), got.get("bs2_tq")
    if None in (psc, bs1, bs2):
        pending.append(f"固件 {inst} 配置不完整（prescaler/BS1/BS2 有缺），无法复算波特率")
        return True
    f_can = (fw_clock or {}).get("pclk1_hz")
    if not f_can:
        pending.append("固件声明了 CAN 配置，但抽不到 APB1 时钟，无法复算波特率")
        return True

    total_tq = 1 + int(bs1) + int(bs2)
    actual = int(f_can) / (int(psc) * total_tq)
    if abs(actual - int(baud)) > 1.0:
        problems.append(f"CAN 波特率：固件 {actual:.0f} bps ≠ 约束 {baud} bps"
                        f"（prescaler={psc} BS1={bs1} BS2={bs2} @ {int(f_can)} Hz）")
    else:
        detail.append(f"CAN 波特率：固件 {actual:.0f} bps 与约束一致")

    declared = got.get("baudrate_bps")
    if declared and abs(actual - int(declared)) > 1.0:
        problems.append(f"固件自相矛盾：按 prescaler/BS1/BS2 复算 {actual:.0f} bps，"
                        f"但 .ioc 声明 {declared} bps")

    sample = (1 + int(bs1)) / total_tq * 100.0
    target = req.get("sample_point_pct")
    if target is None:
        detail.append(f"提示：固件采样点 {sample:.2f}%"
                      "（约束未设目标；87.5% 是惯例，不是硬限）")
    elif abs(sample - float(target)) > 2.5:
        problems.append(f"CAN 采样点：固件 {sample:.2f}% 偏离约束目标 {target}%"
                        "（容差 2.5 个百分点）")
    else:
        detail.append(f"CAN 采样点：固件 {sample:.2f}% 在约束目标 {target}% 的容差内")
    return True


def _check_firmware_af(info: dict, mapping: list[dict], device: dict,
                       detail: list[str], problems: list[str]) -> None:
    """核对 C 引脚表第三列的 AF 编号；.ioc 的 AF 要从 SH 后的实际信号查表。

    F407 的引脚复用由 GPIOx_AFRH/L 的 AF0–AF15 选择，DS8626 Table 9 是唯一依据。
    F103 没有 AF 编号列（重映射走 AFIO_MAPR，见 _check_afio_remap）。
    """
    af_map = _load_af_map(device)
    if af_map is None:
        return
    fw_af = {pin_mod.normalize(sig): af for sig, af in (info.get("pin_af") or {}).items()}
    for item in mapping:
        sig, pin = item.get("signal"), item.get("target_pin")
        if not sig or not pin:
            continue
        if info["signals"].get(pin_mod.normalize(sig)) != pin:
            continue
        hit = pin_mod.find_af(af_map, pin, sig)
        if hit is None:
            if sig in fw_af:
                detail.append(f"AF 编号：{sig}={pin} 不在 Table 9 的复用功能里（模拟/非 AF 脚），未比对 AF{fw_af[sig]}")
            continue
        actual = fw_af.get(pin_mod.normalize(sig))
        if actual is None:
            if info.get("format") == "ioc":
                detail.append(
                    f"AF 编号：{sig}={pin} 在 .ioc 里只声明信号；数据手册 Table 9 对应 "
                    f"AF{hit['af']}（p.{hit.get('page')}）")
            continue
        if actual != hit["af"]:
            problems.append(
                f"固件把 {sig}={pin} 配成 AF{actual}，数据手册 Table 9 要求 AF{hit['af']}（p.{hit.get('page')}）")
        else:
            detail.append(
                f"AF 编号：{sig}={pin} 固件声明 AF{actual} 与数据手册 Table 9 p.{hit.get('page')} 一致")


def _check_afio_remap(info: dict, mapping: list[dict], device: dict,
                      detail: list[str], problems: list[str], pending: list[str]) -> None:
    """核对 F103 的 TIM1–TIM4 重映射选择器是否与固件引脚表相容。

    选择器来自 RM0008 Rev 21 AFIO_MAPR.TIMx_REMAP 位段。一个定时器的多个通道
    必须由同一个选择器同时路由到声明的所有脚；C 固件若调用 HAL 重映射宏，还必须
    与引脚表一致。F103 没有 AF0–15 这样的编号可填。
    """
    remap = _load_afio_remap(device)
    if remap is None:
        return
    by_timer: dict[str, list[tuple[str, str]]] = {}
    for item in mapping:
        sig, pin = item.get("signal"), item.get("target_pin")
        m = re.match(r"^(TIM[1-4])_", str(sig or "").upper())
        if not m or not pin:
            continue
        by_timer.setdefault(m.group(1), []).append((sig.upper(), pin))
    explicit_all = info.get("afio_remap") or {}
    for timer, pairs in sorted(by_timer.items()):
        entry = (remap.get("timers") or {}).get(timer)
        if not entry:
            pending.append(f"目标器件缺 {timer} 重映射证据，无法核对 {', '.join(s for s, _ in pairs)}")
            continue
        doc = entry.get("document") or remap.get("document") or "RM0008"
        selectors = entry.get("selectors") or {}
        candidates = []
        for selector, spec in selectors.items():
            pins = spec.get("pins") or {}
            if all(pin_mod.canonical_pin(pins.get(sig)) == pin_mod.canonical_pin(pin)
                   for sig, pin in pairs):
                candidates.append(str(selector))
        expr = "；".join(f"{sig}={pin}" for sig, pin in pairs)
        if not candidates:
            problems.append(
                f"{timer} 重映射不一致：{expr} 不能由 AFIO_MAPR.{timer}_REMAP 的同一个选择器路由"
                f"（{doc} {entry.get('table')} p.{entry.get('page')}）")
            continue
        explicit = explicit_all.get(timer)
        if explicit is not None:
            if str(explicit) not in candidates:
                problems.append(
                    f"固件 HAL 宏把 {timer}_REMAP 设为 {explicit}，但引脚表 {expr} 只与选择器 "
                    f"{'/'.join(candidates)} 相容")
            else:
                detail.append(
                    f"{timer} 重映射：AFIO_MAPR.{timer}_REMAP={explicit} 与 {expr} 一致"
                    f"（{doc} {entry.get('table')} p.{entry.get('page')}）")
        else:
            detail.append(
                f"{timer} 重映射：{expr} 与选择器 {'/'.join(candidates)} 相容"
                f"（{doc} {entry.get('table')} p.{entry.get('page')}）")


def check_firmware(constraints: dict, constraints_path: Path, device: dict,
                   elf_path=None) -> dict:
    """固件声明的引脚、时钟、CAN 是否与约束一致。

    引脚是必要面；时钟是必要面（约束声明了就必须能在固件里看到）；
    CAN 只在固件真的声明了 CAN 配置时才硬比对——没启用 CAN 不等于不匹配，
    但报告里要写明「未比对」，不能当成匹配证据。
    """
    fw = constraints.get("firmware") or {}
    rel = fw.get("pins")
    if not rel:
        return {"verdict": PENDING, "summary": "未声明固件引脚配置",
                "detail": [], "reasons": ["constraints.firmware.pins 为空"]}

    path = Path(rel)
    if not path.is_absolute():
        path = (constraints_path.parent / path).resolve()
    if not path.is_file():
        return {"verdict": PENDING, "summary": "固件引脚配置不存在",
                "detail": [], "reasons": [str(path)]}
    try:
        info = fw_pins_mod.extract(path)
    except Exception as exc:  # 解析失败是缺输入，不是证伪
        return {"verdict": PENDING, "summary": "固件引脚配置无法解析",
                "detail": [], "reasons": [str(exc)]}
    if not info["pins"]:
        return {"verdict": PENDING, "summary": "固件里没有可识别的引脚配置",
                "detail": [], "reasons": [str(path)]}

    mapping = constraints.get("pins_mapping") or []
    target = ((constraints.get("target_mcu_model") or {}).get("part_number") or "").strip()
    problems: list[str] = []
    detail: list[str] = []
    pending: list[str] = []

    # 可选：STM32F10x SPL 的时钟配置在独立的 system_stm32f10x.c；主 C 文件没有
    # RCC_PLLCFGR 赋值。只有约束显式声明 clock_source 才读它，不猜同目录文件。
    clock_source = fw.get("clock_source")
    if isinstance(clock_source, str) and clock_source.strip():
        cp = Path(clock_source)
        if not cp.is_absolute():
            cp = (constraints_path.parent / cp).resolve()
        if not cp.is_file():
            pending.append(f"固件时钟来源文件不存在：{cp}")
        else:
            try:
                source_text = cp.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                pending.append(f"固件时钟来源文件读不出来：{cp}: {exc}")
            else:
                spl_clock = fw_pins_mod._clock_from_spl_system(source_text)
                if spl_clock and (not info.get("clock")
                                  or not (info["clock"].get("pll") or {}).get("m")):
                    info["clock"] = spl_clock
                    pll = spl_clock.get("pll") or {}
                    detail.append(
                        f"SPL 时钟声明来自 {cp.name}：SetSysClockTo72 "
                        f"M={pll.get('m')}, N={pll.get('n')}, SYSCLK={spl_clock.get('sysclk_hz')} Hz")
                elif not spl_clock:
                    pending.append(f"固件时钟来源文件未识别出 SPL 72MHz 配置：{cp}")

    fw_mcu = info.get("mcu")
    if fw_mcu and target:
        if fw_pins_mod.normalize_mcu(fw_mcu) != fw_pins_mod.normalize_mcu(target):
            problems.append(f"固件编译目标是 {fw_mcu}，约束目标是 {target}")

    for item in mapping:
        sig = item.get("signal")
        pin = item.get("target_pin")
        if not sig or not pin:
            continue
        canon = pin_mod.normalize(sig)
        fw_pin = info["signals"].get(canon)
        if fw_pin is None:
            problems.append(f"固件里没有把 {sig} 配到任何引脚，约束却声明它在 {pin}")
            continue
        if fw_pin != pin:
            problems.append(f"固件把 {sig} 配在 {fw_pin}，约束声明在 {pin}")
        else:
            detail.append(f"{sig} = {pin}：固件一致")
        assigned = info.get("pin_signals", {}).get(pin) or []
        assigned_canon = {pin_mod.normalize(x) for x in assigned}
        if not assigned_canon and info["pins"].get(pin):
            assigned_canon = {pin_mod.normalize(info["pins"][pin])}
        if assigned_canon and canon not in assigned_canon:
            problems.append(f"固件把 {pin} 配成 {'/'.join(assigned)}，与约束的 {sig} 冲突")

    _check_firmware_af(info, mapping, device, detail, problems)
    _check_afio_remap(info, mapping, device, detail, problems, pending)

    clock_req = constraints.get("clock_requirements") or {}
    _compare_clock(info.get("clock"), clock_req, problems, detail, pending)
    can_checked = _compare_can(info.get("clock"), info.get("can"), clock_req,
                               problems, detail, pending)
    irq_dma = check_irq_dma(info, device)
    detail += irq_dma["detail"]
    problems += irq_dma["problems"]
    pending += irq_dma["pending"]

    had_problems = bool(problems)
    had_pending = list(pending)
    binding = {"verdict": None, "summary": "", "detail": [], "reasons": []}
    if elf_path is not None and Path(elf_path).is_file():
        binding = check_build_binding(constraints, constraints_path, elf_path)
        detail += binding["detail"]
        if binding["verdict"] == FAIL:
            problems.extend(binding["reasons"])
        elif binding["verdict"] == PENDING:
            pending.extend(binding["reasons"])
        if binding["verdict"] != PASS:
            detail += [f"构建绑定：{r}" for r in binding["reasons"]]
    else:
        detail.append("构建绑定未验证（没有 ELF）")

    if problems:
        summary = "固件与构建清单不一致" if (
            binding["verdict"] == FAIL and not had_problems) else "固件与约束不一致"
        return {"verdict": FAIL, "summary": summary,
                "detail": detail, "reasons": problems}
    if pending:
        summary = (binding["summary"] if binding["verdict"] == PENDING and not had_pending
                   else "固件侧缺输入，无法判定")
        return {"verdict": PENDING, "summary": summary,
                "detail": detail, "reasons": pending}
    if not mapping:
        return {"verdict": PENDING, "summary": "约束没有引脚映射，固件无从对照",
                "detail": detail, "reasons": []}
    summary = ("固件引脚、时钟与 CAN 配置均与约束一致" if can_checked
               else "固件引脚与时钟配置均与约束一致（CAN 未比对）")
    if binding["verdict"] == PASS:
        summary += "，ELF 与固件构建绑定一致"
    return {"verdict": PASS, "summary": summary,
            "detail": detail, "reasons": []}


# ---------------------------------------------------------------- 旧板 → 新板

_PIN_NAME_RE = re.compile(r"^(P[A-K]\d+)")


def _pin_name(name) -> str:
    text = str(name or "").strip().upper()
    m = _PIN_NAME_RE.match(text)
    return m.group(1) if m else text


def _board_map(pins: list | None) -> dict:
    """把 [{name, net}] 变成 {规范引脚名: 网络}；同名只留第一条（网表可能有重复符号脚）。"""
    out: dict[str, str] = {}
    for p in pins or []:
        name = _pin_name(p.get("name"))
        if not name or name in out:
            continue
        out[name] = (p.get("net") or "").strip()
    return out


def check_board_change(constraints: dict, old_device: dict | None, new_board: dict | None) -> dict:
    """旧板 → 新板：板级连接变了没有；变了的是不是都声明了；新板网络与声明是否一致。"""
    if not new_board:
        return {"verdict": PENDING, "summary": "没有新板事实",
                "detail": [], "reasons": ["未提供 --new，或文件不存在/无法解析"]}

    prov = new_board.get("_provenance") or {}
    kind = prov.get("kind")
    if not kind:
        return {"verdict": PENDING, "summary": "新板事实未声明来源",
                "detail": [],
                "reasons": ["new_board._provenance.kind 缺失（project / synthetic）"]}

    if kind not in ("project", "synthetic"):
        return {"verdict": PENDING, "summary": f"未知的新板来源类型：{kind}",
                "detail": [], "reasons": ["只认识 project / synthetic"]}

    decl = constraints.get("new_source")
    if decl is None:
        return {"verdict": PENDING, "summary": "未声明新板事实来源",
                "detail": [f"文件实际：{kind}"],
                "reasons": ["constraints.new_source 缺失：给了 --new 就必须声明"
                            "它引用的是哪次快照 / 哪种事实"]}
    if not isinstance(decl, dict):
        return {"verdict": PENDING, "summary": "新板事实来源声明格式不对",
                "detail": [f"文件实际：{kind}"],
                "reasons": ["constraints.new_source 必须是对象"]}
    decl_kind = decl.get("kind")
    detail: list[str] = [f"约束声明：{decl_kind or '<空>'}", f"文件实际：{kind}"]
    if not decl_kind:
        return {"verdict": PENDING, "summary": "新板事实来源声明不完整",
                "detail": detail, "reasons": ["new_source.kind 缺失"]}
    if decl_kind != kind:
        return {"verdict": FAIL, "summary": "新板事实来源类型与声明不一致",
                "detail": detail,
                "reasons": [f"约束按 {decl_kind} 引用，文件却是 {kind}"]}
    if kind == "project":
        want = (decl.get("enet_sha256") or "").strip()
        got = (prov.get("enet_sha256") or "").strip()
        detail += [f"声明摘要：{want[:12] or '<空>'}…", f"文件摘要：{got[:12] or '<空>'}…"]
        if not want or not got:
            return {"verdict": PENDING, "summary": "缺少工程快照摘要，无法确认新板事实",
                    "detail": detail, "reasons": ["new_source.enet_sha256 缺失"]}
        if want != got:
            return {"verdict": FAIL, "summary": "新板事实与声明的工程快照不一致",
                    "detail": detail,
                    "reasons": ["sha256 不同：新板事实可能过期，或导出的是另一版工程"]}
    elif kind == "synthetic":
        detail.append("新板事实声明为 synthetic：结论只对这份合成事实成立")

    old = _board_map((old_device or {}).get("board_pins"))
    new = _board_map(new_board.get("board_pins"))
    if not old:
        return {"verdict": PENDING, "summary": "旧板缺少完整引脚表",
                "detail": detail,
                "reasons": ["old_device.board_pins 为空：网表 diff 需要完整旧板事实"
                            "（tools/enet_facts.py 生成）"]}
    if not new:
        return {"verdict": PENDING, "summary": "新板事实里没有引脚表",
                "detail": detail, "reasons": ["new_board.board_pins 为空"]}

    declared_target = {}
    declared_old = set()
    for item in constraints.get("pins_mapping") or []:
        pin = _pin_name(item.get("target_pin"))
        if pin:
            declared_target[pin] = item
        prev = _pin_name(item.get("previous_pin"))
        if prev:
            declared_old.add(prev)

    problems: list[str] = []
    changes: list[dict] = []
    for pin in sorted(set(old) | set(new)):
        a, b = old.get(pin), new.get(pin)
        if a == b:
            continue
        item = declared_target.get(pin)
        is_declared = item is not None or pin in declared_old
        changes.append({"pin": pin, "old_net": a or "", "new_net": b or "",
                        "declared": is_declared,
                        "change_kind": (item or {}).get("change_kind")})
        label = f"{pin}：{a or '<未连线>'} → {b or '<未连线>'}"
        if not is_declared:
            problems.append(f"{label}：板子改了，但 constraints.pins_mapping 没有声明这个变化")
        else:
            detail.append(f"{label}（已声明）")

    for pin, item in declared_target.items():
        if pin not in new:
            problems.append(f"{pin}：新板事实里没有这个脚")
            continue
        got = new.get(pin) or ""
        want = (item.get("board_net") or "").strip()
        if want and got != want:
            problems.append(f"{pin}：新板接的是 {got or '<未连线>'}，约束要求 {want}")
        elif want:
            detail.append(f"{pin}：新板网络 {got} 与约束一致")

    if problems:
        return {"verdict": FAIL, "summary": "旧板 → 新板的变化没有被约束覆盖",
                "detail": detail, "reasons": problems, "changes": changes}
    return {"verdict": PASS,
            "summary": "旧板 → 新板无变化" if not changes else "旧板 → 新板的变化均已声明",
            "detail": detail, "reasons": [], "changes": changes}


# ---------------------------------------------------------------- 汇总

def run(constraints_path: Path, old_path: Path | None,
        elf_path: Path | None, device_path: Path,
        new_path: Path | None = None) -> dict:
    constraints = json.loads(constraints_path.read_text(encoding="utf-8"))
    device = json.loads(device_path.read_text(encoding="utf-8"))

    new_board = None
    new_error = None
    if new_path is not None:
        new_file = Path(new_path)
        if not new_file.is_file():
            new_error = f"文件不存在：{new_path}"
        else:
            try:
                loaded = json.loads(new_file.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                new_error = f"无法解析：{new_path}（{exc}）"
            else:
                if isinstance(loaded, dict):
                    new_board = loaded
                else:
                    new_error = f"顶层不是 JSON 对象：{new_path}"

    stages = []

    # 1. 型号
    old_device = None
    old_error = None
    if old_path is not None:
        old_file = Path(old_path)
        if not old_file.is_file():
            old_error = f"文件不存在：{old_path}"
        else:
            try:
                loaded = json.loads(old_file.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                old_error = f"无法解析：{old_path}（{exc}）"
            else:
                if isinstance(loaded, dict):
                    old_device = loaded
                else:
                    old_error = f"顶层不是 JSON 对象：{old_path}"

    model_board = new_board if new_board is not None else old_device
    if model_board is not None:
        m = check_model(constraints, old_device, new_board)
        stages.append({"stage": "型号一致性", **m})
    else:
        reason = f"未提供或不存在：{old_path or '（未提供）'}"
        if old_error:
            reason += f"（{old_error}）"
        stages.append({"stage": "型号一致性", "verdict": PENDING,
                       "summary": "没有旧硬件描述文件",
                       "detail": [], "reasons": [reason]})

    # 前置阻断：型号错配说明数据源还停在旧芯片，后面的计算全是无效分析，直接跳过。
    if stages[-1]["verdict"] == FAIL:
        skip = ["旧板事实来源", "板载晶振"]
        if new_path is not None:
            skip.append("旧板→新板变化")
        skip += ["引脚占用与复用", "固件适配性", "时钟与 CAN 位时序", "固件体积"]
        for name in skip:
            stages.append({"stage": name, "verdict": PENDING, "skipped": True,
                           "summary": "前置型号校验失败，未执行",
                           "detail": [], "reasons": []})
        return {
            "verdict": FAIL,
            "constraints": str(constraints_path),
            "old_device": str(old_path) if old_path else None,
            "new_board": str(new_path) if new_path else None,
            "elf": str(elf_path) if elf_path else None,
            "device_file": str(device_path),
            "stages": stages,
            "migration": {"requested": new_path is not None, "verdict": PENDING,
                          "reason": "前置型号校验失败，迁移结论不成立"},
            "board_change": [],
        }

    # 2. 旧板事实来源
    stages.append({"stage": "旧板事实来源", **check_old_source(constraints, old_device)})

    # 3. 板载晶振：板级事实里的晶振 vs 约束里的 HSE
    stages.append({"stage": "板载晶振",
                   **check_crystal(constraints, old_device, new_board)})

    # 4. 旧板 → 新板变化（只有给了新板事实才执行）
    board_change: list[dict] = []
    if new_path is not None:
        if new_board is None:
            stages.append({"stage": "旧板→新板变化", "verdict": PENDING,
                           "summary": "新板网表无法读取", "detail": [],
                           "reasons": [new_error or f"新板网表无法读取：{new_path}"]})
        else:
            change = check_board_change(constraints, old_device, new_board)
            board_change = change.pop("changes", [])
            stages.append({"stage": "旧板→新板变化", **change})

    # 5. 引脚占用与复用：以最新已知的板级事实为准（给了新板就用新板；
    #    没给新板时优先用 old_device 的完整网表，而不是 constraints 里的 6 条摘录）
    board_facts = ((new_board.get("board_pins") or None) if new_board
                   else ((old_device or {}).get("board_pins") or None))
    stages.append({"stage": "引脚占用与复用", **check_pins(constraints, device, board_facts)})

    # 6. 固件适配性
    stages.append({"stage": "固件适配性",
                   **check_firmware(constraints, constraints_path, device, elf_path)})

    # 7. 时钟
    c = clock_mod.evaluate(constraints, device)
    stages.append({
        "stage": "时钟与 CAN 位时序",
        "verdict": c["verdict"],
        "summary": _clock_summary(c),
        "detail": [f"{x['name']}：{x['detail']}" for x in c.get("checks", [])],
        "reasons": c.get("reasons", []),
    })

    # 8. 体积
    if elf_path and elf_path.is_file():
        s = size_mod.evaluate(elf_path, device, constraints)
        comp = s.get("computed") or {}
        det = []
        if comp:
            det.append(f"Flash 已用 {comp['flash']['used_bytes']} B / 容量 {comp['flash']['capacity_bytes']} B")
            det.append(f"RAM   已用 {comp['ram']['used_bytes']} B / 容量 {comp['ram']['capacity_bytes']} B")
        stages.append({
            "stage": "固件体积",
            "verdict": s["verdict"],
            "summary": "已测量" if comp else "无法测量",
            "detail": det,
            "reasons": s.get("reasons", []) + s.get("warnings", []),
        })
    else:
        stages.append({"stage": "固件体积", "verdict": PENDING,
                       "summary": "没有可测量的 ELF",
                       "detail": [], "reasons": [f"未提供或不存在：{elf_path}"]})

    # 总判决：只统计真正执行过的环节
    active = [s for s in stages if not s.get("skipped")]
    worst = max((s["verdict"] for s in active), key=lambda v: RANK[v])

    if new_path is None:
        migration = {"requested": False, "verdict": PENDING,
                     "reason": "未提供新板网表（--new）：本次只校验约束方案，不构成迁移结论"}
    elif new_board is None:
        migration = {"requested": True, "verdict": PENDING,
                     "reason": f"新板网表无法读取：{new_error or new_path}"}
    else:
        stage = next((s for s in stages if s["stage"] == "旧板→新板变化"), None)
        if stage is None:
            migration = {"requested": True, "verdict": PENDING,
                         "reason": f"新板网表无法读取：{new_path}"}
        else:
            migration = {"requested": True, "verdict": stage["verdict"],
                         "reason": stage["summary"]}

    return {
        "verdict": worst,
        "constraints": str(constraints_path),
        "old_device": str(old_path) if old_path else None,
        "new_board": str(new_path) if new_path else None,
        "elf": str(elf_path) if elf_path else None,
        "device_file": str(device_path),
        "stages": stages,
        "migration": migration,
        "board_change": board_change,
    }


def _clock_summary(c: dict) -> str:
    comp = c.get("computed") or {}
    if not comp:
        return "无法计算"
    mhz = lambda hz: f"{hz / 1_000_000:.1f}MHz"
    return (f"SYSCLK {mhz(comp['sysclk_hz'])} / "
            f"PCLK1 {mhz(comp['pclk1_hz'])} / PCLK2 {mhz(comp['pclk2_hz'])}")


# ---------------------------------------------------------------- 输出

def render(report: dict, brief: bool = False) -> str:
    """brief=True 是给人看的版本：每个环节一行，只在不通过时列原因。"""
    L = []
    L.append("=" * 58)
    L.append(f"  检查结论（三态）：{report['verdict']}")
    L.append("  只汇总已执行检查，不等于可签核或放行；签核资格由独立层判断。")
    L.append("=" * 58)
    for s in report["stages"]:
        L.append("")
        tag = "跳过" if s.get("skipped") else s["verdict"]
        L.append(f"[{tag}] {s['stage']} —— {s['summary']}")
        if brief:
            if tag not in ("PASS", "跳过"):
                for r in (s.get("reasons") or [])[:2]:
                    L.append(f"    · {r}")
            continue
        for d in s.get("detail", []):
            L.append(f"    {d}")
        for r in s.get("reasons", []):
            L.append(f"    · {r}")

    changes = report.get("board_change") or []
    if changes:
        L.append("")
        L.append("旧板 → 新板变化：")
        for c in changes:
            tag = "已声明" if c.get("declared") else "未声明"
            kind = f"，{c['change_kind']}" if c.get("change_kind") else ""
            L.append(f"  {c['pin']}: {c['old_net'] or '<未连线>'} → "
                     f"{c['new_net'] or '<未连线>'}  [{tag}{kind}]")

    migration = report.get("migration") or {}
    if migration:
        L.append("")
        L.append(f"迁移结论：{migration['verdict']} —— {migration['reason']}")

    qual = report.get("signoff")
    if qual:
        L.append("")
        L.append("-" * 58)
        # 延迟导入，默认检查模式无须加载签核层；只有 --signoff 的报告才带该字段。
        import signoff as signoff_mod
        L.extend(signoff_mod.render(qual, brief=brief).splitlines())
    elif not brief:
        L.append("")
        L.append("签核资格：未评估（本输出是检查模式，不是签核模式；加 --signoff 评估）")

    if not brief:
        L.append("")
        L.append("-" * 58)
        L.append("输入：" + report["constraints"])
        L.append("      " + (report["old_device"] or "（未提供）"))
        L.append("      " + (report.get("new_board") or "（未提供）"))
        L.append("      " + (report["elf"] or "（未提供）"))
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="软硬件约束迁移门禁总控：已执行判据 → 三态检查结论（提供 --new 时含旧板→新板变化）")
    ap.add_argument("--constraints", default=str(REPO / "constraints.json"))
    ap.add_argument("--old", default=None, help="改版前的硬件描述 JSON")
    ap.add_argument("--new", default=None, help="改版后的板级事实 JSON（tools/enet_facts.py 生成）")
    ap.add_argument("--elf", default=None, help="编译产物 ELF")
    ap.add_argument("--device", default=str(REPO / "devices" / "stm32f407vgt6.json"))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--brief", action="store_true", help="只打每个环节一行，不通过时列 1–2 条原因")
    ap.add_argument("--signoff", action="store_true",
                    help="签核模式：另算独立签核资格；只有可签核才退出 0（PASS 但不可签核退出 3）")
    args = ap.parse_args(argv)

    report = run(Path(args.constraints),
                 Path(args.old) if args.old else None,
                 Path(args.elf) if args.elf else None,
                 Path(args.device),
                 Path(args.new) if args.new else None)
    if args.signoff:
        import signoff as signoff_mod
        qual = signoff_mod.assess(report)
        qual["check_verdict"] = report["verdict"]
        report["signoff"] = qual

    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json
          else render(report, brief=args.brief))
    if args.signoff and not report["signoff"]["eligible"]:
        return 3 if report["verdict"] == PASS else EXIT[report["verdict"]]
    return EXIT[report["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
