#!/usr/bin/env python3
"""fw_pins -- 从固件工程里读出它实际配置了哪些「信号 <-> 引脚」。

为什么需要它
------------
约束文件说「CAN1 走 PB8/PB9」只是一句声明。固件里到底配没配、配在哪，
是另一个可检验的事实。这个工具只负责把固件说的事实提取成 JSON；
判据在 gate.py（缺输入 -> PENDING，不一致 -> FAIL）。

支持两种输入
------------
* CubeMX .ioc：读 P<port><n>.Signal=<SIGNAL> 与 Mcu.CPN=...
* 本仓库示例固件的 C 引脚表：形如 {"CAN1_TX", "PB9", 9} 的初始化项，
  以及 #define TARGET_MCU "STM32F407VGT6"。

提取不到就报错，不猜。

用法：
    python tools/fw_pins.py --firmware path/to/1.ioc
    python tools/fw_pins.py --firmware examples/f407_minimal/main.c --json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pin_check as pin_mod

#: 订货码后缀不是器件型号的一部分：VET6TR 与 VET6 是同一颗，TR 是编带。
_MCU_SUFFIX_RE = re.compile(r"^(STM32[A-Z0-9]+?)(TRx|TR|Tx|T|U)$", re.I)

#: PB8.Signal=CAN1_RX；PA0-WKUP 这类带功能后缀的写法要截回 PA0。
_IOC_SIGNAL_RE = re.compile(r"^(P[A-Z]\d+)(?:-[A-Z0-9_]+)?\.Signal=(\S+)\s*$")

#: C 引脚表：{"CAN1_TX", "PB9", 9}；第三列是 AF/重映射编号，旧表可省略。
_C_TABLE_RE = re.compile(
    r'\{\s*"([A-Za-z0-9_+\-]+)"\s*,\s*"(P[A-Z]\d{1,2})"\s*(?:,\s*(\d+)\s*)?\}')

#: #define TARGET_MCU "STM32F407VGT6"
_C_MCU_RE = re.compile(r'#define\s+TARGET_MCU\s+"([^"]+)"')

#: CAN_BS1_3TQ / CAN_SJW_1TQ -> 数字
_TQ_RE = re.compile(r"CAN_(?:BS\d|SJW)_(\d+)TQ")

#: RCC_HCLK_DIV4 -> 4
_DIV_RE = re.compile(r"RCC_HCLK_DIV(\d+)")

#: C 固件里的 PLL 寄存器整段赋值：RCC_PLLCFGR = (8UL << 0) | ... ;
_C_PLLCFGR_RE = re.compile(r"RCC_PLLCFGR\s*=\s*([^;]+);", re.S)

#: 位段写法 (值 << 偏移)；UL/U/L 后缀可有可无
_C_SHIFT_TERM_RE = re.compile(r"\(\s*(0x[0-9A-Fa-f]+|\d+)\s*(?:UL|U|L)?\s*<<\s*(\d+)\s*\)")

#: 总线分频是分两行写的：cfgr &= ~(...); cfgr |= (5UL << 10);
_C_CFGR_OR_RE = re.compile(r"cfgr\s*\|=\s*\(\s*(0x[0-9A-Fa-f]+|\d+)\s*(?:UL|U|L)?\s*<<\s*(\d+)\s*\)")

#: RCC_CFGR 的 HPRE / PPRE 编码（值 -> 分频系数）
_HPRE = {0: 1, 1: 1, 2: 1, 3: 1, 4: 1, 5: 1, 6: 1, 7: 1,
         8: 2, 9: 4, 10: 8, 11: 16, 12: 64, 13: 128, 14: 256, 15: 512}
_PPRE = {0: 1, 1: 1, 2: 1, 3: 1, 4: 2, 5: 4, 6: 8, 7: 16}

#: C 固件里的 HSE 声明：#define HSE_VALUE ((uint32_t)8000000)
#: 真实固件常把它写在 stm32f4xx_hal_conf.h 里，而不是 CubeMX 的 .ioc。
_C_HSE_RE = re.compile(r"#\s*define\s+HSE_VALUE\s+[^\n]*?(\d{5,})")

#: .ioc 的 NVIC 行：NVIC.OTG_FS_IRQn=true\:0\:0\:...
_IOC_NVIC_RE = re.compile(r"^NVIC\.([A-Za-z0-9_]+)\s*=(.*)$")

#: C 里真的打开的中断：NVIC_EnableIRQ(OTG_FS_IRQn) / HAL_NVIC_SetPriority(...)
_C_IRQ_RE = re.compile(
    r"(?:NVIC_EnableIRQ|HAL_NVIC_EnableIRQ|NVIC_SetPriority|HAL_NVIC_SetPriority)"
    r"\s*\(\s*([A-Za-z0-9_]+_IRQn)\b")

#: DMA 句柄实例/通道：hdma_usart1_rx.Instance = DMA2_Stream2;
#: 以及 hdma_usart1_rx.Init.Channel = DMA_CHANNEL_4;
_C_DMA_INSTANCE_RE = re.compile(
    r"(\w+)\.Instance\s*=\s*DMA(\d+)_(Stream|Channel)(\d+)\s*;")
_C_DMA_CHANNEL_RE = re.compile(
    r"(\w+)\.Init\.Channel\s*=\s*DMA_CHANNEL_(\d+)\s*;")

#: CubeMX .ioc 的 DMA：Dma.USART2_RX.0.Instance=DMA1_Channel6
#: F4 还有 Dma.ADC1.0.Channel=DMA_CHANNEL_0
_IOC_DMA_INSTANCE_RE = re.compile(
    r"^Dma\.([A-Za-z0-9_]+)\.(\d+)\.Instance\s*=\s*"
    r"DMA(\d+)_(Stream|Channel)(\d+)\s*$", re.I)
_IOC_DMA_CHANNEL_RE = re.compile(
    r"^Dma\.([A-Za-z0-9_]+)\.(\d+)\.Channel\s*=\s*DMA_CHANNEL_(\d+)\s*$", re.I)
_IOC_DMA_REQUEST_RE = re.compile(
    r"^Dma\.Request\d+\s*=\s*([A-Za-z0-9_]+)\s*$", re.I)

#: CubeMX 的共享外设信号表：SH.S_TIM1_CH1.0=TIM1_CH1,PWM... /
#: SH.ADCx_IN7.0=ADC1_IN7,IN7。引脚行写的是占位名，真正实例在 SH 的右值。
_IOC_SH_RE = re.compile(r"^SH\.(.+)\.(\d+)\s*=\s*(.+)$")

#: STM32F1 HAL 的 AFIO 重映射宏。选择器值对应 RM0008 Rev 21 AFIO_MAPR 位段。
_C_AFIO_REMAP_RE = re.compile(r"__HAL_AFIO_REMAP_(TIM[1-4])_([A-Z0-9_]+)\s*\(")
_AFIO_REMAP_SELECTORS = {
    "TIM1": {"DISABLE": 0, "PARTIAL": 1, "ENABLE": 3},
    "TIM2": {"DISABLE": 0, "PARTIAL_1": 1, "PARTIAL_2": 2, "ENABLE": 3},
    "TIM3": {"DISABLE": 0, "PARTIAL": 2, "ENABLE": 3},
    "TIM4": {"DISABLE": 0, "ENABLE": 1},
}

#: STM32F10x 标准外设库（SPL）的两段式 GPIO 初始化：
#:   GPIO_InitStructure.GPIO_Pin = GPIO_Pin_13;
#:   GPIO_Init(GPIOC, &GPIO_InitStructure);
_C_GPIO_INIT_EVENT_RE = re.compile(
    r"(?P<var1>\w+)\s*\.\s*GPIO_Pin\s*=\s*(?P<expr>[^;]+);"
    r"|\bGPIO_Init\s*\(\s*(?P<port>GPIO[A-G])\s*,\s*&\s*(?P<var2>\w+)\s*\)\s*;")
_C_GPIO_MODE_RE = re.compile(r"(\w+)\s*\.\s*GPIO_Mode\s*=\s*([^;]+);")


def _strip_c_comments(text: str) -> str:
    """去注释但保留换行，避免 SPL 注释里的示例被当成真实配置。"""
    return re.sub(r"/\*.*?\*/|//[^\n]*",
                  lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)


def _balanced_block(text: str, open_index: int) -> str | None:
    """从 { 的位置起返回括号内的文本（简化词法：调用前已经去掉 C 注释）。"""
    depth = 0
    for i in range(open_index, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[open_index + 1:i]
    return None


def _spl_gpio_pins(text: str) -> list[dict]:
    """抽 STM32F10x SPL 的 GPIO_Init 引脚声明。

    约束里的外设信号名在 SPL 的通用 GPIO 初始化里不可见；这里把它记成
    ``GPIO_<Ppin>``（如 GPIO_PC13），只用于固件适配性时暴露“这个脚被配置了”，
    不冒充 CAN/I2C/TIM 等外设信号，也不猜 AF 编号（F103 没有 F4 式 AF0–15）。
    """
    clean = _strip_c_comments(text)
    modes = {m.group(1): " ".join(m.group(2).split())
             for m in _C_GPIO_MODE_RE.finditer(clean)}
    pin_expr: dict[str, str] = {}
    out: list[dict] = []
    seen: set[str] = set()
    for event in _C_GPIO_INIT_EVENT_RE.finditer(clean):
        if event.group("var1"):
            pin_expr[event.group("var1")] = " ".join(event.group("expr").split())
            continue
        port, var = event.group("port"), event.group("var2")
        expr = pin_expr.get(var) or ""
        for number in re.findall(r"\bGPIO_Pin_(\d+)\b", expr):
            pin = f"P{port[-1]}{number}"
            if pin in seen:
                continue
            seen.add(pin)
            out.append({"pin": pin, "port": port, "mask": expr,
                        "mode": modes.get(var), "signal": f"GPIO_{pin}"})
    return out


def _clock_from_spl_system(text: str) -> dict | None:
    """从 STM32F10x SPL 的 system_stm32f10x.c 抽 SetSysClockTo72 的时钟声明。

    条件是 SetSysClockTo72 的函数定义与当前 ``#define SYSCLK_FREQ_72MHz`` 同时在文件里；
    这是声明推断，不等于实际板卡时序验证。HSE_VALUE 在另一个头文件，本函数不猜。
    """
    clean = _strip_c_comments(text)
    sysdefs = re.findall(r"(?m)^\s*#\s*define\s+SYSCLK_FREQ_(\d+)MHz\s+(\d+)\s*$", clean)
    if not sysdefs:
        return None
    m = re.search(r"\bvoid\s+SetSysClockTo72\s*\(\s*void\s*\)\s*\{", clean)
    if not m:
        return None
    body = _balanced_block(clean, m.end() - 1)
    if body is None:
        return None
    n_m = re.search(r"\bRCC_CFGR_PLLMULL(\d+)\b", body)
    if not n_m:
        return None
    n = int(n_m.group(1))
    if "RCC_CFGR_PLLSRC_HSE" in body:
        source = "HSE"
        mdiv = 2 if "RCC_CFGR_PLLXTPRE_HSE_Div2" in body else 1
    elif "RCC_CFGR_PLLSRC_HSI_Div2" in body:
        source = "HSI"
        mdiv = 2
    else:
        return None
    sysclk = int(sysdefs[-1][1])
    ahb_m = re.search(r"RCC_CFGR_HPRE_DIV(\d+)", body)
    ahb = int(ahb_m.group(1)) if ahb_m else 1
    apb1_m = re.search(r"RCC_CFGR_PPRE1_DIV(\d+)", body)
    apb2_m = re.search(r"RCC_CFGR_PPRE2_DIV(\d+)", body)
    apb1 = int(apb1_m.group(1)) if apb1_m else 1
    apb2 = int(apb2_m.group(1)) if apb2_m else 1
    hclk = sysclk // ahb if ahb else None
    return {
        "source": "spl",
        "hse_hz": None,             # HSE_VALUE 在 stm32f10x.h，不在系统文件里
        "hse_source": None,
        "pll": {"m": mdiv, "n": n, "p": 1, "q": None},
        "sysclk_hz": sysclk,
        "hclk_hz": hclk,
        "pclk1_hz": hclk // apb1 if hclk and apb1 else None,
        "pclk2_hz": hclk // apb2 if hclk and apb2 else None,
        "vco_in_hz": None, "vco_out_hz": None, "pll48_hz": None,
        "ahb_prescaler": ahb, "apb1_prescaler": apb1, "apb2_prescaler": apb2,
        "sysclk_source": source,
    }


def _unescape(text: str) -> str:
    """CubeMX 的转义：空格写作 `\\ `，冒号写作 `\\:`。"""
    return text.replace("\\ ", " ").replace("\\:", ":").strip()


def _int(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _tq(value):
    """CAN_BS1_3TQ -> 3。"""
    if value is None:
        return None
    m = _TQ_RE.search(str(value))
    return int(m.group(1)) if m else _int(value)


def _div(value):
    """RCC_HCLK_DIV4 -> 4。"""
    if value is None:
        return None
    m = _DIV_RE.search(str(value))
    return int(m.group(1)) if m else _int(value)


def _ioc_pairs(text: str) -> dict:
    """把 .ioc 解析成 {前缀: {键: 已去转义的值}}，例如 pairs['RCC']['PLLM']。"""
    out: dict[str, dict[str, str]] = {}
    for line in text.splitlines():
        line = line.strip()
        if "=" not in line or line.startswith("#"):
            continue
        key, value = line.split("=", 1)
        if "." not in key:
            continue
        prefix, name = key.split(".", 1)
        out.setdefault(prefix, {})[name] = _unescape(value)
    return out


def _ioc_shared_signals(text: str) -> dict[str, list[str]]:
    """解析 SH.<占位名>.<n>=<实际外设信号>,...；按索引排序保持稳定。"""
    found: dict[str, list[tuple[int, str]]] = {}
    for line in text.splitlines():
        m = _IOC_SH_RE.match(line.strip())
        if not m:
            continue
        placeholder, index, rhs = m.groups()
        actual = rhs.split(",", 1)[0].strip()
        if actual:
            found.setdefault(placeholder, []).append((int(index), actual))
    return {key: [name for _, name in sorted(rows)] for key, rows in found.items()}


def _exact_div(a, b):
    """a / b 且能整除时返回整数，否则 None。"""
    if not a or not b or a % b:
        return None
    return a // b


def _clock_from_ioc(rcc: dict) -> dict:
    """从 RCC.* 读时钟配置；PLLP 不在 .ioc 里时由 VCO/PLLCLK 反推。"""
    hse = _int(rcc.get("HSE_VALUE"))
    m, n, q = _int(rcc.get("PLLM")), _int(rcc.get("PLLN")), _int(rcc.get("PLLQ"))
    sysclk = _int(rcc.get("SYSCLKFreq_VALUE"))
    hclk = _int(rcc.get("AHBFreq_Value"))
    pclk1, pclk2 = _int(rcc.get("APB1Freq_Value")), _int(rcc.get("APB2Freq_Value"))
    vco_in, vco_out = _int(rcc.get("VCOInputFreq_Value")), _int(rcc.get("VCOOutputFreq_Value"))
    pllclk = _int(rcc.get("PLLCLKFreq_Value"))
    pll48 = _int(rcc.get("PLLQCLKFreq_Value")) or _int(rcc.get("48MHZClocksFreq_Value"))

    p = _int(rcc.get("PLLP"))
    if p is None:
        p = _exact_div(vco_out, pllclk)          # 336M / 168M = 2

    ahb = _div(rcc.get("HCLKDivider")) or _exact_div(sysclk, hclk)
    apb1 = _div(rcc.get("APB1CLKDivider")) or _exact_div(hclk, pclk1)
    apb2 = _div(rcc.get("APB2CLKDivider")) or _exact_div(hclk, pclk2)

    return {
        "source": "ioc",
        "hse_hz": hse,
        "pll": {"m": m, "n": n, "p": p, "q": q},
        "sysclk_hz": sysclk,
        "hclk_hz": hclk,
        "pclk1_hz": pclk1,
        "pclk2_hz": pclk2,
        "vco_in_hz": vco_in,
        "vco_out_hz": vco_out,
        "pll48_hz": pll48,
        "ahb_prescaler": ahb,
        "apb1_prescaler": apb1,
        "apb2_prescaler": apb2,
        "sysclk_source": rcc.get("SYSCLKSource"),
        "derived": {"p": "VCOOutput/PLLCLK" if _int(rcc.get("PLLP")) is None and p else None},
    }


def _can_from_ioc(pairs: dict) -> dict:
    """CAN1.* / CAN2.* -> {实例: {prescaler, bs1_tq, bs2_tq, sjw_tq, baudrate_bps}}。"""
    out = {}
    for inst in ("CAN1", "CAN2"):
        section = pairs.get(inst) or {}
        if not section:
            continue
        item = {
            "prescaler": _int(section.get("Prescaler")),
            "bs1_tq": _tq(section.get("BS1")),
            "bs2_tq": _tq(section.get("BS2")),
            "sjw_tq": _tq(section.get("SJW")),
            "baudrate_bps": _int(section.get("CalculateBaudRate")),
        }
        if any(v is not None for v in item.values()):
            out[inst] = item
    return out


def _or_terms(expr: str) -> int:
    """把 `(8UL << 0) | (336UL << 6) | ...` 求值成 32 位整数。"""
    value = 0
    for num, shift in _C_SHIFT_TERM_RE.findall(expr):
        value |= int(num, 0) << int(shift)
    return value


def _clock_from_c(text: str):
    """从 C 固件的 RCC_PLLCFGR 赋值与 cfgr 位段写入里读出 PLL 与总线分频。"""
    m = _C_PLLCFGR_RE.search(text)
    if not m:
        return None
    value = _or_terms(m.group(1))
    mm, nn = value & 0x3F, (value >> 6) & 0x1FF
    if not mm or not nn:
        return None
    pp = 2 * (((value >> 16) & 0x3) + 1)      # 00->2 01->4 10->6 11->8
    qq = (value >> 24) & 0xF

    m_hse = _C_HSE_RE.search(text)
    clock = {
        "source": "c",
        "hse_hz": int(m_hse.group(1)) if m_hse else None,
        "hse_source": "define HSE_VALUE" if m_hse else None,
        "pll": {"m": mm, "n": nn, "p": pp, "q": qq},
        "sysclk_hz": None, "hclk_hz": None, "pclk1_hz": None, "pclk2_hz": None,
        "vco_in_hz": None, "vco_out_hz": None, "pll48_hz": None,
        "ahb_prescaler": None, "apb1_prescaler": None, "apb2_prescaler": None,
        "sysclk_source": None,
    }
    written = {int(shift): int(num, 0) for num, shift in _C_CFGR_OR_RE.findall(text)}
    if 4 in written:
        clock["ahb_prescaler"] = _HPRE.get(written[4])
    if 10 in written:
        clock["apb1_prescaler"] = _PPRE.get(written[10])
    if 13 in written:
        clock["apb2_prescaler"] = _PPRE.get(written[13])
    return clock


def normalize_mcu(name):
    """把 VET6TR / VET6 归一到同一颗；不认识的后缀原样保留。"""
    if not name:
        return None
    text = name.strip().upper()
    m = _MCU_SUFFIX_RE.match(text)
    return m.group(1) if m else text


def parse_ioc(text):
    pins = {}
    pin_signals: dict[str, list[str]] = {}
    mcu = None
    irqs = []
    dma_instances = {}
    dma_channels = {}
    dma_requests = set()
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Mcu.CPN="):
            mcu = line.split("=", 1)[1].strip() or None
            continue
        nv = _IOC_NVIC_RE.match(line)
        if nv and nv.group(1).endswith("_IRQn") and nv.group(2).strip().lower().startswith("true"):
            irqs.append(nv.group(1))
            continue
        dm = _IOC_DMA_INSTANCE_RE.match(line)
        if dm:
            request, index, controller, kind, number = dm.groups()
            key = (request, int(index))
            dma_instances[key] = {
                "handle": f"ioc:{request}:{index}",
                "request": request.upper(),
                "controller": f"DMA{controller}",
                "stream": int(number) if kind.lower() == "stream" else None,
                "channel": int(number) if kind.lower() == "channel" else None,
            }
            continue
        dc = _IOC_DMA_CHANNEL_RE.match(line)
        if dc:
            request, index, channel = dc.groups()
            dma_channels[(request, int(index))] = int(channel)
            continue
        dr = _IOC_DMA_REQUEST_RE.match(line)
        if dr:
            dma_requests.add(dr.group(1).upper())
            continue
        m = _IOC_SIGNAL_RE.match(line)
        if m:
            pins[m.group(1)] = m.group(2)
    shared = _ioc_shared_signals(text)
    if shared:
        for pin, raw in list(pins.items()):
            targets = shared.get(raw)
            if targets:
                pin_signals[pin] = list(targets)
    for key, item in dma_instances.items():
        if item.get("stream") is not None and item.get("channel") is None:
            channel = dma_channels.get(key)
            if channel is not None:
                item["channel"] = channel
    dma = [dma_instances[k] for k in sorted(dma_instances)]
    mapped = {key[0].upper() for key in dma_instances}
    unmapped = sorted(dma_requests - mapped)
    out = {"format": "ioc", "mcu": mcu, "pins": pins,
           "pin_signals": pin_signals, "irqs": sorted(set(irqs)), "dma": dma,
           "afio_remap": {}}
    if unmapped:
        out["dma_unmapped"] = unmapped
    return out


def parse_c(text):
    pins = {}
    pin_signals: dict[str, list[str]] = {}
    pin_af: dict[str, int] = {}
    for m in _C_TABLE_RE.finditer(text):
        signal, pin, af = m.groups()
        pins[pin] = signal
        pin_signals.setdefault(pin, []).append(signal)
        if af is not None:
            pin_af[signal] = int(af)
    spl_gpio = _spl_gpio_pins(text)
    for item in spl_gpio:
        pin = item["pin"]
        signal = item["signal"]
        if pin not in pins:
            pins[pin] = signal
        if signal not in pin_signals.setdefault(pin, []):
            pin_signals[pin].append(signal)
    mcu_m = _C_MCU_RE.search(text)
    irqs = sorted({m.group(1) for m in _C_IRQ_RE.finditer(text)})
    inst: dict[str, dict] = {}
    for m in _C_DMA_INSTANCE_RE.finditer(text):
        handle, controller, kind, number = m.groups()
        item = {"controller": f"DMA{controller}",
                "stream": int(number) if kind == "Stream" else None,
                "channel": int(number) if kind == "Channel" else None}
        inst[handle] = item
    for m in _C_DMA_CHANNEL_RE.finditer(text):
        handle, channel = m.groups()
        # F4 的 Stream 实例才需要 Init.Channel；F1 的 Channel 实例已经把通道写在
        # Instance 里，不能再被另一个 F4 字段覆盖（混写时以 Instance 为准）。
        if handle in inst and inst[handle].get("channel") is None:
            inst[handle]["channel"] = int(channel)
    dma = []
    for handle, item in inst.items():
        request = handle[5:].upper() if handle.lower().startswith("hdma_") else handle.upper()
        dma.append({"handle": handle, "request": request, **item})
    remap = {}
    for timer, variant in _C_AFIO_REMAP_RE.findall(text):
        value = _AFIO_REMAP_SELECTORS[timer].get(variant)
        if value is not None:
            remap[timer] = value
    return {"format": "c", "mcu": mcu_m.group(1) if mcu_m else None, "pins": pins,
            "pin_signals": pin_signals, "pin_af": pin_af,
            "irqs": irqs, "dma": dma, "afio_remap": remap,
            "spl_gpio": spl_gpio}


def extract(path):
    path = Path(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".ioc":
        info = parse_ioc(text)
        pairs = _ioc_pairs(text)
        info["clock"] = _clock_from_ioc(pairs.get("RCC") or {})
        info["can"] = _can_from_ioc(pairs)
    else:
        info = parse_c(text)
        info["clock"] = _clock_from_c(text)
        info["can"] = {}
    info["source"] = str(path)
    info["pins"] = dict(sorted(info["pins"].items()))
    pin_signals = {pin: [sig] for pin, sig in info["pins"].items()}
    for pin, sigs in (info.get("pin_signals") or {}).items():
        pin_signals[pin] = list(sigs)
    info["pin_signals"] = {pin: sigs for pin, sigs in sorted(pin_signals.items())}
    info["signals"] = {}
    for pin, sigs in info["pin_signals"].items():
        for sig in sigs:
            info["signals"][pin_mod.normalize(sig)] = pin
    return info


def main(argv=None):
    ap = argparse.ArgumentParser(description="从固件工程提取引脚配置")
    ap.add_argument("--firmware", required=True, help=".ioc 或含引脚表的 C 文件")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    path = Path(args.firmware)
    if not path.is_file():
        print(f"固件文件不存在：{path}", file=sys.stderr)
        return 1
    info = extract(path)
    if not info["pins"]:
        print(f"没有从 {path} 提取到任何引脚配置", file=sys.stderr)
        return 2

    payload = json.dumps(info, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(payload, encoding="utf-8", newline="\n")
        print(f"已写入 {args.out}")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
