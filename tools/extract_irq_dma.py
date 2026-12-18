#!/usr/bin/env python3
"""从 ST 参考手册 PDF 抽取 IRQ/DMA 证据表（一次性生成，结果入库）。

数据源（英文版）：
  RM0090 Rev 15 (DocID018909, July 2017)
    Table 61  STM32F405xx/07xx and STM32F415xx/17xx vector table, p.372-375
    Table 42  DMA1 request mapping, p.307-308
    Table 43  DMA2 request mapping, p.308
  RM0008 Rev 21 (February 2021)
    Table 63  Vector table for other STM32F10xxx devices, p.204-206
    Table 78  Summary of DMA1 requests for each channel, p.282

需要 pdfplumber 和本地 PDF（PDF 不入库；下载 URL 写在生成的 JSON 的 source 里）。

    python tools/extract_irq_dma.py --rm0090 rm0090.pdf --rm0008 rm0008.pdf \
        --out-dir devices/evidence
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

try:
    import pdfplumber
except ImportError:  # pragma: no cover - 生成证据时才需要
    pdfplumber = None

REPO = Path(__file__).resolve().parent.parent

RM0090_URL = ("https://www.st.com/resource/en/reference_manual/dm00031020-"
              "stm32f405-415-stm32f407-417-stm32f427-437-and-stm32f429-439-"
              "advanced-arm-based-32-bit-mcus-stmicroelectronics.pdf")
RM0008_URL = ("https://www.st.com/resource/en/reference_manual/cd00171190-"
              "stm32f101xx-stm32f102xx-stm32f103xx-stm32f105xx-and-stm32f107xx-"
              "advanced-armbased-32bit-mcus-stmicroelectronics.pdf")

SYSTEM_IRQS = ["NonMaskableInt", "MemoryManagement", "DebugMonitor",
               "DebugMon", "HardFault", "BusFault", "UsageFault",
               "SVCall", "PendSV", "SysTick"]


def _clean(text) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _tables(path: Path, pages: list[int]):
    if pdfplumber is None:
        raise SystemExit("需要 pdfplumber：python -m pip install pdfplumber")
    out = []
    with pdfplumber.open(str(path)) as pdf:
        for page_no in pages:
            page = pdf.pages[page_no - 1]
            for table in page.extract_tables() or []:
                out.append((page_no, table))
    return out


def _parse_vector_table(path: Path, pages: list[int], max_pos: int,
                        aliases: dict[str, str], doc: str, table_name: str):
    entries = {}
    for page_no, table in _tables(path, pages):
        for row in table or []:
            if not row or len(row) < 6:
                continue
            pos, priority, ptype, acronym, desc, address = row[:6]
            pos_s = _clean(pos)
            if not pos_s.isdigit():
                continue
            number = int(pos_s)
            if number < 0 or number > max_pos:
                continue
            name = _clean(acronym).replace(" ", "")
            name = aliases.get(name, name)
            if not name or name == "-":
                continue
            quote = (f"{number} {_clean(priority)} {_clean(ptype)} {_clean(acronym)} "
                     f"{_clean(desc)} {_clean(address)}")
            entries[name] = {
                "irq": number,
                "doc": doc,
                "table": table_name,
                "page": page_no,
                "quote": quote,
            }
    return entries


def _tokens(cell) -> list[str]:
    text = str(cell or "").strip()
    if not text or text.strip("-") == "":
        return []
    text = text.replace("_\n", "_").replace("\n", " ")
    out = []
    for raw in text.split():
        token = raw.strip("-")
        if not token or token == "-":
            continue
        # 脚注 (1)：只在 STM32F42xxx/F43xxx 上提供，F407 不能算。
        if "(1)" in token or "(2)" in token:
            continue
        token = token.replace("(1)", "").replace("(2)", "").strip("-")
        if token and token != "-":
            out.append(token)
    return out


def _parse_dma_f407(path: Path, pages=(307, 308)):
    result: dict[str, list[dict]] = {}
    for page_no, table in _tables(path, list(pages)):
        if not table:
            continue
        header = [_clean(c) for c in table[0]]
        if not header or "Peripheral" not in header[0] or "Stream 0" not in header:
            continue
        # 页面 310 有两张表：DMA1 续 + DMA2；按页/表序号判断。
        controller = "DMA1" if page_no == 307 else None
        table_name = "Table 42" if page_no == 307 else "Table 43"
        if page_no == 308:
            # 第一张是 Table 43 续（Channel 6/7），第二张是 Table 44。
            first_row_text = " ".join(_clean(c) for c in table[1]) if len(table) > 1 else ""
            controller = "DMA1" if "Channel 6" in first_row_text else "DMA2"
            table_name = "Table 42" if controller == "DMA1" else "Table 43"
        for row in table[1:]:
            if not row:
                continue
            channel_text = _clean(row[0])
            m = re.match(r"Channel\s+(\d+)", channel_text)
            if not m:
                continue
            channel = int(m.group(1))
            for stream, cell in enumerate(row[1:9]):
                for token in _tokens(cell):
                    result.setdefault(token, []).append({
                        "controller": controller,
                        "stream": stream,
                        "channel": channel,
                        "doc": "RM0090 Rev 15",
                        "table": table_name,
                        "page": page_no,
                        "quote": f"{channel_text}, Stream {stream}: {_clean(cell)}",
                    })
    return result


def _parse_dma_f103(path: Path, page_no=282):
    result: dict[str, list[dict]] = {}
    for pno, table in _tables(path, [page_no]):
        if not table:
            continue
        header = [_clean(c) for c in table[0]]
        if not header or "Channel 1" not in header:
            continue
        for row in table[1:]:
            if not row:
                continue
            for channel_col, cell in enumerate(row[1:8], start=1):
                for token in _tokens(cell):
                    result.setdefault(token, []).append({
                        "controller": "DMA1",
                        "channel": channel_col,
                        "doc": "RM0008 Rev 21",
                        "table": "Table 78",
                        "page": pno,
                        "quote": f"{_clean(row[0])}, Channel {channel_col}: {_clean(cell)}",
                    })
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="从 RM0090/RM0008 抽取 IRQ/DMA 证据 JSON")
    ap.add_argument("--rm0090", required=True)
    ap.add_argument("--rm0008", required=True)
    ap.add_argument("--out-dir", default=str(REPO / "devices" / "evidence"))
    args = ap.parse_args(argv)
    rm0090 = Path(args.rm0090)
    rm0008 = Path(args.rm0008)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    f407_irq = _parse_vector_table(
        rm0090, [372, 373, 374, 375], 81, {}, "RM0090 Rev 15", "Table 61")
    f103_irq = _parse_vector_table(
        rm0008, [204, 205, 206], 42, {
            "USB_HP_CAN_TX": "USB_HP_CAN1_TX",
            "USB_LP_CAN_RX0": "USB_LP_CAN1_RX0",
            "CAN_RX1": "CAN1_RX1",
            "CAN_SCE": "CAN1_SCE",
            "USBWakeup": "USBWakeUp",
        }, "RM0008 Rev 21", "Table 63")
    f407_dma = _parse_dma_f407(rm0090)
    f103_dma = _parse_dma_f103(rm0008)

    f407 = {
        "schema_version": "1.0",
        "generated_by": "tools/extract_irq_dma.py",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "device_family": "STM32F407",
        "source": {
            "document": "RM0090 Rev 15 (DocID018909, July 2017)",
            "title": "STM32F405/415, STM32F407/417, STM32F427/437 and STM32F429/439 advanced Arm-based 32-bit MCUs - Reference manual",
            "url": RM0090_URL,
            "pdf_sha256": _sha256(rm0090),
            "tables": [
                {"name": "Table 61", "title": "Vector table for STM32F405xx/07xx and STM32F415xx/17xx", "pages": [372, 373, 374, 375]},
                {"name": "Table 42", "title": "DMA1 request mapping", "pages": [307, 308]},
                {"name": "Table 43", "title": "DMA2 request mapping", "pages": [308]},
            ],
        },
        "system_interrupts": SYSTEM_IRQS,
        "interrupts": f407_irq,
        "dma": f407_dma,
    }
    f103 = {
        "schema_version": "1.0",
        "generated_by": "tools/extract_irq_dma.py",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "device_family": "STM32F103C8",
        "source": {
            "document": "RM0008 Rev 21 (February 2021)",
            "title": "STM32F101xx, STM32F102xx, STM32F103xx, STM32F105xx and STM32F107xx advanced Arm-based 32-bit MCUs - Reference manual",
            "url": RM0008_URL,
            "pdf_sha256": _sha256(rm0008),
            "tables": [
                {"name": "Table 63", "title": "Vector table for other STM32F10xxx devices", "pages": [204, 205, 206]},
                {"name": "Table 78", "title": "Summary of DMA1 requests for each channel", "pages": [282]},
            ],
            "note": "STM32F103C8 是 medium-density：只收 IRQ 0–42 与 DMA1；DMA2/高密度外设不在本表。",
        },
        "system_interrupts": SYSTEM_IRQS,
        "interrupts": f103_irq,
        "dma": f103_dma,
    }
    (out_dir / "STM32F407VGTx.irq-dma.json").write_text(
        json.dumps(f407, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    (out_dir / "STM32F103C8Tx.irq-dma.json").write_text(
        json.dumps(f103, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"F407: {len(f407_irq)} IRQs, {len(f407_dma)} DMA requests")
    print(f"F103: {len(f103_irq)} IRQs, {len(f103_dma)} DMA requests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
