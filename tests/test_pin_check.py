"""pin_check 的测试。

用一份手写的小 XML 夹具验证解析与判定；再用仓库里那份 ST 官方数据做一次真实核对
（后者证明"官方数据里 PB8 确实能当 CAN1_RX"不是我们编的）。
"""

from pathlib import Path

import pin_check

REPO = Path(__file__).resolve().parent.parent
OFFICIAL = REPO / "devices" / "evidence" / "STM32F407VGTx.pin-data.xml"

FIXTURE = """<?xml version="1.0" encoding="UTF-8"?>
<Mcu xmlns="http://dummy.com">
  <Pin Name="VSS" Position="10" Type="Power"/>
  <Pin Name="PB8" Position="95" Type="I/O">
    <Signal Name="CAN1_RX"/>
    <Signal Name="I2C1_SCL"/>
  </Pin>
  <Pin Name="PA11" Position="70" Type="I/O">
    <Signal Name="CAN1_RX"/>
    <Signal Name="USB_OTG_FS_DM"/>
  </Pin>
</Mcu>
"""


def write_fixture(tmp_path):
    path = tmp_path / "mcu.xml"
    path.write_text(FIXTURE, encoding="utf-8")
    return path


def test_self_closing_pin_does_not_swallow_following_pins(tmp_path):
    pins = pin_check.load_pin_data(write_fixture(tmp_path))
    # VSS 是自闭合标签，必须仍然是一个独立引脚；PB8 不能被它吞掉。
    assert "VSS" in pins and pins["VSS"] == set()
    assert pins["PB8"] == {"CAN1_RX", "I2C1_SCL"}
    assert pins["PA11"] == {"CAN1_RX", "USB_OTG_FS_DM"}


def test_check_accepts_supported_signal(tmp_path):
    pins = pin_check.load_pin_data(write_fixture(tmp_path))
    r = pin_check.check(pins, "CAN1_RX", "PB8")
    assert r["ok"] is True and r["matched"] == "CAN1_RX"


def test_check_rejects_wrong_signal_and_suggests_relatives(tmp_path):
    pins = pin_check.load_pin_data(write_fixture(tmp_path))
    r = pin_check.check(pins, "CAN1_TX", "PA11")
    assert r["ok"] is False
    assert "CAN1_RX" in r["reason"]


def test_unknown_pin_is_rejected(tmp_path):
    pins = pin_check.load_pin_data(write_fixture(tmp_path))
    r = pin_check.check(pins, "CAN1_TX", "PZ99")
    assert r["ok"] is False
    assert "没有这个引脚" in r["reason"]


def test_signal_alias_maps_usb_names(tmp_path):
    pins = pin_check.load_pin_data(write_fixture(tmp_path))
    assert pin_check.check(pins, "USB_DM", "PA11")["ok"] is True
    assert pin_check.normalize("USB_D-") == "USB_OTG_FS_DM"


def test_official_data_confirms_blue_pill_can_pins():
    # 这条不是夹具：数据是仓库里固化的 ST 官方文件。
    pins = pin_check.load_pin_data(OFFICIAL)
    assert pin_check.check(pins, "CAN1_TX", "PB9")["ok"] is True
    assert pin_check.check(pins, "CAN1_RX", "PB8")["ok"] is True
    assert pin_check.check(pins, "USB_DM", "PA11")["ok"] is True
    assert pin_check.check(pins, "CAN1_TX", "PA11")["ok"] is False


def test_official_data_pb9_is_not_can2_rx_and_pb8_is_can1_rx():
    # 案例 R 的判据依据：PB9 只有 CAN1_TX，不能当 CAN2_RX；CAN2_RX 实际在 PB12/PB5。
    pins = pin_check.load_pin_data(OFFICIAL)
    assert "CAN2_RX" not in pins["PB9"]
    r = pin_check.check(pins, "CAN2_RX", "PB9")
    assert r["ok"] is False and r["matched"] is None
    assert "PB9 不支持 CAN2_RX" in r["reason"]
    assert "CAN1_TX" in r["available"]          # 该脚真正支持的 CAN 功能是 CAN1_TX

    assert "CAN1_RX" in pins["PB8"]
    assert pin_check.check(pins, "CAN1_RX", "PB8")["ok"] is True
    assert pin_check.check(pins, "CAN2_RX", "PB12")["ok"] is True


def test_f103_official_pin_data_covers_blue_pill_usb_and_can():
    path = REPO / "devices" / "evidence" / "STM32F103C8Tx.pin-data.xml"
    pins = pin_check.load_pin_data(path)
    assert len(pins) == 48
    for signal, pin in (("USB_DM", "PA11"), ("USB_DP", "PA12"),
                        ("CAN1_TX", "PB9"), ("CAN1_RX", "PB8")):
        assert pin_check.check(pins, signal, pin)["ok"] is True, (signal, pin)
    # F103 没有 CAN2；PB9 也不能当 CAN2_RX。
    assert pin_check.check(pins, "CAN2_RX", "PB9")["ok"] is False
    assert pin_check.check(pins, "CAN1_RX", "PA11")["ok"] is True  # PA11 的 CANRX 重映射


def test_f407_pa0_wkup_and_timer_signal_alias():
    """官方 XML 的 PA0-WKUP 就是约束里的 PA0；TIM2_CH1 在 PA0/PA15/PA5 均可复用。"""
    pins = pin_check.load_pin_data(OFFICIAL)
    assert pin_check.check(pins, "TIM2_CH1", "PA0")["ok"] is True
    assert pin_check.check(pins, "TIM2_CH1", "PA15")["ok"] is True
    assert pin_check.check(pins, "ADC1_IN0", "PA0")["ok"] is True
    assert pin_check.find_af(pin_check.load_af_map(
        REPO / "devices" / "evidence" / "STM32F407VGTx.af-map.json"),
        "PA15", "TIM2_CH1")["af"] == 1


def test_f103_adc_shared_channel_and_timer_names():
    """DS5319 Table 5 的 ADC12_INx / TIM2_CH1_ 是实际信号名的等价写法。"""
    pins = pin_check.load_pin_data(
        REPO / "devices" / "evidence" / "STM32F103C8Tx.pin-data.xml")
    for signal, pin in (("ADC1_IN0", "PA0"), ("ADC2_IN0", "PA0"),
                        ("ADC1_IN9", "PB1"), ("TIM2_CH1", "PA0"),
                        ("TIM2_CH1", "PA15")):
        assert pin_check.check(pins, signal, pin)["ok"] is True, (signal, pin)
