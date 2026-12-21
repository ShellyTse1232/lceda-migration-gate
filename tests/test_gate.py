"""gate.py 的判决逻辑测试。

说明：这里的输入是测试夹具，写在测试代码里，不是项目数据。
项目里任何"案例"数据都必须来自公开库或真实工程，不许手编（见 tools/fetch_device.py）。
"""

import copy
import hashlib
import json
from pathlib import Path

import gate
from test_fw_size import build_elf32, sample_sections

REPO = Path(__file__).resolve().parent.parent
DEVICE_PATH = REPO / "devices" / "stm32f407vgt6.json"
DEVICE = json.loads(DEVICE_PATH.read_text(encoding="utf-8"))


def clock_ok():
    """168MHz 标准配置（数学测试向量，不是任何真实项目的参数）。"""
    return {
        "sysclk_hz": 168000000,
        "hse_hz": 8000000,
        "pll": {"source": "HSE", "m": 8, "n": 336, "p": 2, "q": 7},
        "ahb_prescaler": 1,
        "apb1_prescaler": 4,
        "apb2_prescaler": 2,
        "can_bit_timing": {"baudrate_bps": 500000},
    }


def write(tmp_path, name, obj):
    p = tmp_path / name
    p.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    return p


def constraints(tmp_path, part="STM32F407VGT6", verified=False, extra=None):
    data = {
        "target_mcu_model": {"part_number": part, "verified": verified},
        "clock_requirements": clock_ok(),
        "memory_budget": {"flash_bytes": {"capacity": 1048576}},
        "old_source": {"kind": "synthetic"},
    }
    if extra:
        data.update(extra)
    return write(tmp_path, "constraints.json", data)


def old_device(tmp_path, part, kind="synthetic", provenance=None, crystals=None):
    data = {"mcu": {"part_number": part}, "_provenance": provenance or {"kind": kind}}
    data["crystals"] = crystals if crystals is not None else [{"designator": "X1", "value": "8MHz"}]
    return write(tmp_path, "old.json", data)


def verified_device_file(tmp_path):
    dev = copy.deepcopy(DEVICE)
    dev["source"]["verified"] = True
    return write(tmp_path, "device.json", dev)


def firmware_c(tmp_path, name="fw.c", signal="CAN1_TX", pin="PB9", mcu="STM32F407VGT6"):
    """示例固件：引脚表 + 与 clock_ok() 一致的 PLL/总线分频（真实寄存器写法）。"""
    text = (
        '#define TARGET_MCU "' + mcu + '"\n'
        'static const pin_cfg_t g_pin_cfg[] = {\n'
        '    {"' + signal + '", "' + pin + '", 9},\n'
        '};\n'
        "RCC_PLLCFGR = (8UL << 0) | (336UL << 6) | (0UL << 16) | (1UL << 22) | (7UL << 24);\n"
        "cfgr |= (0UL << 4);\n"
        "cfgr |= (5UL << 10);\n"
        "cfgr |= (4UL << 13);\n"
    )
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def stages_of(rep):
    return {s["stage"]: s for s in rep["stages"]}


# ------------------------------------------------------------ 型号门禁

def test_model_mismatch_fails_and_skips_downstream(tmp_path):
    rep = gate.run(constraints(tmp_path), old_device(tmp_path, "STM32F103C8T6"),
                   None, DEVICE_PATH)
    assert rep["verdict"] == gate.FAIL
    assert rep["stages"][0]["verdict"] == gate.FAIL
    for s in rep["stages"][1:]:
        assert s.get("skipped") is True, s

def test_model_match_but_unverified_is_pending(tmp_path):
    rep = gate.run(constraints(tmp_path), old_device(tmp_path, "STM32F407VGT6"),
                   None, DEVICE_PATH)
    stages = stages_of(rep)
    assert stages["型号一致性"]["verdict"] == gate.PENDING
    assert stages["时钟与 CAN 位时序"].get("skipped") is None
    assert "SYSCLK" in stages["时钟与 CAN 位时序"]["summary"]

def test_missing_old_device_is_pending(tmp_path):
    rep = gate.run(constraints(tmp_path), tmp_path / "nope.json", None, DEVICE_PATH)
    assert rep["verdict"] == gate.PENDING
    assert "没有旧硬件描述文件" in stages_of(rep)["型号一致性"]["summary"]

def test_missing_elf_keeps_size_stage_pending(tmp_path):
    rep = gate.run(constraints(tmp_path), old_device(tmp_path, "STM32F407VGT6"),
                   tmp_path / "nope.elf", DEVICE_PATH)
    size = stages_of(rep)["固件体积"]
    assert size["verdict"] == gate.PENDING
    assert "没有可测量的 ELF" in size["summary"]


# ------------------------------------------------------------ 旧板事实来源

def test_missing_old_source_is_pending(tmp_path):
    data = {"target_mcu_model": {"part_number": "STM32F407VGT6", "verified": True},
            "clock_requirements": clock_ok(),
            "memory_budget": {"flash_bytes": {"capacity": 1048576}}}
    rep = gate.run(write(tmp_path, "c.json", data), old_device(tmp_path, "STM32F407VGT6"),
                   None, DEVICE_PATH)
    assert stages_of(rep)["旧板事实来源"]["verdict"] == gate.PENDING

def test_source_kind_mismatch_fails(tmp_path):
    rep = gate.run(constraints(tmp_path),
                   old_device(tmp_path, "STM32F407VGT6", kind="project",
                              provenance={"kind": "project", "enet_sha256": "abc"}),
                   None, DEVICE_PATH)
    assert stages_of(rep)["旧板事实来源"]["verdict"] == gate.FAIL

def test_source_hash_mismatch_fails(tmp_path):
    rep = gate.run(constraints(tmp_path, extra={"old_source": {"kind": "project", "enet_sha256": "aaa"}}),
                   old_device(tmp_path, "STM32F407VGT6", kind="project",
                              provenance={"kind": "project", "enet_sha256": "bbb"}),
                   None, DEVICE_PATH)
    assert stages_of(rep)["旧板事实来源"]["verdict"] == gate.FAIL

def test_source_hash_match_passes(tmp_path):
    rep = gate.run(constraints(tmp_path, extra={"old_source": {"kind": "project", "enet_sha256": "abc"}}),
                   old_device(tmp_path, "STM32F407VGT6", kind="project",
                              provenance={"kind": "project", "enet_sha256": "abc"}),
                   None, DEVICE_PATH)
    assert stages_of(rep)["旧板事实来源"]["verdict"] == gate.PASS


# ------------------------------------------------------------ 板载晶振

def test_crystal_matches_constraint_passes(tmp_path):
    rep = gate.run(constraints(tmp_path), old_device(tmp_path, "STM32F407VGT6"), None, DEVICE_PATH)
    stage = stages_of(rep)["板载晶振"]
    assert stage["verdict"] == gate.PASS
    assert any("8000000" in d for d in stage["detail"])


def test_crystal_mismatch_fails(tmp_path):
    rep = gate.run(constraints(tmp_path),
                   old_device(tmp_path, "STM32F407VGT6",
                              crystals=[{"designator": "X1", "value": "25MHz ±10ppm 12pF"}]),
                   None, DEVICE_PATH)
    stage = stages_of(rep)["板载晶振"]
    assert stage["verdict"] == gate.FAIL
    assert any("25000000" in r and "8000000" in r for r in stage["reasons"]), stage


