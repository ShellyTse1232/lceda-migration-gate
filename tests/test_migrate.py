"""migrate.py 的确定性输入层：--new 要真的传给 gate，不能用旧板硬算迁移结论。"""

from pathlib import Path

import migrate

REPO = Path(__file__).resolve().parent.parent


def _paths():
    j = REPO / "cases" / "case_j_real_rev2"
    k = REPO / "cases" / "case_k_real_rev2_declared"
    return {
        "constraints": k / "constraints.json",
        "old": j / "old_device.json",
        "new": j / "new_board.json",
        "elf": REPO / "hardware" / "epoch20" / "firmware" / "epoch_main.elf",
        "device": REPO / "devices" / "stm32f407vet6.json",
    }


def test_inputs_passes_new_board_to_gate():
    p = _paths()
    inputs = migrate.Inputs(p["constraints"], p["old"], p["elf"], p["device"], p["new"])
    assert inputs.gate_report["verdict"] == "PASS"
    assert inputs.new_board["mcu"]["part_number"] == "STM32F407VET6TR"
    stage = next(s for s in inputs.gate_report["stages"] if s["stage"] == "旧板→新板变化")
    assert stage["verdict"] == "PASS"


def test_cli_no_llm_with_new_returns_gate_exit(capsys):
    p = _paths()
    rc = migrate.main([
        "--constraints", str(p["constraints"]),
        "--old", str(p["old"]),
        "--new", str(p["new"]),
        "--elf", str(p["elf"]),
        "--device", str(p["device"]),
        "--no-llm",
    ])
    assert rc == 0
    out = capsys.readouterr().out
    assert "旧板→新板变化" in out
