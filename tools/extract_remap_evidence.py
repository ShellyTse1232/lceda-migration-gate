#!/usr/bin/env python3
"""生成 STM32F103C8 的 AFIO 重映射证据（RM0008 Rev 21）。

TIM1–TIM4 的 AFIO_MAPR 位段在 p.185–186；Table 44–46 在 p.178–179；
ADC 外部触发重映射（Table 38–41，p.177–178）只适用于 high-density /
XL-density，F103C8 是 medium-density——本文件把它明确记为不适用，而不是
凭空白当成“支持”或“不支持”。

输入 PDF 不入库；结果写入 devices/evidence/STM32F103C8Tx.afio-remap.json。

    python tools/extract_remap_evidence.py --rm0008 research/manuals/RM0008.pdf
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RM0008_URL = (
    "https://www.st.com/resource/en/reference_manual/cd00171190-"
    "stm32f101xx-stm32f102xx-stm32f103xx-stm32f105xx-and-stm32f107xx-"
    "advanced-armbased-32bit-mcus-stmicroelectronics.pdf"
)


def _channels(names, pins):
    return dict(zip(names, pins))


def timers() -> dict:
    """RM0008 Rev 21 Table 44–46 与 AFIO_MAPR 位段的转录。"""
    return {
        "TIM1": {
            "field": "AFIO_MAPR.TIM1_REMAP[1:0]",
            "bits": [7, 6],
            "table": "Table 46",
            "page": 179,
            "register_page": 186,
            "selectors": {
                "0": {"label": "no remap", "pins": {
                    "TIM1_ETR": "PA12", "TIM1_CH1": "PA8", "TIM1_CH2": "PA9",
                    "TIM1_CH3": "PA10", "TIM1_CH4": "PA11", "TIM1_BKIN": "PB12",
                    "TIM1_CH1N": "PB13", "TIM1_CH2N": "PB14", "TIM1_CH3N": "PB15",
                }},
                "1": {"label": "partial remap", "pins": {
                    "TIM1_ETR": "PA12", "TIM1_CH1": "PA8", "TIM1_CH2": "PA9",
                    "TIM1_CH3": "PA10", "TIM1_CH4": "PA11", "TIM1_BKIN": "PA6",
                    "TIM1_CH1N": "PA7", "TIM1_CH2N": "PB0", "TIM1_CH3N": "PB1",
                }},
                "3": {"label": "full remap", "pins": {
                    "TIM1_ETR": "PE7", "TIM1_CH1": "PE9", "TIM1_CH2": "PE11",
                    "TIM1_CH3": "PE13", "TIM1_CH4": "PE14", "TIM1_BKIN": "PE15",
                    "TIM1_CH1N": "PE8", "TIM1_CH2N": "PE10", "TIM1_CH3N": "PE12",
                }},
            },
        },
        "TIM2": {
            "field": "AFIO_MAPR.TIM2_REMAP[1:0]",
            "bits": [9, 8],
            "table": "Table 45",
            "page": 179,
            "register_page": 185,
            "selectors": {
                "0": {"label": "no remap", "pins": {
                    "TIM2_CH1": "PA0", "TIM2_ETR": "PA0", "TIM2_CH2": "PA1",
                    "TIM2_CH3": "PA2", "TIM2_CH4": "PA3",
                }},
                "1": {"label": "partial remap 1", "pins": {
                    "TIM2_CH1": "PA15", "TIM2_ETR": "PA15", "TIM2_CH2": "PB3",
                    "TIM2_CH3": "PA2", "TIM2_CH4": "PA3",
                }},
                "2": {"label": "partial remap 2", "pins": {
                    "TIM2_CH1": "PA0", "TIM2_ETR": "PA0", "TIM2_CH2": "PA1",
                    "TIM2_CH3": "PB10", "TIM2_CH4": "PB11",
                }},
                "3": {"label": "full remap", "pins": {
                    "TIM2_CH1": "PA15", "TIM2_ETR": "PA15", "TIM2_CH2": "PB3",
                    "TIM2_CH3": "PB10", "TIM2_CH4": "PB11",
                }},
            },
        },
        "TIM3": {
            "field": "AFIO_MAPR.TIM3_REMAP[1:0]",
            "bits": [11, 10],
            "table": "Table 44",
            "page": 178,
            "register_page": 185,
            "selectors": {
                "0": {"label": "no remap", "pins": _channels(
                    ["TIM3_CH1", "TIM3_CH2", "TIM3_CH3", "TIM3_CH4"],
                    ["PA6", "PA7", "PB0", "PB1"])},
                "2": {"label": "partial remap", "pins": _channels(
                    ["TIM3_CH1", "TIM3_CH2", "TIM3_CH3", "TIM3_CH4"],
                    ["PB4", "PB5", "PB0", "PB1"])},
                "3": {"label": "full remap", "pins": _channels(
                    ["TIM3_CH1", "TIM3_CH2", "TIM3_CH3", "TIM3_CH4"],
                    ["PC6", "PC7", "PC8", "PC9"])},
            },
        },
        "TIM4": {
            "field": "AFIO_MAPR.TIM4_REMAP",
            "bits": [12],
            "table": "Table 43",
            "page": 178,
            "register_page": 185,
            "selectors": {
                "0": {"label": "no remap", "pins": _channels(
                    ["TIM4_CH1", "TIM4_CH2", "TIM4_CH3", "TIM4_CH4"],
                    ["PB6", "PB7", "PB8", "PB9"])},
                "1": {"label": "full remap", "pins": _channels(
                    ["TIM4_CH1", "TIM4_CH2", "TIM4_CH3", "TIM4_CH4"],
                    ["PD12", "PD13", "PD14", "PD15"])},
            },
        },
    }


def build(rm0008: Path) -> dict:
    return {
        "schema_version": "1.0",
        "generated_by": "tools/extract_remap_evidence.py",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "device_family": "STM32F103",
        "document": "RM0008 Rev 21",
        "source": {
            "document": "RM0008 Rev 21, February 2021",
            "title": "STM32F101xx, STM32F102xx, STM32F103xx, STM32F105xx and STM32F107xx advanced Arm-based 32-bit MCUs",
            "url": RM0008_URL,
            "pdf_sha256": hashlib.sha256(rm0008.read_bytes()).hexdigest(),
            "pages": [177, 178, 179, 185, 186],
        },
        "timers": timers(),
        "adc_external_trigger_remap": {
            "applicable_to_f103c8": False,
            "reason": "RM0008 Rev 21 Tables 38–41 mark ADC trigger remaps as available only for high-density and XL-density devices; STM32F103C8 is medium-density.",
            "tables": ["Table 38", "Table 39", "Table 40", "Table 41"],
            "pages": [177, 178],
            "quote": "Remap available only for high-density and XL-density devices.",
        },
        "notes": [
            "TIM1–TIM4 selector values and pins are transcribed from RM0008 Rev 21 AFIO_MAPR bit definitions (p.185–186) and Tables 43–46 (p.178–179).",
            "TIM2_CH1 and TIM2_ETR share one pin in every selector (Table 45 footnote 2); both names are listed so a constraint may use either.",
            "F103C8 is LQFP48: full-remap pin positions that the package does not bond out remain in this table for fidelity and are rejected by the package pin-capability check.",
            "F103 does not have STM32F4-style AF0–AF15 numbers; timer routing is selected by AFIO_MAPR. ADC channel choice is handled in CubeMX .ioc SH mappings.",
        ],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="生成 STM32F103C8 AFIO 重映射证据 JSON")
    ap.add_argument("--rm0008", required=True)
    ap.add_argument("--out", default=str(REPO / "devices" / "evidence" / "STM32F103C8Tx.afio-remap.json"))
    args = ap.parse_args(argv)
    data = build(Path(args.rm0008))
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                              encoding="utf-8", newline="\n")
    print(f"AFIO remap: {len(data['timers'])} timers -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