def test_crystal_missing_is_pending(tmp_path):
    od = write(tmp_path, "old.json", {"mcu": {"part_number": "STM32F407VGT6"},
                                      "_provenance": {"kind": "synthetic"}})
    rep = gate.run(constraints(tmp_path), od, None, DEVICE_PATH)
    assert stages_of(rep)["板载晶振"]["verdict"] == gate.PENDING


def test_crystal_ambiguous_is_pending(tmp_path):
    rep = gate.run(constraints(tmp_path),
                   old_device(tmp_path, "STM32F407VGT6",
                              crystals=[{"designator": "X1", "value": "25MHz"},
                                        {"designator": "X2", "value": "16MHz"}]),
                   None, DEVICE_PATH)
    stage = stages_of(rep)["板载晶振"]
    assert stage["verdict"] == gate.PENDING
    assert "无法判定" in stage["summary"]


def test_crystal_falls_back_to_mcu_hse(tmp_path):
    od = write(tmp_path, "old.json", {"mcu": {"part_number": "STM32F407VGT6", "hse_hz": 8000000},
                                      "_provenance": {"kind": "synthetic"}})
    rep = gate.run(constraints(tmp_path), od, None, DEVICE_PATH)
    assert stages_of(rep)["板载晶振"]["verdict"] == gate.PASS


def test_crystal_ignores_lse(tmp_path):
    rep = gate.run(constraints(tmp_path),
                   old_device(tmp_path, "STM32F407VGT6",
                              crystals=[{"designator": "X1", "value": "8MHz"},
                                        {"designator": "X2", "value": "32.768kHz"}]),
                   None, DEVICE_PATH)
    assert stages_of(rep)["板载晶振"]["verdict"] == gate.PASS


# ------------------------------------------------------------ 引脚占用与复用

def pin_constraints(tmp_path, mapping, board, **kw):
    return constraints(tmp_path, extra={"pins_mapping": mapping, "board_pins": board}, **kw)

def test_pin_occupied_fails(tmp_path):
    rep = gate.run(
        pin_constraints(tmp_path,
                        [{"signal": "CAN1_RX", "target_pin": "PB8", "board_net": "CAN1_RX"}],
                        [{"name": "PB8", "net": "I2C1_SCL"}]),
        old_device(tmp_path, "STM32F407VGT6"), None, DEVICE_PATH)
    stage = stages_of(rep)["引脚占用与复用"]
    assert stage["verdict"] == gate.FAIL
    assert any("I2C1_SCL" in r for r in stage["reasons"])

def test_pin_unconnected_is_pending(tmp_path):
    rep = gate.run(
        pin_constraints(tmp_path,
                        [{"signal": "CAN1_TX", "target_pin": "PB9", "board_net": "CAN1_TX"}],
                        [{"name": "PB9", "net": ""}]),
        old_device(tmp_path, "STM32F407VGT6"), None, DEVICE_PATH)
    assert stages_of(rep)["引脚占用与复用"]["verdict"] == gate.PENDING

def test_pin_duplicate_assignment_fails(tmp_path):
    rep = gate.run(
        pin_constraints(tmp_path,
                        [{"signal": "CAN1_TX", "target_pin": "PB9", "board_net": "PB9"},
                         {"signal": "CAN1_RX", "target_pin": "PB9", "board_net": "PB9"}],
                        [{"name": "PB9", "net": "PB9"}]),
        old_device(tmp_path, "STM32F407VGT6"), None, DEVICE_PATH)
    assert stages_of(rep)["引脚占用与复用"]["verdict"] == gate.FAIL

def test_pin_capability_fails(tmp_path):
    rep = gate.run(
        pin_constraints(tmp_path,
                        [{"signal": "CAN1_TX", "target_pin": "PA11", "board_net": "USB_D-"}],
                        [{"name": "PA11", "net": "USB_D-"}]),
        old_device(tmp_path, "STM32F407VGT6"), None, DEVICE_PATH)
    stage = stages_of(rep)["引脚占用与复用"]
    assert stage["verdict"] == gate.FAIL
    assert any("不支持" in r for r in stage["reasons"])

def test_missing_board_pin_is_pending(tmp_path):
    rep = gate.run(
        pin_constraints(tmp_path,
                        [{"signal": "CAN1_TX", "target_pin": "PB9", "board_net": "PB9"}],
                        []),
        old_device(tmp_path, "STM32F407VGT6"), None, DEVICE_PATH)
    assert stages_of(rep)["引脚占用与复用"]["verdict"] == gate.PENDING


def test_declared_alt_function_must_match_datasheet(tmp_path):
    c = pin_constraints(
        tmp_path,
        [{"signal": "CAN1_TX", "target_pin": "PB9", "board_net": "PB9",
          "alt_function": 1}],
        [{"name": "PB9", "net": "PB9"}])
    rep = gate.run(c, old_device(tmp_path, "STM32F407VGT6"), None, DEVICE_PATH)
    stage = stages_of(rep)["引脚占用与复用"]
    assert stage["verdict"] == gate.FAIL
    assert any("AF1" in r and "AF9" in r for r in stage["reasons"])


def test_c_firmware_wrong_af_number_fails(tmp_path):
    p = firmware_c(tmp_path, signal="CAN1_TX", pin="PB9")
    p.write_text(p.read_text(encoding="utf-8").replace('"PB9", 9', '"PB9", 8'),
                 encoding="utf-8")
    c = fw_constraints(tmp_path)
    data = json.loads(c.read_text(encoding="utf-8"))
    stage = gate.check_firmware(data, c, DEVICE)
    assert stage["verdict"] == gate.FAIL
    assert any("AF8" in r and "AF9" in r for r in stage["reasons"])


def test_ioc_tim_signal_after_shared_mapping_checks_as_concrete_signal(tmp_path):
    p = tmp_path / "fw.ioc"
    p.write_text(
        "Mcu.CPN=STM32F407VGT6\n"
        "PA8.Signal=S_TIM1_CH1\n"
        "SH.S_TIM1_CH1.0=TIM1_CH1,PWM Generation1 CH1\n",
        encoding="utf-8")
    c = write(tmp_path, "constraints.json", {
        "target_mcu_model": {"part_number": "STM32F407VGT6", "verified": True},
        "pins_mapping": [{"signal": "TIM1_CH1", "target_pin": "PA8",
                           "board_net": "PWM", "alt_function": 1}],
        "firmware": {"pins": "fw.ioc"},
    })
    said = json.loads(c.read_text(encoding="utf-8"))
    stage = gate.check_firmware(said, c, DEVICE)
    assert stage["verdict"] == gate.PASS, stage
    assert any("TIM1_CH1 = PA8" in d for d in stage["detail"])


