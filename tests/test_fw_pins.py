"""fw_pins.py 的解析测试：提取为主；缺 CAN 配置的提示路径直接调 gate.check_firmware。"""

import json
from pathlib import Path

import fw_pins
import gate

REPO = Path(__file__).resolve().parent.parent


def test_parse_ioc_lines(tmp_path):
    p = tmp_path / "x.ioc"
    p.write_text(
        "Mcu.CPN=STM32F407VET6\n"
        "PA0-WKUP.Signal=UART4_TX\n"
        "PB8.Signal=CAN1_RX\n"
        "PB9.Signal=CAN1_TX\n"
        "PB9.GPIO_Label=unused\n",
        encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["mcu"] == "STM32F407VET6"
    assert info["pins"] == {"PA0": "UART4_TX", "PB8": "CAN1_RX", "PB9": "CAN1_TX"}
    assert info["signals"]["CAN1_RX"] == "PB8"


def test_parse_c_table(tmp_path):
    p = tmp_path / "main.c"
    p.write_text(
        '#define TARGET_MCU "STM32F407VGT6"\n'
        "static const pin_cfg_t t[] = {\n"
        '    {"CAN1_TX", "PB9", 9},\n'
        '    {"USB_DM", "PA11", 10},\n'
        "};\n",
        encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["mcu"] == "STM32F407VGT6"
    assert info["pins"] == {"PB9": "CAN1_TX", "PA11": "USB_DM"}
    assert info["pin_af"] == {"CAN1_TX": 9, "USB_DM": 10}


def test_parse_c_spl_gpio_init(tmp_path):
    p = tmp_path / "main.c"
    p.write_text(
        "/* GPIO_InitStructure.GPIO_Pin = GPIO_Pin_0; */\n"
        "GPIO_InitTypeDef GPIO_InitStructure;\n"
        "GPIO_InitStructure.GPIO_Pin = GPIO_Pin_13;\n"
        "GPIO_InitStructure.GPIO_Mode = GPIO_Mode_Out_PP;\n"
        "GPIO_Init(GPIOC, &GPIO_InitStructure);\n",
        encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["pins"] == {"PC13": "GPIO_PC13"}
    assert info["signals"] == {"GPIO_PC13": "PC13"}
    assert info["spl_gpio"] == [{
        "pin": "PC13", "port": "GPIOC", "mask": "GPIO_Pin_13",
        "mode": "GPIO_Mode_Out_PP", "signal": "GPIO_PC13"}]


def test_parse_c_spl_gpio_init_multiple_pins(tmp_path):
    p = tmp_path / "multi.c"
    p.write_text(
        "GPIO_InitTypeDef s;\n"
        "s.GPIO_Pin = GPIO_Pin_6 | GPIO_Pin_7;\n"
        "s.GPIO_Mode = GPIO_Mode_Out_PP;\n"
        "GPIO_Init(GPIOB, &s);\n",
        encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["pins"] == {"PB6": "GPIO_PB6", "PB7": "GPIO_PB7"}
    assert [x["pin"] for x in info["spl_gpio"]] == ["PB6", "PB7"]


def test_clock_from_spl_system_stm32f10x():
    p = REPO / "hardware" / "piebbcsw" / "firmware" / "system_stm32f10x.c"
    ck = fw_pins._clock_from_spl_system(p.read_text(encoding="utf-8"))
    assert ck["source"] == "spl"
    assert ck["pll"] == {"m": 1, "n": 9, "p": 1, "q": None}
    assert ck["sysclk_hz"] == 72_000_000
    assert ck["pclk1_hz"] == 36_000_000
    assert ck["pclk2_hz"] == 72_000_000
    assert ck["sysclk_source"] == "HSE"


def test_parse_ioc_resolves_tim_and_adc_shared_signals(tmp_path):
    p = tmp_path / "1.ioc"
    p.write_text(
        "Mcu.CPN=STM32F407VGT6\n"
        "PA8.Signal=S_TIM1_CH1\n"
        "SH.S_TIM1_CH1.0=TIM1_CH1,PWM Generation1 CH1\n"
        "SH.S_TIM1_CH1.ConfNb=1\n"
        "PA0.Signal=ADCx_IN0\n"
        "SH.ADCx_IN0.0=ADC1_IN0,IN0\n"
        "SH.ADCx_IN0.1=ADC2_IN0,IN0\n"
        "SH.ADCx_IN0.ConfNb=2\n",
        encoding="utf-8")
    info = fw_pins.extract(p)
    # pins 保留 .ioc 原样（历史题面的 SHA 依赖它）；signals 用 SH 解析后的实例。
    assert info["pins"]["PA8"] == "S_TIM1_CH1"
    assert info["signals"]["TIM1_CH1"] == "PA8"
    assert info["pins"]["PA0"] == "ADCx_IN0"
    assert info["pin_signals"]["PA0"] == ["ADC1_IN0", "ADC2_IN0"]
    assert info["signals"]["ADC2_IN0"] == "PA0"


def test_parse_c_afio_remap_macros(tmp_path):
    p = tmp_path / "fw.c"
    p.write_text(
        '#define TARGET_MCU "STM32F103C8T6"\n'
        "void msp(void) {\n"
        "  __HAL_AFIO_REMAP_TIM2_PARTIAL_1();\n"
        "  __HAL_AFIO_REMAP_TIM3_ENABLE();\n"
        "}\n"
        'static const pin_cfg_t t[] = {{"TIM2_CH1", "PA15", 1}};\n',
        encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["afio_remap"] == {"TIM2": 1, "TIM3": 3}
    assert info["pin_af"] == {"TIM2_CH1": 1}


def test_normalize_mcu_strips_reel_suffix():
    assert fw_pins.normalize_mcu("STM32F407VET6TR") == "STM32F407VET6"
    assert fw_pins.normalize_mcu("STM32F407VET6") == "STM32F407VET6"
    assert fw_pins.normalize_mcu("STM32F407VGT6") != "STM32F407VET6"


def test_extract_c_irq_and_dma_declarations(tmp_path):
    p = tmp_path / "main.c"
    p.write_text(
        '#define TARGET_MCU "STM32F407VGT6"\n'
        "static void f(void) {\n"
        "    NVIC_EnableIRQ(OTG_FS_IRQn);\n"
        "    hdma_usart1_rx.Instance = DMA2_Stream2;\n"
        "    hdma_usart1_rx.Init.Channel = DMA_CHANNEL_4;\n"
        "}\n", encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["irqs"] == ["OTG_FS_IRQn"]
    assert info["dma"] == [{"handle": "hdma_usart1_rx", "request": "USART1_RX",
                            "controller": "DMA2", "stream": 2, "channel": 4}]


def test_extract_c_f1_dma_channel_instance_not_overwritten(tmp_path):
    p = tmp_path / "main.c"
    p.write_text(
        '#define TARGET_MCU "STM32F103C8T6"\n'
        "static void f(void) {\n"
        "    hdma_usart1_rx.Instance = DMA1_Channel5;\n"
        "    hdma_usart1_rx.Init.Channel = DMA_CHANNEL_4;\n"
        "}\n", encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["dma"] == [{"handle": "hdma_usart1_rx", "request": "USART1_RX",
                            "controller": "DMA1", "stream": None, "channel": 5}]


def test_parse_ioc_f4_dma_stream_and_channel(tmp_path):
    p = tmp_path / "1.ioc"
    p.write_text(
        "Mcu.CPN=STM32F407VGT6\n"
        "Dma.Request0=ADC1\n"
        "Dma.ADC1.0.Channel=DMA_CHANNEL_0\n"
        "Dma.ADC1.0.Instance=DMA2_Stream0\n"
        "Dma.USART1_RX.0.Instance=DMA2_Stream2\n"
        "Dma.USART1_RX.0.Channel=DMA_CHANNEL_4\n", encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["dma"] == [
        {"handle": "ioc:ADC1:0", "request": "ADC1", "controller": "DMA2",
         "stream": 0, "channel": 0},
        {"handle": "ioc:USART1_RX:0", "request": "USART1_RX", "controller": "DMA2",
         "stream": 2, "channel": 4},
    ]


def test_parse_ioc_f1_dma_channel_instance(tmp_path):
    p = tmp_path / "1.ioc"
    p.write_text(
        "Mcu.CPN=STM32F103C8T6\n"
        "Dma.Request0=USART1_RX\n"
        "Dma.USART1_RX.0.Instance=DMA1_Channel5\n", encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["dma"] == [{"handle": "ioc:USART1_RX:0", "request": "USART1_RX",
                            "controller": "DMA1", "stream": None, "channel": 5}]

    q = tmp_path / "request-only.ioc"
    q.write_text("Dma.Request0=USART1_RX\nDma.RequestsNb=1\n", encoding="utf-8")
    info_only = fw_pins.extract(q)
    assert info_only["dma"] == []
    assert info_only["dma_unmapped"] == ["USART1_RX"]


def test_parse_ioc_clock_and_can(tmp_path):
    p = tmp_path / "1.ioc"
    p.write_text(
        "Mcu.CPN=STM32F407VET6\n"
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
        "CAN1.Prescaler=\\ 6\n"
        "CAN1.BS1=CAN_BS1_3TQ\n"
        "CAN1.BS2=CAN_BS2_3TQ\n"
        "CAN1.CalculateBaudRate=1000000\n",
        encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["clock"]["pll"] == {"m": 25, "n": 336, "p": 2, "q": 7}
    assert info["clock"]["hse_hz"] == 25000000
    assert info["clock"]["apb1_prescaler"] == 4
    assert info["clock"]["apb2_prescaler"] == 2
    assert info["can"]["CAN1"]["prescaler"] == 6
    assert info["can"]["CAN1"]["bs1_tq"] == 3
    assert info["can"]["CAN1"]["baudrate_bps"] == 1000000


def test_parse_c_clock(tmp_path):
    p = tmp_path / "main.c"
    p.write_text(
        '#define TARGET_MCU "STM32F407VGT6"\n'
        "static const pin_cfg_t t[] = { {\"CAN1_TX\", \"PB9\", 9} };\n"
        "RCC_PLLCFGR = (8UL << 0) | (336UL << 6) | (0UL << 16) | (1UL << 22) | (7UL << 24);\n"
        "cfgr |= (0UL << 4);\n"
        "cfgr |= (5UL << 10);\n"
        "cfgr |= (4UL << 13);\n",
        encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["clock"]["pll"] == {"m": 8, "n": 336, "p": 2, "q": 7}
    assert info["clock"]["ahb_prescaler"] == 1
    assert info["clock"]["apb1_prescaler"] == 4
    assert info["clock"]["apb2_prescaler"] == 2
    assert info["can"] == {}


def test_parse_c_hse_define(tmp_path):
    """真实固件的 HSE 常写在 stm32f4xx_hal_conf.h，不在 .ioc 里。"""
    p = tmp_path / "stm32f4xx_hal_conf.h"
    p.write_text(
        "#define HSE_VALUE ((uint32_t)8000000)\n"
        "RCC_PLLCFGR = (8UL << 0) | (336UL << 6) | (0UL << 16) | (1UL << 22) | (7UL << 24);\n",
        encoding="utf-8")
    info = fw_pins.extract(p)
    assert info["clock"]["hse_hz"] == 8000000
    assert info["clock"]["hse_source"] == "define HSE_VALUE"


def test_parse_c_without_hse_define_leaves_it_none(tmp_path):
    p = tmp_path / "main.c"
    p.write_text(
        "static const pin_cfg_t t[] = { {\"CAN1_TX\", \"PB9\", 9} };\n"
        "RCC_PLLCFGR = (8UL << 0) | (336UL << 6) | (0UL << 16) | (1UL << 22) | (7UL << 24);\n",
        encoding="utf-8")
    assert fw_pins.extract(p)["clock"]["hse_hz"] is None


# ------------------------------------------------------------ 新边界：采样点 / 180MHz / 缺 CAN 配置

def test_ioc_bs1_5_bs2_1_gives_85_71_and_1m():
    """案例 Q/Y 的固件 1.ioc：BS1=5 / BS2=1 → 采样点 85.71%、波特率 1 Mbps。"""
    ioc = REPO / "cases" / "case_q_sample_point_ok" / "fw.ioc"
    info = fw_pins.extract(ioc)
    can1 = info["can"]["CAN1"]
    assert can1 == {"prescaler": 6, "bs1_tq": 5, "bs2_tq": 1,
                    "sjw_tq": None, "baudrate_bps": 1000000}
    total_tq = 1 + can1["bs1_tq"] + can1["bs2_tq"]
    assert total_tq == 7
    sample = (1 + can1["bs1_tq"]) / total_tq * 100.0
    assert round(sample, 2) == 85.71
    pclk1 = info["clock"]["pclk1_hz"]
    assert pclk1 == 42_000_000
    actual_baud = pclk1 / (can1["prescaler"] * total_tq)
    assert actual_baud == 1_000_000.0
    assert actual_baud == can1["baudrate_bps"]
    # 同一个 85.71%：目标 87.5% 差 1.79（Q 在容差内），目标 88.5% 差 2.79（Y 刚出容差）
    assert abs(sample - 87.5) <= 2.5
    assert abs(sample - 88.5) > 2.5


def test_parse_c_clock_168mhz_and_180mhz(tmp_path):
    """C 固件只写 RCC_PLLCFGR 位段：N=336 → 168MHz，N=360 → 180MHz，由 HSE/M/N/P 推导。"""
    base = (REPO / "examples" / "f407_minimal" / "main.c").read_text(encoding="utf-8")
    assert "(336UL << 6)" in base
    text_168 = "#define HSE_VALUE ((uint32_t)8000000)\n" + base
    p168 = tmp_path / "main_168.c"
    p168.write_text(text_168, encoding="utf-8")
    p180 = tmp_path / "main_180.c"
    p180.write_text(text_168.replace("(336UL << 6)", "(360UL << 6)"), encoding="utf-8")

    def derived_sysclk(info):
        ck, pll = info["clock"], info["clock"]["pll"]
        return ck["hse_hz"] // pll["m"] * pll["n"] // pll["p"]

    i168, i180 = fw_pins.extract(p168), fw_pins.extract(p180)
    assert i168["clock"]["hse_hz"] == 8_000_000
    assert i168["clock"]["pll"] == {"m": 8, "n": 336, "p": 2, "q": 7}
    assert derived_sysclk(i168) == 168_000_000
    assert i180["clock"]["hse_hz"] == 8_000_000
    assert i180["clock"]["pll"] == {"m": 8, "n": 360, "p": 2, "q": 7}
    assert derived_sysclk(i180) == 180_000_000
    # 180MHz 只改 PLLN：分频系数不变；C 源不声明 SYSCLK，频率必须从位段推导
    for info in (i168, i180):
        assert info["clock"]["sysclk_hz"] is None
        assert (info["clock"]["ahb_prescaler"], info["clock"]["apb1_prescaler"],
                info["clock"]["apb2_prescaler"]) == (1, 4, 2)


def test_missing_can_config_is_hint_not_failure(tmp_path):
    """固件没有 CAN 配置时，约束里的 CAN 波特率只作提示、不误判 FAIL，提取返回空 can。"""
    fw = tmp_path / "main.c"
    fw.write_text(
        '#define TARGET_MCU "STM32F407VGT6"\n'
        'static const pin_cfg_t t[] = { {"CAN1_TX", "PB9", 9} };\n'
        "RCC_PLLCFGR = (8UL << 0) | (336UL << 6) | (0UL << 16) | (1UL << 22) | (7UL << 24);\n"
        "cfgr |= (0UL << 4);\n"
        "cfgr |= (5UL << 10);\n"
        "cfgr |= (4UL << 13);\n",
        encoding="utf-8")
    info = fw_pins.extract(fw)
    assert info["can"] == {}

    constraints = {
        "target_mcu_model": {"part_number": "STM32F407VGT6", "verified": True},
        "pins_mapping": [{"signal": "CAN1_TX", "target_pin": "PB9", "board_net": "PB9"}],
        "board_pins": [{"name": "PB9", "net": "PB9"}],
        "clock_requirements": {
            "sysclk_hz": 168000000, "hse_hz": 8000000,
            "pll": {"source": "HSE", "m": 8, "n": 336, "p": 2, "q": 7},
            "ahb_prescaler": 1, "apb1_prescaler": 4, "apb2_prescaler": 2,
            "can_bit_timing": {"baudrate_bps": 500000},
        },
        "firmware": {"pins": "main.c"},
    }
    cpath = tmp_path / "constraints.json"
    cpath.write_text(json.dumps(constraints, ensure_ascii=False), encoding="utf-8")
    device = json.loads((REPO / "devices" / "stm32f407vgt6.json").read_text(encoding="utf-8"))
    stage = gate.check_firmware(constraints, cpath, device)
    assert stage["verdict"] == gate.PASS, stage
    assert any("固件未声明 CAN 配置" in d and "未比对" in d for d in stage["detail"]), stage
    assert stage["reasons"] == []
