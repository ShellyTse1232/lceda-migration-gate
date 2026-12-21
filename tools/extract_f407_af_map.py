#!/usr/bin/env python3
"""从 DS8626 Rev 8 Table 9 生成 STM32F407 的 AF 映射（Port A–E, LQFP100）。"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

try:
    import pdfplumber
except ImportError:  # pragma: no cover
    pdfplumber = None

REPO = Path(__file__).resolve().parent.parent
DS_URL = "https://www.st.com/resource/en/datasheet/stm32f407vg.pdf"


def _clean_cell(cell) -> str:
    text = str(cell or "").strip()
    if not text or text == "-":
        return ""
    text = text.replace("_\n", "_").replace("\n_", "_")
    text = re.sub(r"\(\d+\)", "", text)
    # PDF 文本层里两处把 TIMn 拆成了 "TIM n"；这是字间空格，不是功能名。
    text = re.sub(r"\bTIM\s+(?=\d)", "TIM", text)
    return re.sub(r"\s+", " ", text).strip()


def extract(datasheet: Path, pages=range(62, 67)):
    if pdfplumber is None:
        raise SystemExit("需要 pdfplumber：python -m pip install pdfplumber")
    pins = {}
    with pdfplumber.open(str(datasheet)) as pdf:
        for page_no in pages:
            page = pdf.pages[page_no - 1]
            for table in page.extract_tables() or []:
                for row in table or []:
                    if len(row) < 18:
                        continue
                    pin = re.sub(r"\s+", "", str(row[1] or ""))
                    if not re.match(r"^P[A-E]\d+$", pin):
                        continue
                    af = {}
                    for af_no in range(16):
                        cell = _clean_cell(row[2 + af_no])
                        if cell:
                            af[str(af_no)] = cell
                    pins[pin] = {"page": page_no, "af": af}
    return pins


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="生成 STM32F407 AF 映射 JSON")
    ap.add_argument("--datasheet", required=True)
    ap.add_argument("--out", default=str(REPO / "devices" / "evidence" / "STM32F407VGTx.af-map.json"))
    args = ap.parse_args(argv)
    datasheet = Path(args.datasheet)
    pins = extract(datasheet)
    data = {
        "source": {
            "document": "DS8626 Rev 8 (DocID022152), September 2016",
            "table": "Table 9. Alternate function mapping",
            "pages": "62-66",
            "url": DS_URL,
            "pdf_sha256": hashlib.sha256(datasheet.read_bytes()).hexdigest(),
            "generated_by": "tools/extract_f407_af_map.py",
            "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "note": "Port A–E（100-pin 器件用到的引脚），单元格按 DS8626 Table 9 抽取；'-' 表示空。",
        },
        "pins": pins,
    }
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8", newline="\n")
    print(f"AF map: {len(pins)} pins")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