def test_f103_tim_remap_selector_must_be_consistent_and_match_hal_macro(tmp_path):
    dev = json.loads((REPO / "devices" / "stm32f103c8t6.json").read_text(encoding="utf-8"))
    good = {"afio_remap": {}}
    mapping = [{"signal": "TIM2_CH1", "target_pin": "PA15"},
               {"signal": "TIM2_CH3", "target_pin": "PA2"}]
    detail, problems, pending = [], [], []
    gate._check_afio_remap(good, mapping, dev, detail, problems, pending)
    assert not problems and not pending and any("TIM2" in d for d in detail)
    assert any("RM0008" in d for d in detail)

    # PA15 的 CH1 与 PA1 的 CH2 不可能由同一个 TIM2_REMAP 选择器同时路由。
    conflict = [{"signal": "TIM2_CH1", "target_pin": "PA15"},
                {"signal": "TIM2_CH2", "target_pin": "PA1"}]
    detail, problems, pending = [], [], []
    gate._check_afio_remap(good, conflict, dev, detail, problems, pending)
    assert problems and any("TIM2 重映射不一致" in p for p in problems)

    # HAL 宏明确选了 partial remap 2，但引脚表只与选择器 1/3 相容 -> FAIL。
    detail, problems, pending = [], [], []
    gate._check_afio_remap({"afio_remap": {"TIM2": 2}},
                           [{"signal": "TIM2_CH1", "target_pin": "PA15"}],
                           dev, detail, problems, pending)
    assert any("HAL 宏" in p for p in problems)


def test_f103_check_firmware_with_resolved_tim_and_matching_macro(tmp_path):
    dev = json.loads((REPO / "devices" / "stm32f103c8t6.json").read_text(encoding="utf-8"))
    fw = tmp_path / "fw.c"
    fw.write_text(
        '#define TARGET_MCU "STM32F103C8T6"\n'
        "void msp(void) { __HAL_AFIO_REMAP_TIM2_PARTIAL_1(); }\n"
        'static const pin_cfg_t t[] = {{"TIM2_CH1", "PA15", 1}};\n',
        encoding="utf-8")
    c = write(tmp_path, "constraints.json", {
        "target_mcu_model": {"part_number": "STM32F103C8T6", "verified": True},
        "pins_mapping": [{"signal": "TIM2_CH1", "target_pin": "PA15"}],
        "firmware": {"pins": "fw.c"},
    })
    data = json.loads(c.read_text(encoding="utf-8"))
    stage = gate.check_firmware(data, c, dev)
    assert stage["verdict"] == gate.PASS, stage
    assert any("TIM2_REMAP=1" in d for d in stage["detail"])


# ------------------------------------------------------------ 固件适配性

def fw_constraints(tmp_path, signal="CAN1_TX", pin="PB9"):
    return constraints(
        tmp_path, verified=True,
        extra={"pins_mapping": [{"signal": signal, "target_pin": pin, "board_net": pin}],
               "board_pins": [{"name": pin, "net": pin}],
               "firmware": {"pins": "fw.c"}},
    )

def test_firmware_mismatch_fails(tmp_path):
    firmware_c(tmp_path, signal="CAN1_TX", pin="PB8")
    rep = gate.run(fw_constraints(tmp_path), old_device(tmp_path, "STM32F407VGT6"),
                   None, DEVICE_PATH)
    stage = stages_of(rep)["固件适配性"]
    assert stage["verdict"] == gate.FAIL
    assert any("PB8" in r for r in stage["reasons"])

def test_firmware_missing_is_pending(tmp_path):
    rep = gate.run(
        constraints(tmp_path, extra={"pins_mapping": [{"signal": "CAN1_TX", "target_pin": "PB9"}],
                                     "board_pins": [{"name": "PB9", "net": "PB9"}],
                                     "firmware": {"pins": "nope.c"}}),
        old_device(tmp_path, "STM32F407VGT6"), None, DEVICE_PATH)
    assert stages_of(rep)["固件适配性"]["verdict"] == gate.PENDING

def test_firmware_mcu_mismatch_fails(tmp_path):
    firmware_c(tmp_path, mcu="STM32F103C8T6")
    rep = gate.run(fw_constraints(tmp_path), old_device(tmp_path, "STM32F407VGT6"),
                   None, DEVICE_PATH)
    assert stages_of(rep)["固件适配性"]["verdict"] == gate.FAIL


# ------------------------------------------------------------ 全绿

def test_all_green_yields_pass(tmp_path):
    elf = build_elf32(tmp_path / "app.elf", sample_sections())
    fw = firmware_c(tmp_path)
    _build_manifest(tmp_path, elf, fw)
    rep = gate.run(
        constraints(tmp_path, verified=True,
                    extra={"pins_mapping": [{"signal": "CAN1_TX", "target_pin": "PB9", "board_net": "PB9"}],
                           "board_pins": [{"name": "PB9", "net": "PB9"}],
                           "firmware": {"pins": "fw.c"},
                           "build": {"manifest": "manifest.json"}}),
        old_device(tmp_path, "STM32F407VGT6"), elf, verified_device_file(tmp_path))
    assert rep["verdict"] == gate.PASS, rep


# ------------------------------------------------------------ 判决优先级

def test_fail_beats_pending():
    assert max([gate.PENDING, gate.FAIL], key=lambda v: gate.RANK[v]) == gate.FAIL

def test_pending_beats_pass():
    assert max([gate.PASS, gate.PENDING], key=lambda v: gate.RANK[v]) == gate.PENDING

def test_report_is_json_serialisable(tmp_path):
    rep = gate.run(constraints(tmp_path), old_device(tmp_path, "STM32F103C8T6"),
                   None, DEVICE_PATH)
    json.dumps(rep, ensure_ascii=False)


# ------------------------------------------------------------ 固件时钟 / CAN

#: 真实 1.ioc 的关键片段（值都是实测值，转义写法照 CubeMX 原样）。
IOC_FIXTURE = (
    "Mcu.CPN=STM32F407VET6\n"
    "PB8.Signal=CAN1_RX\n"
    "RCC.HSE_VALUE=25000000\n"
    "RCC.PLLM=25\n"
    "RCC.PLLN=336\n"
    "RCC.PLLQ=7\n"
    "RCC.SYSCLKFreq_VALUE=168000000\n"
    "RCC.AHBFreq_Value=168000000\n"
    "RCC.APB1Freq_Value=42000000\n"
    "RCC.APB2Freq_Value=84000000\n"
    "RCC.VCOInputFreq_Value=1000000\n"
    "RCC.VCOOutputFreq_Value=336000000\n"
    "RCC.PLLCLKFreq_Value=168000000\n"
    "RCC.PLLQCLKFreq_Value=48000000\n"
    "RCC.APB1CLKDivider=RCC_HCLK_DIV4\n"
    "RCC.APB2CLKDivider=RCC_HCLK_DIV2\n"
    "CAN1.Prescaler=\\ 6\n"
    "CAN1.BS1=CAN_BS1_3TQ\n"
    "CAN1.BS2=CAN_BS2_3TQ\n"
    "CAN1.CalculateBaudRate=1000000\n"
)


def ioc_constraints(tmp_path, baud=1000000, sample=None):
    clock = clock_ok()
    clock["hse_hz"] = 25000000
    clock["pll"] = {"source": "HSE", "m": 25, "n": 336, "p": 2, "q": 7}
    can = {"baudrate_bps": baud}
    if sample is not None:
        can["sample_point_pct"] = sample
    clock["can_bit_timing"] = can
    return constraints(tmp_path, part="STM32F407VET6", verified=True, extra={
        "clock_requirements": clock,
        "pins_mapping": [{"signal": "CAN1_RX", "target_pin": "PB8", "board_net": "CAN1_RX"}],
        "board_pins": [{"name": "PB8", "net": "CAN1_RX"}],
        "firmware": {"pins": "fw.ioc"},
    })


