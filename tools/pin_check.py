#!/usr/bin/env python3
"""pin_check —— 用 ST 官方开放引脚数据核对「信号 ↔ 引脚」是否成立。

为什么需要它：电路图只能告诉你某个引脚接到了哪根网络，不能告诉你这颗芯片的
这个引脚到底能不能当 CAN1_TX 用。那是芯片的复用能力，属于手册/官方数据。

数据源：STMicroelectronics/STM32_open_pin_data（BSD-3-Clause），
文件 mcu/STM32F407V(E-G)Tx.xml，随仓库固定在 devices/evidence/ 下，可复核。

用法：
    python tools/pin_check.py --data devices/evidence/STM32F407VGTx.pin-data.xml \
        --assign CAN1_TX=PB9 --assign CAN1_RX=PB8 --assign USB_DM=PA11

退出码：全部成立 0；有任一条不成立 1。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

#: 本项目约束里的信号名 → ST 官方引脚数据（open pin data）里的信号名。
SIGNAL_ALIASES = {
    "USB_DM": "USB_OTG_FS_DM",
    "USB_DP": "USB_OTG_FS_DP",
    "USB_D-": "USB_OTG_FS_DM",
    "USB_D+": "USB_OTG_FS_DP",
}

#: 数据手册 Table 9 里的写法与 open pin data 不同，另一张别名表。
AF_SIGNAL_ALIASES = {
    "USB_DM": "OTG_FS_DM",
    "USB_DP": "OTG_FS_DP",
    "USB_D-": "OTG_FS_DM",
    "USB_D+": "OTG_FS_DP",
}


def load_af_map(path: Path) -> dict:
    """读数据手册 Table 9 的抽取结果（引脚 → {AF 编号: 功能名}）。"""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _cell_matches(cell: str, wanted: str) -> str | None:
    """单元格可能写多个复用名（如 SPI2_NSS I2S2_WS）；PDF 抽取偶尔带前导下划线。"""
    # DS8626 的 PDF 文本层把两处 TIM 名称拆成了 "TIM 2_CH1" / "TIM 5_CH1"。
    # 这是抽取时的字间空格，不是信号名的一部分；在比较前归一掉。
    normalized = re.sub(r"\bTIM\s+(?=\d)", "TIM", str(cell))
    for token in normalized.replace("/", " ").split():
        cleaned = token.lstrip("_")
        if cleaned == wanted:
            return token
    return None


def canonical_pin(pin: str | None) -> str:
    """PA0-WKUP / PC13-ANTI_TAMP 这类带功能后缀的名字归一为端口脚名。

    官方 F407 pin XML 用 PA0-WKUP，项目其它输入都用 PA0；两者是同一根脚。
    """
    text = str(pin or "").strip().upper()
    m = re.match(r"^(P[A-K]\d+)", text)
    return m.group(1) if m else text


def _signal_candidates(signal: str) -> set[str]:
    """本项目约束里的功能名 -> 官方数据里可能采用的等价写法。

    DS5319 Table 5 的 F103 单元格把 ADC1/ADC2 的公共通道写成 ADC12_INx，
    把 TIM2_CH1_ETR 拆成 `TIM2_CH1_` 与 `ETR`（PDF 抽取的文本原样）。
    这里只做同一功能的别名匹配，不把不同的外设实例混在一起。
    """
    wanted = normalize(signal)
    out = {wanted, wanted.rstrip("_")}
    adc = re.fullmatch(r"ADC(?:1|2)_IN(\d+)", wanted)
    if adc:
        out.add(f"ADC12_IN{adc.group(1)}")
    adc_shared = re.fullmatch(r"ADC12_IN(\d+)", wanted)
    if adc_shared:
        out.add(f"ADC1_IN{adc_shared.group(1)}")
        out.add(f"ADC2_IN{adc_shared.group(1)}")
    timer = re.fullmatch(r"TIM(\d+)_CH(\d+)(?:_ETR)?", wanted)
    if timer:
        out.add(f"TIM{timer.group(1)}_CH{timer.group(2)}_")
    return out


def _pin_entry(pin_data: dict[str, set[str]], pin: str):
    """返回 (官方表里的名字, 信号集合)；支持 PA0 -> PA0-WKUP 的后缀差异。"""
    key = canonical_pin(pin)
    if key in pin_data:
        return key, pin_data[key]
    prefix = key + "-"
    for name, signals in pin_data.items():
        if name.upper().startswith(prefix):
            return name, signals
    return None, None


def find_af(af_map: dict, pin: str, signal: str) -> dict | None:
    """在数据手册的复用表里找「这个信号在这个引脚上是 AF 几」。找不到返回 None。"""
    wanted = AF_SIGNAL_ALIASES.get(signal, signal)
    entry = (af_map.get("pins") or {}).get(canonical_pin(pin))
    if not entry:
        return None
    for af_no, cell in (entry.get("af") or {}).items():
        matched = _cell_matches(cell, wanted)
        if matched:
            return {"af": int(af_no), "cell": cell, "page": entry.get("page"),
                    "document": (af_map.get("source") or {}).get("document"),
                    "table": (af_map.get("source") or {}).get("table")}
    return None


def load_pin_data(path: Path) -> dict[str, set[str]]:
    """解析官方 MCU 描述：返回 {引脚名: {可用信号名}}。

    用 XML 解析器而不是正则：这份文件里既有成对的 <Pin>...</Pin>，也有自闭合的
    <Pin .../>（电源脚没有子元素）。正则会把自闭合标签当成开始标签，把后面若干个
    引脚吞进同一个 body —— PB8 就是这样丢的。
    """
    root = ET.parse(str(path)).getroot()
    pins: dict[str, set[str]] = {}
    for node in root.iter():
        tag = node.tag.rsplit("}", 1)[-1]
        if tag != "Pin":
            continue
        name = node.get("Name")
        if not name:
            continue
        signals = {s.get("Name") for s in node
                   if s.tag.rsplit("}", 1)[-1] == "Signal" and s.get("Name")}
        pins[name] = signals
    return pins


def normalize(signal: str) -> str:
    return SIGNAL_ALIASES.get(signal, signal)


def check(pin_data: dict[str, set[str]], signal: str, pin: str, limit: int = 8) -> dict:
    """核对一条「信号=引脚」。返回结构化结论，不抛异常。"""
    wanted = normalize(signal)
    official_pin, signals = _pin_entry(pin_data, pin)
    if official_pin is None:
        return {
            "signal": signal, "pin": pin, "ok": False, "matched": None,
            "reason": f"官方数据里没有这个引脚：{pin}",
            "available": [],
        }
    available = sorted(signals)
    candidates = _signal_candidates(signal)
    matched = next((name for name in available if name in candidates), None)
    if matched is not None:
        return {"signal": signal, "pin": pin, "ok": True, "matched": matched,
                "reason": f"{pin} 在官方数据里支持 {matched}", "available": available[:limit]}
    related = [s for s in available if s.split("_")[0] == wanted.split("_")[0]]
    reason = f"{pin} 不支持 {wanted}"
    if related:
        reason += f"；该引脚上的同类信号有：{', '.join(related)}"
    return {"signal": signal, "pin": pin, "ok": False, "matched": None,
            "reason": reason, "available": available[:limit]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="用 ST 官方引脚数据核对信号与引脚的对应关系")
    ap.add_argument("--data", default=str(REPO / "devices" / "evidence" / "STM32F407VGTx.pin-data.xml"))
    ap.add_argument("--assign", action="append", default=[], metavar="SIGNAL=PIN")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    data_path = Path(args.data)
    if not data_path.is_file():
        print(f"引脚数据文件不存在：{data_path}", file=sys.stderr)
        return 1
    if not args.assign:
        ap.error("至少给一条 --assign SIGNAL=PIN")

    pin_data = load_pin_data(data_path)
    results = []
    for item in args.assign:
        if "=" not in item:
            print(f"--assign 需要 SIGNAL=PIN 形式：{item}", file=sys.stderr)
            return 1
        signal, pin = item.split("=", 1)
        results.append(check(pin_data, signal, pin))

    if args.json:
        print(json.dumps({"source": str(data_path), "results": results}, ensure_ascii=False, indent=2))
    else:
        print(f"引脚数据：{data_path}（{len(pin_data)} 个引脚）")
        for r in results:
            mark = "ok  " if r["ok"] else "×   "
            print(f"  {mark}{r['signal']} = {r['pin']}：{r['reason']}")

    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
