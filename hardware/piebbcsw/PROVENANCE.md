# 第二块真实立创工程：STM32F103C8T6 最小系统板和扩展板

来源：[team_piebbcsw/new-project_2025-07-05_16-32-13](https://oshwhub.com/team_piebbcsw/new-project_2025-07-05_16-32-13)
（立创开源广场，作者 `yuyulei` / 电子实验室-001；**GPL 3.0**；公开、
`allow_reprint=true`，下载核对日期 2026-12-19）。

这是仓库第二块**真实立创 EDA 专业版工程**，不是从其它 EDA 导入的板子，也不是由
EPOCH-20 改出来的合成件。第一块真实工程是 [EPOCH-20](../epoch20/PROVENANCE.md)。

## 1. 从公开工程到本地门禁输入

| 步骤 | 结果 |
| --- | --- |
| OSHWHub 详情 | 项目 UUID `590c2659bfad49318b93d164f7b2a33e`，名称与许可见上；`oshwhub.com/api/project/<uuid>` |
| 客户端公开文件 API | `eda.sys_FileManager.getProjectFileByProjectUuid(...)` 取回 `.epro2`（1,479,923 B） |
| `.epro2` SHA-256 | `3974ff2ec538216d3ee5bec0b4c15a2ffa671542131d6a99a526c9a63e132b86` |
| 包内 `.epru` | 4,662,111 B，SHA-256 `d2a4b4603e93c91a2b4bb4b442819d85017903f69c8d4e2333ea9863948be6bd` |
| `.epru → .eprj3` | `python tools/epru2eprj3.py --epru <…>.epru --out <dir> --name c8t6-extension --selftest --validate`；自检 PASS；147 文档 / 13,647 记录；`PCB3.epcb2` 的外部校验仍报 1 个 `SCHEMA_REQUIRED`（`preferenceConfig`，和 EPOCH-20 同类的源数据缺口，未编造） |
| 客户端打开与导出 | `lceda-pro open --path <...>/c8t6-extension.eprj3 --headless` 后等加载，`python tools/netlist_check.py export --session <sid> --out .../netlist.enet`；导出 146,385 B（48 个元件 / 213 个引脚 / 51 个网络） |
| 网表内容 | `tools/enet_facts.py --provenance project`：主控 U1 = **STM32F103C8T6**（48 脚，LCSC C8734）；实导网表内容 SHA-256 `84dff7b14f7f4929c262350def59a247ddc157946f6a4a1c6a84adf9d4625720` |
| 板载晶振 | 网表真实元件 X1 = `YSX321SL 8MHZ 4P 3225 20PF ±10PPM -40~85℃ (±20PPM)`（8 MHz HSE）；X2 = `32.768KHz`（LSE，不参与 HSE 判定） |

导出时工作目录曾由 ONLINE 切到 HALF_OFFLINE（本地 `.eprj3` 的实测模式）；不需要退出登录。
本机证据在 `D:\EDA\research\candidates\piebbcsw\`（research 不入库）；仓库保留原样网表一份在
[`netlist.enet`](netlist.enet) 供核对，`cases/case_af_real_second_board/old_device.json`
是 `enet_facts.py` 的逐字段输出（`_provenance.kind = project`）。

> 工程是多板工程（三个 Board、三个原理图页）。本次导出的是默认打开的第一个原理图页 `P1`
> （48 个元件，含 U1 / OLED1 / USB3 / DHT11U1 / LED2–4 / H5–H6；另两页分别 41 / 31 个元件），未改任何设计内容。
> `projectId` 与原始字节摘要会随打开路径变化，因此门禁使用 `enet_facts.content_sha256`
> （剔除 `projectId`）。复导时以该内容哈希为准。

## 2. 固件原件、SPL 源集与构建绑定

上游附件 `板子测试工程.zip`（MD5 `135c67b60c40de554434c809077837b3`）内含两个 Keil
工程示例。本目录只取 `3-1 LED闪烁` 的原件，未改动：

| 文件 | 来源 | 字节数 | SHA-256 |
| --- | --- | ---: | --- |
| [`firmware/main.c`](firmware/main.c) | `3-1 LED闪烁/User/main.c` | 2,069 | `41f79e667d8e1caf1bd94a7623f2fb09cff197027239424873b145fec2824f0d` |
| [`firmware/system_stm32f10x.c`](firmware/system_stm32f10x.c) | `3-1 LED闪烁/Start/system_stm32f10x.c` | 36,557 | `45f52950f5fc6509920fb26d1362e8457907c2d62fa455cbe3c6ce6daa974a76` |
| [`firmware/fw.axf`](firmware/fw.axf) | `3-1 LED闪烁/Objects/Project.axf`（上游 Keil 编译产物） | 264,856 | `d4e3038d7f70532f3816c4f0c4275db93576acd372b96aa48a7055202320aa9c` |
| [`firmware/build.json`](firmware/build.json) | 从上游 `Project.uvprojx` 的 FilePath 列表与源文件哈希生成；未在本机重编 | 11,237 | `1c6bb1fe752d57b062030d721fbc1bc2d292298a8665049fa036e2b748b245ec` |
| [`firmware/led-project/Project.uvprojx`](firmware/led-project/Project.uvprojx) | `3-1 LED闪烁/Project.uvprojx` 原样 | 25,070 | `f78ae11f146f3c3f837eb169d103d6eae846aed1a0ba523a5d1e8f3c26f0ef2c` |

`firmware/led-project/` 是 `Project.uvprojx` 列出的 **58 个文件**原样镜像（`Start/`、`Library/`、
`System/`、`User/`；未改内容），另有 `Project.uvprojx` 一份作为文件集来源证据。
[`firmware/build.json`](firmware/build.json) 的 `sources` 逐一绑定这 58 个文件加 `Project.uvprojx`
（共 59 条，1,840,619 B）的 SHA-256，并绑定 `fw.axf` 与 `main.c`；`gate.check_build_binding` 逐条复核通过。
这个清单只证明 **原件未改、ELF 与 Keil 源集是同一批上游产物**；本机没有重跑 Keil，也没有上板。

**门禁现在能读到什么**：`fw_pins` 从 `main.c` 的 SPL `GPIO_InitStructure.GPIO_Pin=GPIO_Pin_13;
GPIO_Init(GPIOC, &GPIO_InitStructure)` 抽出唯一引脚 `GPIOC13 → GPIO_PC13`。`constraints.firmware.clock_source`
显式指向 `system_stm32f10x.c`，`fw_pins._clock_from_spl_system` 从 `SetSysClockTo72` 与
`#define SYSCLK_FREQ_72MHz` 读出 HSE PLL：M=1、N=9、P=1，SYSCLK/HCLK 72 MHz、PCLK1 36 MHz、PCLK2 72 MHz；
`HSE_VALUE` 在另一头文件所以 `hse_hz` 留空不猜（约束的 HSE 8 MHz 仍由真实晶振核对）。

**判决**：`pins_mapping` 的六个迁移目标（USB_DM/DP、I2C1_SCL/SDA、TIM2_CH2、ADC1_IN0）没有出现在
这份 LED 示例固件里（它只配置 GPIOC13），因此**固件适配性 FAIL、总判决 FAIL**；型号/旧板来源/板载晶振/
引脚能力/约束侧时钟/体积仍 PASS。这里是把真实工程的**板级事实**和**真实但有范围的示例固件**如实对上，
没有把「抽不到」当 PENDING，也没有伪称第二块工程完整 PASS。`pins_mapping` 是真实网表连接选出的
迁移目标，不代表上游 LED 示例配置了这些功能。`repair.py` 将 AF 归为 `human_eco`：要 PASS 必须补固件
外设初始化并重编，或由设计决定换目标，不是改声明能修的。

## 3. 许可

上游项目为 **GPL 3.0**；本目录的 `COPYING-GPL-3.0.txt` 是许可证全文。`netlist.enet`、
`firmware/main.c`、`firmware/system_stm32f10x.c`、`firmware/led-project/` 与 `firmware/fw.axf` 是该公开工程的派生/原件，仅作为门禁真实案例随仓库
分发；仓库其余代码为 MIT。作者、链接、未改动说明与摘要见上表。

## 4. 复现（在已有公开工程缓存时）

```powershell
# .epro2 解包后有 .epru 与 project2.json；工程本体不进 git
python tools/epru2eprj3.py --epru <...>.epru --out D:\EDA\research\candidates\piebbcsw\eprj3 `
  --name c8t6-extension --selftest --validate
$o = & 'D:\lceda-pro\lceda-pro.exe' open --path D:\EDA\research\candidates\piebbcsw\eprj3\c8t6-extension.eprj3 --headless | Out-String
$sid = ($o | ConvertFrom-Json).value.sessionId
python tools/netlist_check.py export --session $sid --out D:\EDA\research\candidates\piebbcsw\netlist.enet
python tools/enet_facts.py D:\EDA\research\candidates\piebbcsw\netlist.enet --provenance project --out cases\case_af_real_second_board\old_device.json
python tools/gate.py --constraints cases\case_af_real_second_board\constraints.json `
  --old cases\case_af_real_second_board\old_device.json `
  --elf hardware\piebbcsw\firmware\fw.axf --device devices\stm32f103c8t6.json
```