def test_firmware_can_baud_matches(tmp_path):
    (tmp_path / "fw.ioc").write_text(IOC_FIXTURE, encoding="utf-8")
    rep = gate.run(ioc_constraints(tmp_path, baud=1000000),
                   old_device(tmp_path, "STM32F407VET6"),
                   None, DEVICE_PATH)
    assert stages_of(rep)["固件适配性"]["verdict"] == gate.PASS, stages_of(rep)["固件适配性"]


def test_firmware_can_baud_mismatch_fails(tmp_path):
    (tmp_path / "fw.ioc").write_text(IOC_FIXTURE, encoding="utf-8")
    rep = gate.run(ioc_constraints(tmp_path, baud=500000),
                   old_device(tmp_path, "STM32F407VET6"),
                   None, DEVICE_PATH)
    stage = stages_of(rep)["固件适配性"]
    assert stage["verdict"] == gate.FAIL
    assert any("波特率" in r and "1000000" in r for r in stage["reasons"])


def test_firmware_sample_point_target_enforced(tmp_path):
    (tmp_path / "fw.ioc").write_text(IOC_FIXTURE, encoding="utf-8")
    rep = gate.run(ioc_constraints(tmp_path, baud=1000000, sample=87.5),
                   old_device(tmp_path, "STM32F407VET6"), None, DEVICE_PATH)
    stage = stages_of(rep)["固件适配性"]
    assert stage["verdict"] == gate.FAIL
    assert any("采样点" in r for r in stage["reasons"])


def test_ioc_self_inconsistent_fails(tmp_path):
    bad = IOC_FIXTURE.replace("RCC.APB1Freq_Value=42000000",
                              "RCC.APB1Freq_Value=40000000")
    (tmp_path / "fw.ioc").write_text(bad, encoding="utf-8")
    rep = gate.run(ioc_constraints(tmp_path), old_device(tmp_path, "STM32F407VET6"),
                   None, DEVICE_PATH)
    stage = stages_of(rep)["固件适配性"]
    assert stage["verdict"] == gate.FAIL
    assert any("自相矛盾" in r for r in stage["reasons"])


def test_c_firmware_clock_mismatch_fails(tmp_path):
    (tmp_path / "fw.c").write_text(
        '#define TARGET_MCU "STM32F407VGT6"\n'
        'static const pin_cfg_t t[] = { {"CAN1_TX", "PB9", 9} };\n'
        "RCC_PLLCFGR = (25UL << 0) | (336UL << 6) | (0UL << 16) | (1UL << 22) | (7UL << 24);\n"
        "cfgr |= (0UL << 4);\ncfgr |= (5UL << 10);\ncfgr |= (4UL << 13);\n",
        encoding="utf-8")
    rep = gate.run(fw_constraints(tmp_path), old_device(tmp_path, "STM32F407VGT6"),
                   None, DEVICE_PATH)
    stage = stages_of(rep)["固件适配性"]
    assert stage["verdict"] == gate.FAIL
    assert any("PLL_M" in r for r in stage["reasons"])


def test_c_firmware_hse_define_is_compared(tmp_path):
    (tmp_path / "fw.c").write_text(
        '#define HSE_VALUE ((uint32_t)4000000)\n'
        '#define TARGET_MCU "STM32F407VGT6"\n'
        'static const pin_cfg_t t[] = { {"CAN1_TX", "PB9", 9} };\n'
        "RCC_PLLCFGR = (8UL << 0) | (336UL << 6) | (0UL << 16) | (1UL << 22) | (7UL << 24);\n"
        "cfgr |= (0UL << 4);\ncfgr |= (5UL << 10);\ncfgr |= (4UL << 13);\n",
        encoding="utf-8")
    rep = gate.run(fw_constraints(tmp_path), old_device(tmp_path, "STM32F407VGT6"),
                   None, DEVICE_PATH)
    stage = stages_of(rep)["固件适配性"]
    assert stage["verdict"] == gate.FAIL
    assert any("HSE" in r and "4000000" in r for r in stage["reasons"]), stage


# ------------------------------------------------------------ 旧板 → 新板

def board_device(tmp_path, pins, name="old.json", part="STM32F407VGT6"):
    data = {"mcu": {"part_number": part},
            "_provenance": {"kind": "synthetic"},
            "board_pins": [{"name": p, "net": n} for p, n in pins.items()]}
    return write(tmp_path, name, data)


def new_board(tmp_path, pins, kind="synthetic", name="new.json"):
    data = {"_provenance": {"kind": kind},
            "board_pins": [{"name": p, "net": n} for p, n in pins.items()]}
    return write(tmp_path, name, data)


def board_constraints(tmp_path, mapping=None):
    return constraints(tmp_path, extra={
        "pins_mapping": mapping or [],
        "board_pins": [{"name": "PA2", "net": "USART2_TX"}, {"name": "PA3", "net": ""}],
        "new_source": {"kind": "synthetic"},
    })


def test_board_change_undeclared_fails(tmp_path):
    rep = gate.run(
        board_constraints(tmp_path),
        board_device(tmp_path, {"PA2": "USART2_TX", "PA3": ""}),
        None, DEVICE_PATH,
        new_board(tmp_path, {"PA2": "", "PA3": "USART2_TX"}))
    stage = stages_of(rep)["旧板→新板变化"]
    assert stage["verdict"] == gate.FAIL
    assert rep["migration"]["verdict"] == gate.FAIL
    assert {c["pin"] for c in rep["board_change"]} == {"PA2", "PA3"}


def test_board_change_declared_passes(tmp_path):
    rep = gate.run(
        board_constraints(tmp_path, [{"signal": "USART2_TX", "target_pin": "PA3",
                                      "previous_pin": "PA2", "board_net": "USART2_TX"}]),
        board_device(tmp_path, {"PA2": "USART2_TX", "PA3": ""}),
        None, DEVICE_PATH,
        new_board(tmp_path, {"PA2": "", "PA3": "USART2_TX"}))
    stage = stages_of(rep)["旧板→新板变化"]
    assert stage["verdict"] == gate.PASS, stage


def test_board_change_missing_provenance_is_pending(tmp_path):
    p = new_board(tmp_path, {"PA2": "", "PA3": "USART2_TX"})
    data = json.loads(p.read_text(encoding="utf-8"))
    data.pop("_provenance")
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    rep = gate.run(board_constraints(tmp_path),
                   board_device(tmp_path, {"PA2": "USART2_TX", "PA3": ""}),
                   None, DEVICE_PATH, p)
    assert stages_of(rep)["旧板→新板变化"]["verdict"] == gate.PENDING


def test_board_change_needs_old_board_pins(tmp_path):
    old = {"mcu": {"part_number": "STM32F407VGT6"}, "_provenance": {"kind": "synthetic"}}
    rep = gate.run(board_constraints(tmp_path), write(tmp_path, "old.json", old),
                   None, DEVICE_PATH,
                   new_board(tmp_path, {"PA2": "", "PA3": "USART2_TX"}))
    assert stages_of(rep)["旧板→新板变化"]["verdict"] == gate.PENDING


