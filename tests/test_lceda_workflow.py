"""lceda_workflow 的测试：不开客户端，只测纯函数与 CLI 信封解析。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import lceda_workflow as wf  # noqa: E402


def test_infer_device_from_part_number():
    assert wf.infer_device("STM32F407VET6TR").name == "stm32f407vet6.json"
    assert wf.infer_device("STM32F103C8T6").name == "stm32f103c8t6.json"
    assert wf.infer_device("STM32F407VGT6").name == "stm32f407vgt6.json"
    assert wf.infer_device("NOT_A_MCU") is None


def test_template_from_real_facts():
    old = json.loads((REPO / "cases" / "case_j_real_rev2" / "old_device.json").read_text(encoding="utf-8"))
    tpl = wf.build_constraints_template(old, "EPOCH-20")
    assert tpl["old_source"]["kind"] == "project"
    assert tpl["old_source"]["enet_sha256"] == old["_provenance"]["enet_sha256"]
    assert len(tpl["board_pins"]) == len(old["board_pins"]) == 100
    assert tpl["clock_requirements"]["hse_hz"] == 25_000_000      # 板上恰好一颗 MHz 晶振
    assert tpl["target_mcu_model"]["part_number"] == "STM32F407VET6TR"
    assert tpl["target_mcu_model"]["verified"] is False
    assert tpl["pins_mapping"] == []


def test_parse_cli_env():
    assert wf.parse_cli_env('{"ok": true, "value": {"sessionId": "s1"}}') == {"sessionId": "s1"}
    try:
        wf.parse_cli_env('{"ok": false, "error": {"message": "boom"}}')
    except wf.WorkflowError as exc:
        assert "boom" in str(exc)
    else:
        raise AssertionError("应当抛错")
