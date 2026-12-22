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


def test_second_project_spl_firmware_is_parsed_and_truthfully_fails_target_mapping():
    spec = _read(CASE / "case.json")
    rep = gate.run(CASE / "constraints.json", CASE / "old_device.json",
                   (CASE / spec["elf"]).resolve(), (CASE / spec["device"]).resolve())
    assert rep["verdict"] == "FAIL"
    stages = {s["stage"]: s["verdict"] for s in rep["stages"]}
    assert stages["型号一致性"] == "PASS"
    assert stages["旧板事实来源"] == "PASS"
    assert stages["板载晶振"] == "PASS"
    assert stages["引脚占用与复用"] == "PASS"
    assert stages["固件适配性"] == "FAIL"
    assert stages["时钟与 CAN 位时序"] == "PASS"
    assert stages["固件体积"] == "PASS"
    fw = next(s for s in rep["stages"] if s["stage"] == "固件适配性")
    assert fw["summary"] == "固件与约束不一致"
    # SPL GPIO_Init 只配置了 GPIOC13（GPIO_PC13）；六个外设迁移目标没有在固件里声明。
    assert len(fw["reasons"]) == 6
    assert any("USB_DM" in r for r in fw["reasons"])
    assert any("ADC1_IN0" in r for r in fw["reasons"])
    # 时钟来自真实 SetSysClockTo72，且 ELF 与完整上游 Keil 源集清单绑定成功。
    assert any("SetSysClockTo72" in d for d in fw["detail"])
    assert any("PLL_N：固件 9 与约束一致" in d for d in fw["detail"])
    assert any("构建清单：" in d for d in fw["detail"])
    assert not any("构建绑定" in r for r in fw["reasons"])