def test_no_new_board_yields_migration_pending(tmp_path):
    rep = gate.run(board_constraints(tmp_path),
                   board_device(tmp_path, {"PA2": "USART2_TX", "PA3": ""}),
                   None, DEVICE_PATH)
    assert "旧板→新板变化" not in stages_of(rep)
    assert rep["migration"]["requested"] is False
    assert rep["migration"]["verdict"] == gate.PENDING


# ------------------------------------------------------------ 输出

def test_brief_render_is_one_line_per_stage(tmp_path):
    """--brief 给人看：每环节一行，只有不通过才列原因，没有 detail 与输入路径。"""
    case = REPO / "cases" / "case_m_crystal_mismatch"
    rep = gate.run(case / "constraints.json", case / "old_device.json",
                   REPO / "hardware" / "epoch20" / "firmware" / "epoch_main.elf",
                   REPO / "devices" / "stm32f407vet6.json")
    text = gate.render(rep, brief=True)
    stage_lines = [ln for ln in text.splitlines() if ln.startswith("[")]
    assert len(stage_lines) == len(rep["stages"])
    assert any("≠" in ln for ln in text.splitlines())      # 失败原因还在
    assert "输入：" not in text
    # 全量模式仍然有 detail
    full = gate.render(rep, brief=False)
    assert "输入：" in full


# ------------------------------------------------------------ 新板来源与迁移声明

def test_new_source_snapshot_mismatch_fails(tmp_path):
    """W 的单元形态：新板是 project 快照，约束引用的 sha256 是旧值 → 变化 FAIL。"""
    old = board_device(tmp_path, {"PA2": "USART2_TX", "PA3": ""})
    new = write(tmp_path, "new.json", {
        "_provenance": {"kind": "project", "enet_sha256": "b" * 64},
        "board_pins": [{"name": "PA2", "net": "USART2_TX"}, {"name": "PA3", "net": ""}],
    })
    c = constraints(tmp_path, extra={
        "pins_mapping": [],
        "new_source": {"kind": "project", "enet_sha256": "a" * 64},
    })
    rep = gate.run(c, old, None, DEVICE_PATH, new)
    stage = stages_of(rep)["旧板→新板变化"]
    assert stage["verdict"] == gate.FAIL
    assert "快照不一致" in stage["summary"]
    assert any("sha256" in r for r in stage["reasons"]), stage
    assert rep["board_change"] == []
    assert rep["verdict"] == gate.FAIL
    assert rep["migration"]["verdict"] == gate.FAIL


def test_new_source_kind_mismatch_fails(tmp_path):
    """AA 的单元形态：新板实际是 synthetic，约束却按 project 引用 → 来源类型 FAIL。"""
    old = board_device(tmp_path, {"PA2": "USART2_TX", "PA3": ""})
    new = new_board(tmp_path, {"PA2": "USART2_TX", "PA3": ""})   # kind="synthetic"
    c = constraints(tmp_path, extra={
        "pins_mapping": [],
        "new_source": {"kind": "project", "enet_sha256": "a" * 64},
    })
    rep = gate.run(c, old, None, DEVICE_PATH, new)
    stage = stages_of(rep)["旧板→新板变化"]
    assert stage["verdict"] == gate.FAIL
    assert "类型与声明不一致" in stage["summary"]
    assert any("project" in r and "synthetic" in r for r in stage["reasons"]), stage
    assert rep["verdict"] == gate.FAIL
    assert rep["migration"]["verdict"] == gate.FAIL


def test_unknown_new_source_kind_is_pending(tmp_path):
    """新板来源类型不在 project / synthetic 之内：不猜，PENDING。"""
    old = board_device(tmp_path, {"PA2": "USART2_TX", "PA3": ""})
    new = new_board(tmp_path, {"PA2": "USART2_TX", "PA3": ""}, kind="mystery")
    rep = gate.run(constraints(tmp_path), old, None, DEVICE_PATH, new)
    stage = stages_of(rep)["旧板→新板变化"]
    assert stage["verdict"] == gate.PENDING
    assert "未知的新板来源类型" in stage["summary"]
    assert any("只认识 project / synthetic" in r for r in stage["reasons"]), stage
    assert rep["verdict"] == gate.PENDING


def test_unknown_old_source_kind_is_pending(tmp_path):
    """旧板来源类型不在 synthetic / project 之内：不猜，PENDING。"""
    c = constraints(tmp_path, extra={"old_source": {"kind": "mystery"}})
    od = old_device(tmp_path, "STM32F407VGT6", kind="mystery")
    rep = gate.run(c, od, None, DEVICE_PATH)
    stage = stages_of(rep)["旧板事实来源"]
    assert stage["verdict"] == gate.PENDING
    assert "未知的来源类型" in stage["summary"]
    assert any("只认识 synthetic / project" in r for r in stage["reasons"]), stage
    assert rep["verdict"] == gate.PENDING


def test_previous_pin_declares_only_its_old_pin(tmp_path):
    """previous_pin 让「只出现在旧板侧」的变化算已声明；它不能替别的脚背书。"""
    old = board_device(tmp_path, {"PA2": "USART2_TX", "PA3": "USART2_TX"})
    # PA3 新旧都接 USART2_TX（没变）；唯一变化是旧脚 PA2 断开，只写在 previous_pin 里。
    new = new_board(tmp_path, {"PA2": "", "PA3": "USART2_TX"})
    c = constraints(tmp_path, extra={
        "pins_mapping": [{"signal": "USART2_TX", "target_pin": "PA3",
                          "previous_pin": "PA2", "board_net": "USART2_TX"}],
        "new_source": {"kind": "synthetic"},
    })
    old_dict, new_dict = (json.loads(p.read_text(encoding="utf-8")) for p in (old, new))
    stage = gate.check_board_change(
        json.loads(c.read_text(encoding="utf-8")), old_dict, new_dict)
    assert stage["verdict"] == gate.PASS, stage
    assert [(x["pin"], x["old_net"], x["new_net"], x["declared"])
            for x in stage["changes"]] == [("PA2", "USART2_TX", "", True)]
    assert any("PA2" in d and "已声明" in d for d in stage["detail"])

    # 再改一个既不在 target_pin 也不在 previous_pin 的脚 → 仍 FAIL
    new2 = new_board(tmp_path, {"PA2": "", "PA3": "USART2_TX", "PA4": "LED"},
                     name="new2.json")
    stage2 = gate.check_board_change(
        json.loads(c.read_text(encoding="utf-8")), old_dict,
        json.loads(new2.read_text(encoding="utf-8")))
    assert stage2["verdict"] == gate.FAIL
    undeclared = {x["pin"]: x["declared"] for x in stage2["changes"]}
    assert undeclared == {"PA2": True, "PA4": False}
    assert any("PA4" in r and "没有声明" in r for r in stage2["reasons"]), stage2


# ------------------------------------------------------------ 新案例整案（U/V/W/AA/AD/Z）

def run_case(name):
    """按 case.json 的路径引用跑真实案例，返回 gate 报告。"""
    case_dir = REPO / "cases" / name
    spec = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))

    def res(key, default=None):
        rel = spec.get(key)
        return (case_dir / rel).resolve() if rel else default

    return gate.run(res("constraints"), res("old"), res("elf"),
                    res("device", DEVICE_PATH), res("new"))


