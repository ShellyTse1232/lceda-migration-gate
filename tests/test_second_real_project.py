"""第二块真实立创工程（c8t6-extension）的接入证据。"""

import json
from pathlib import Path

import enet_facts
import gate

REPO = Path(__file__).resolve().parent.parent
CASE = REPO / "cases" / "case_af_real_second_board"


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def test_second_project_facts_come_from_native_netlist_hash():
    old = _read(CASE / "old_device.json")
    netlist = _read(REPO / "hardware" / "piebbcsw" / "netlist.enet")
    assert old["_provenance"]["kind"] == "project"
    assert old["_provenance"]["enet_sha256"] == enet_facts.content_sha256(netlist)
    assert old["mcu"]["part_number"] == "STM32F103C8T6"
    assert old["mcu"]["pin_count"] == 48
    assert any("8MHZ" in c["value"].upper() for c in old["crystals"])
    # 不是由 EPOCH-20 改出来的；netlist 里存在这块板的 OLED / USB / 编码器/传感器网络。
    nets = {p["net"] for p in old["board_pins"]}
    assert {"PA0", "PA1", "PB8", "PB9", "PA11", "PA12"} <= nets
    assert "CAN_1_TX" not in nets


def test_second_project_gate_is_pending_only_where_spl_firmware_is_unparsed():
    spec = _read(CASE / "case.json")
    rep = gate.run(CASE / "constraints.json", CASE / "old_device.json",
                   (CASE / spec["elf"]).resolve(), (CASE / spec["device"]).resolve())
    assert rep["verdict"] == "PENDING"
    stages = {s["stage"]: s["verdict"] for s in rep["stages"]}
    assert stages["型号一致性"] == "PASS"
    assert stages["旧板事实来源"] == "PASS"
    assert stages["板载晶振"] == "PASS"
    assert stages["引脚占用与复用"] == "PASS"
    assert stages["固件适配性"] == "PENDING"
    assert stages["时钟与 CAN 位时序"] == "PASS"
    assert stages["固件体积"] == "PASS"
    fw = next(s for s in rep["stages"] if s["stage"] == "固件适配性")
    assert "没有可识别的引脚配置" in fw["summary"]