def test_case_u_declared_net_mismatch_fails_change_and_pins():
    """U：K 的约束把 CAN1_TX 的网络名写回旧值 → 变化 FAIL 且引脚 FAIL（其余 PASS）。"""
    rep = run_case("case_u_declared_net_wrong")
    stages = stages_of(rep)
    assert rep["verdict"] == gate.FAIL
    for name in ("旧板→新板变化", "引脚占用与复用"):
        assert stages[name]["verdict"] == gate.FAIL, name
    change_reasons = stages["旧板→新板变化"]["reasons"]
    assert any("PD1" in r and "CAN_2_TX" in r and "CAN_1_TX" in r for r in change_reasons)
    pin_reasons = stages["引脚占用与复用"]["reasons"]
    assert any("PD1" in r and "CAN_2_TX" in r and "CAN_1_TX" in r for r in pin_reasons)
    for name in ("型号一致性", "旧板事实来源", "板载晶振", "固件适配性",
                 "时钟与 CAN 位时序", "固件体积"):
        assert stages[name]["verdict"] == gate.PASS, name
    # 4 个变化脚都在映射里（declared=True）：FAIL 来自网络名写错，不是漏声明
    changes = {c["pin"]: c for c in rep["board_change"]}
    assert {p: c["declared"] for p, c in changes.items()} == {
        "PB12": True, "PB6": True, "PD0": True, "PD1": True}
    assert changes["PD1"]["new_net"] == "CAN_2_TX"


def test_case_v_old_source_kind_fails_without_skipping_downstream():
    """V：真实工程旧板却按 synthetic 引用 → 来源 FAIL；后续判据照常执行且全 PASS。"""
    rep = run_case("case_v_old_source_kind")
    stages = stages_of(rep)
    assert rep["verdict"] == gate.FAIL
    src = stages["旧板事实来源"]
    assert src["verdict"] == gate.FAIL
    assert "类型不一致" in src["summary"]
    assert any("synthetic" in r and "project" in r for r in src["reasons"]), src
    for name in ("型号一致性", "板载晶振", "引脚占用与复用", "固件适配性",
                 "时钟与 CAN 位时序", "固件体积"):
        assert stages[name].get("skipped") is None, name
        assert stages[name]["verdict"] == gate.PASS, name


def test_case_w_new_snapshot_stale_fails_change_stage():
    """W：new_source.enet_sha256 指向旧值 → 变化 FAIL；摘要校验先于网表 diff。"""
    rep = run_case("case_w_new_snapshot_stale")
    stages = stages_of(rep)
    assert rep["verdict"] == gate.FAIL
    assert rep["migration"]["verdict"] == gate.FAIL
    change = stages["旧板→新板变化"]
    assert change["verdict"] == gate.FAIL
    assert "快照不一致" in change["summary"]
    assert any("sha256" in r for r in change["reasons"]), change
    # 摘要不通过时不再做网表 diff，后续环节仍按 K 的事实 PASS
    assert rep["board_change"] == []
    for name in ("型号一致性", "旧板事实来源", "板载晶振", "引脚占用与复用",
                 "固件适配性", "时钟与 CAN 位时序", "固件体积"):
        assert stages[name]["verdict"] == gate.PASS, name


def test_case_aa_new_source_kind_mismatch_fails():
    """AA：派生新板是 synthetic，约束却写 new_source.kind=project → 变化 FAIL。"""
    rep = run_case("case_aa_new_source_kind")
    stages = stages_of(rep)
    assert rep["verdict"] == gate.FAIL
    assert rep["migration"]["verdict"] == gate.FAIL
    change = stages["旧板→新板变化"]
    assert change["verdict"] == gate.FAIL
    assert "类型与声明不一致" in change["summary"]
    assert any("project" in r and "synthetic" in r for r in change["reasons"]), change
    assert rep["board_change"] == []
    for name in ("型号一致性", "旧板事实来源", "板载晶振", "引脚占用与复用",
                 "固件适配性", "时钟与 CAN 位时序", "固件体积"):
        assert stages[name]["verdict"] == gate.PASS, name


def test_case_ad_hse_fallback_passes():
    """AD：G 的板子去掉 crystals、只留 mcu.hse_hz=25MHz → 晶振判据走退路并 PASS。"""
    case_dir = REPO / "cases" / "case_ad_hse_fallback"
    spec = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    old = json.loads((case_dir / spec["old"]).read_text(encoding="utf-8"))
    assert not old.get("crystals"), "AD 必须没有 MHz 晶振记录，才走 mcu.hse_hz 退路"
    assert old["mcu"]["hse_hz"] == 25000000

    rep = run_case("case_ad_hse_fallback")
    stages = stages_of(rep)
    assert rep["verdict"] == gate.PASS, stages
    crystal = stages["板载晶振"]
    assert crystal["verdict"] == gate.PASS
    assert "一致" in crystal["summary"]
    assert any("25000000" in d for d in crystal["detail"]), crystal["detail"]


def test_case_z_rtc_only_crystal_stage_pending():
    """Z：只有 32.768kHz RTC 晶振、没有 mcu.hse_hz → 晶振 PENDING（其余按 G 全 PASS）。"""
    case_dir = REPO / "cases" / "case_z_rtc_only"
    spec = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    old = json.loads((case_dir / spec["old"]).read_text(encoding="utf-8"))
    assert len(old["crystals"]) == 1 and "32.768kHz" in old["crystals"][0]["value"]
    assert not old["mcu"].get("hse_hz"), "Z 必须没有 mcu.hse_hz 退路"

    rep = run_case("case_z_rtc_only")
    stages = stages_of(rep)
    assert rep["verdict"] == gate.PENDING
    crystal = stages["板载晶振"]
    assert crystal["verdict"] == gate.PENDING
    assert "无法判定" in crystal["summary"]
    assert any("没有晶振记录" in r for r in crystal["reasons"]), crystal
    # LSE 不参与 HSE 判定，也不会把时钟/固件/体积拖成 PENDING
    for name in ("时钟与 CAN 位时序", "固件适配性", "固件体积"):
        assert stages[name]["verdict"] == gate.PASS, name


# ------------------------------------------------------------ 新板语义（--new）

def new_board_file(tmp_path, name, part="STM32F407VGT6", crystals=None,
                   pins=None, kind="synthetic"):
    data = {
        "_provenance": {"kind": kind},
        "board_pins": [{"name": p, "net": n}
                       for p, n in (pins or {"PA2": "USART2_TX", "PA3": ""}).items()],
    }
    if part:
        data["mcu"] = {"part_number": part}
    if crystals is not None:
        data["crystals"] = crystals
    return write(tmp_path, name, data)


def test_unreadable_new_board_cannot_yield_pass():
    """给了 --new 却读不出来：总判决必须 PENDING，不能当作「没给新板」放行。"""
    case = REPO / "cases" / "case_g_real_hold"
    rep = gate.run(case / "constraints.json", case / "old_device.json",
                   REPO / "hardware" / "epoch20" / "firmware" / "epoch_main.elf",
                   REPO / "devices" / "stm32f407vet6.json", REPO / "README.md")
    stages = stages_of(rep)
    assert rep["verdict"] == gate.PENDING, rep["verdict"]
    assert stages["旧板→新板变化"]["verdict"] == gate.PENDING
    assert "无法读取" in stages["旧板→新板变化"]["summary"]
    assert rep["migration"]["verdict"] == gate.PENDING


def test_model_check_uses_new_board_mcu(tmp_path):
    """跨主控迁移：旧板是 F103，新板与目标都是 F407 → 型号判据按新板 PASS。"""
    old = old_device(tmp_path, "STM32F103C8T6")
    new = new_board_file(tmp_path, "new.json", part="STM32F407VGT6")
    c = constraints(tmp_path, part="STM32F407VGT6", verified=True,
                    extra={"new_source": {"kind": "synthetic"}})
    rep = gate.run(c, old, None, DEVICE_PATH, new)
    stage = stages_of(rep)["型号一致性"]
    assert stage["verdict"] == gate.PASS, stage
    assert any("旧板实际 = STM32F103C8T6" in d for d in stage["detail"]), stage


def test_model_check_rejects_wrong_new_board_mcu(tmp_path):
    """新板主控与目标不一致仍要 FAIL；旧板对得上也不能替新板背书。"""
    old = old_device(tmp_path, "STM32F407VGT6")
    new = new_board_file(tmp_path, "new.json", part="STM32F103C8T6")
    c = constraints(tmp_path, part="STM32F407VGT6", verified=True,
                    extra={"new_source": {"kind": "synthetic"}})
    rep = gate.run(c, old, None, DEVICE_PATH, new)
    assert stages_of(rep)["型号一致性"]["verdict"] == gate.FAIL
    assert rep["verdict"] == gate.FAIL


def test_crystal_check_uses_new_board(tmp_path):
    """换晶振：旧板 25MHz、新板 8MHz、约束按新板写 8MHz → 晶振 PASS。"""
    old = old_device(tmp_path, "STM32F407VGT6",
                     crystals=[{"designator": "X1", "value": "25MHz ±10ppm 12pF"}])
    new = new_board_file(tmp_path, "new.json", part="STM32F407VGT6",
                         crystals=[{"designator": "X1", "value": "8MHz"}])
    c = constraints(tmp_path, part="STM32F407VGT6", verified=True,
                    extra={"new_source": {"kind": "synthetic"}})
    rep = gate.run(c, old, None, DEVICE_PATH, new)
    stage = stages_of(rep)["板载晶振"]
    assert stage["verdict"] == gate.PASS, stage
    assert "新板晶振" in stage["summary"]


def test_crystal_check_rejects_new_board_mismatch(tmp_path):
    """约束跟着旧板写 8MHz，但新板已经换成 25MHz → 晶振 FAIL。"""
    old = old_device(tmp_path, "STM32F407VGT6",
                     crystals=[{"designator": "X1", "value": "8MHz"}])
    new = new_board_file(tmp_path, "new.json", part="STM32F407VGT6",
                         crystals=[{"designator": "X1", "value": "25MHz"}])
    c = constraints(tmp_path, part="STM32F407VGT6", verified=True,
                    extra={"new_source": {"kind": "synthetic"}})
    rep = gate.run(c, old, None, DEVICE_PATH, new)
    stage = stages_of(rep)["板载晶振"]
    assert stage["verdict"] == gate.FAIL, stage
    assert any("25000000" in r and "8000000" in r for r in stage["reasons"]), stage


def test_new_board_missing_mcu_and_crystal_is_pending_not_old_fallback(tmp_path):
    """新板没写主控/晶振：PENDING，不许退回旧板事实补位。"""
    old = old_device(tmp_path, "STM32F407VGT6")
    new = new_board_file(tmp_path, "new.json", part=None, crystals=None)
    c = constraints(tmp_path, part="STM32F407VGT6", verified=True,
                    extra={"new_source": {"kind": "synthetic"}})
    rep = gate.run(c, old, None, DEVICE_PATH, new)
    stages = stages_of(rep)
    assert stages["型号一致性"]["verdict"] == gate.PENDING
    assert "新板" in stages["型号一致性"]["summary"]
    assert stages["板载晶振"]["verdict"] == gate.PENDING
    assert "新板" in stages["板载晶振"]["summary"]


def test_missing_new_source_is_pending(tmp_path):
    """给了 --new 但约束没声明 new_source：迁移结论 PENDING，不能当 PASS。"""
    old = board_device(tmp_path, {"PA2": "USART2_TX", "PA3": ""})
    new = new_board(tmp_path, {"PA2": "", "PA3": "USART2_TX"})
    c = constraints(tmp_path, extra={"pins_mapping": []})
    rep = gate.run(c, old, None, DEVICE_PATH, new)
    stage = stages_of(rep)["旧板→新板变化"]
    assert stage["verdict"] == gate.PENDING, stage
    assert "未声明新板事实来源" in stage["summary"]
    assert any("new_source" in r for r in stage["reasons"]), stage
    assert rep["verdict"] != gate.PASS


def test_new_source_without_kind_is_pending(tmp_path):
    old = board_device(tmp_path, {"PA2": "USART2_TX", "PA3": ""})
    new = new_board(tmp_path, {"PA2": "", "PA3": "USART2_TX"})
    c = constraints(tmp_path, extra={"pins_mapping": [], "new_source": {}})
    rep = gate.run(c, old, None, DEVICE_PATH, new)
    stage = stages_of(rep)["旧板→新板变化"]
    assert stage["verdict"] == gate.PENDING, stage
    assert "new_source.kind" in " ".join(stage["reasons"])


def test_firmware_without_can_is_not_reported_as_can_consistent(tmp_path):
    """约束声明了 CAN、固件没声明：只能写「CAN 未比对」，不能写「CAN 一致」。"""
    firmware_c(tmp_path)
    rep = gate.run(fw_constraints(tmp_path), old_device(tmp_path, "STM32F407VGT6"),
                   None, DEVICE_PATH)
    stage = stages_of(rep)["固件适配性"]
    assert stage["verdict"] == gate.PASS, stage
    assert "CAN 未比对" in stage["summary"], stage


def test_case_b_is_a_real_cross_mcu_fixture():
    """案例 B：旧板 F103、新板 F407 与目标 F407；型号/晶振读新板，变化判据执行。"""
    rep = run_case("case_b_clock")
    stages = stages_of(rep)
    assert rep["verdict"] == gate.PASS, rep["verdict"]
    model = stages["型号一致性"]
    assert model["verdict"] == gate.PASS
    assert any("旧板实际 = STM32F103C8T6" in d for d in model["detail"]), model
    assert stages["板载晶振"]["verdict"] == gate.PASS
    assert stages["旧板→新板变化"]["verdict"] == gate.PASS


# ------------------------------------------------------------ 构建绑定

def _build_manifest(tmp_path, elf: Path, fw: Path, sources: list[Path] | None = None):
    def sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()
    sources = sources or [fw]
    data = {
        "schema_version": "1.0",
        "firmware": {"path": fw.name, "sha256": sha(fw)},
        "elf": {"path": elf.name, "sha256": sha(elf)},
        "sources": [{"path": str(s), "sha256": sha(s)} for s in sources],
    }
    return write(tmp_path, "manifest.json", data)


def _binding_constraints(tmp_path, manifest="manifest.json"):
    c = constraints(tmp_path, extra={"firmware": {"pins": "fw.c"},
                                     "build": {"manifest": manifest}})
    return c


def test_build_binding_missing_manifest_is_pending(tmp_path):
    elf = tmp_path / "app.elf"
    elf.write_bytes(b"ELF")
    fw = tmp_path / "fw.c"
    fw.write_text("int main(void){return 0;}\n", encoding="utf-8")
    c = _binding_constraints(tmp_path)
    stage = gate.check_build_binding(json.loads(c.read_text(encoding="utf-8")), c, elf)
    assert stage["verdict"] == gate.PENDING
    assert "清单" in stage["summary"]


def test_build_binding_matches_elf_and_firmware(tmp_path):
    elf = tmp_path / "app.elf"
    elf.write_bytes(b"ELF")
    fw = tmp_path / "fw.c"
    fw.write_text("int main(void){return 0;}\n", encoding="utf-8")
    manifest = _build_manifest(tmp_path, elf, fw)
    c = _binding_constraints(tmp_path, manifest=manifest.name)
    stage = gate.check_build_binding(json.loads(c.read_text(encoding="utf-8")), c, elf)
    assert stage["verdict"] == gate.PASS, stage

    # 清单不能靠「源码列表为空」拿 PASS。
    empty = json.loads(manifest.read_text(encoding="utf-8"))
    empty["sources"] = []
    empty_path = write(tmp_path, "empty-sources.json", empty)
    c_empty = _binding_constraints(tmp_path, manifest=empty_path.name)
    assert gate.check_build_binding(
        json.loads(c_empty.read_text(encoding="utf-8")), c_empty, elf)["verdict"] == gate.PENDING

    # B 的最小固件把链接脚本放在 manifest.linker；它也必须被绑定。
    link = tmp_path / "link.ld"
    link.write_text("MEMORY { FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 1M }\n", encoding="utf-8")
    linked = json.loads(manifest.read_text(encoding="utf-8"))
    linked["linker"] = {"path": str(link), "sha256": hashlib.sha256(link.read_bytes()).hexdigest()}
    linked_path = write(tmp_path, "with-linker.json", linked)
    c_linked = _binding_constraints(tmp_path, manifest=linked_path.name)
    assert gate.check_build_binding(
        json.loads(c_linked.read_text(encoding="utf-8")), c_linked, elf)["verdict"] == gate.PASS
    link.write_text("MEMORY { FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 2M }\n", encoding="utf-8")
    assert gate.check_build_binding(
        json.loads(c_linked.read_text(encoding="utf-8")), c_linked, elf)["verdict"] == gate.FAIL


def test_build_binding_rejects_changed_elf_or_firmware(tmp_path):
    elf = tmp_path / "app.elf"
    elf.write_bytes(b"ELF")
    fw = tmp_path / "fw.c"
    fw.write_text("int main(void){return 0;}\n", encoding="utf-8")
    manifest = _build_manifest(tmp_path, elf, fw)
    c = _binding_constraints(tmp_path, manifest=manifest.name)
    cobj = json.loads(c.read_text(encoding="utf-8"))

    elf.write_bytes(b"OLD-ELF")
    assert gate.check_build_binding(cobj, c, elf)["verdict"] == gate.FAIL
    elf.write_bytes(b"ELF")
    fw.write_text("int main(void){return 1;}\n", encoding="utf-8")
    assert gate.check_build_binding(cobj, c, elf)["verdict"] == gate.FAIL


def test_build_binding_rejects_changed_source(tmp_path):
    elf = tmp_path / "app.elf"
    elf.write_bytes(b"ELF")
    fw = tmp_path / "fw.c"
    fw.write_text("int main(void){return 0;}\n", encoding="utf-8")
    src = tmp_path / "startup.c"
    src.write_text("void reset(void){}\n", encoding="utf-8")
    manifest = _build_manifest(tmp_path, elf, fw, [fw, src])
    c = _binding_constraints(tmp_path, manifest=manifest.name)
    cobj = json.loads(c.read_text(encoding="utf-8"))
    src.write_text("void reset(void){for(;;);}\n", encoding="utf-8")
    assert gate.check_build_binding(cobj, c, elf)["verdict"] == gate.FAIL


# ------------------------------------------------------------ IRQ / DMA（N4）

def test_irq_check_accepts_f407_name_and_rejects_f103_only_name():
    ok = gate.check_irq_dma({"irqs": ["OTG_FS_IRQn"], "dma": []}, DEVICE)
    assert ok["problems"] == [], ok
    bad = gate.check_irq_dma({"irqs": ["USB_LP_CAN1_RX0_IRQn"], "dma": []}, DEVICE)
    assert any("USB_LP_CAN1_RX0_IRQn" in r for r in bad["problems"]), bad


def test_dma_check_uses_target_mapping():
    good = gate.check_irq_dma({
        "irqs": [], "dma": [{"handle": "hdma_usart1_rx", "request": "USART1_RX",
                             "controller": "DMA2", "stream": 2, "channel": 4}]}, DEVICE)
    assert good["problems"] == [] and good["pending"] == [], good
    bad = gate.check_irq_dma({
        "irqs": [], "dma": [{"handle": "hdma_usart1_rx", "request": "USART1_RX",
                             "controller": "DMA1", "stream": None, "channel": 5}]}, DEVICE)
    assert any("USART1_RX" in r for r in bad["problems"]), bad

    f103 = json.loads((REPO / "devices" / "stm32f103c8t6.json").read_text(encoding="utf-8"))
    ok_f103 = gate.check_irq_dma({
        "irqs": [], "dma": [{"handle": "hdma_usart1_rx", "request": "USART1_RX",
                             "controller": "DMA1", "stream": None, "channel": 5}]}, f103)
    assert ok_f103["problems"] == [], ok_f103
    bad_f103 = gate.check_irq_dma({
        "irqs": [], "dma": [{"handle": "hdma_usart1_rx", "request": "USART1_RX",
                             "controller": "DMA2", "stream": 2, "channel": 4}]}, f103)
    assert any("USART1_RX" in r for r in bad_f103["problems"]), bad_f103

    missing_channel = gate.check_irq_dma({
        "irqs": [], "dma": [{"request": "USART1_RX", "controller": "DMA2",
                             "stream": 2, "channel": None}]}, DEVICE)
    assert missing_channel["problems"] == []
    assert any("channel" in r for r in missing_channel["pending"]), missing_channel
    unmapped = gate.check_irq_dma({
        "irqs": [], "dma": [], "dma_unmapped": ["USART1_RX"]}, DEVICE)
    assert unmapped["problems"] == []
    assert any("USART1_RX" in r for r in unmapped["pending"]), unmapped


def test_irq_dma_case_ae_fails_for_legacy_f103_declarations():
    rep = run_case("case_ae_irq_dma")
    stage = stages_of(rep)["固件适配性"]
    assert rep["verdict"] == gate.FAIL
    assert stage["verdict"] == gate.FAIL
    assert any("USB_LP_CAN1_RX0_IRQn" in r for r in stage["reasons"]), stage
    assert any("USART1_RX" in r for r in stage["reasons"]), stage
