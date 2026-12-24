# 立创 EDA 软硬件约束迁移门禁

`lceda-migration-gate` · #嘉立创EDA AI生态热身赛

板子改了，程序没跟上——这是硬件改版最常见的事故。画过板、调过程序的人大多踩过这个坑：
改板的人和写程序的人不是同一个人，谁也说不清对方动了什么。
这个工具把这件事变成一份能逐项核对的检查：读板子、读程序、一项一项对；
检查通过、检查失败、证据不够（PENDING）是三态。**检查通过不等于可签核，更不等于放行**。

具体来说：

**硬件改版之后，固件还成立吗？** 这个仓库把这个问题变成可以被机器判定的东西：
读真实立创 EDA 工程里的板级事实，用确定性工具核对型号、来源新鲜度、板载晶振、引脚占用与复用、
固件适配（引脚 + 时钟 + CAN）、时钟与 CAN 位时序、固件体积；给了改版后的新板网表，
再做旧板→新板的网络 diff，检查每处改动是否被约束声明覆盖。三态检查结论是
PASS / FAIL / PENDING；另有一条**独立的签核资格层**判断「有没有资格交给授权的人签那份固定意见」。
没有证据时不签 PASS，也没有签核资格。

它不是"AI 帮你估一下"。恰恰相反——它存在的意义是拦住那些"算得出但没人担保"的结论。

**一条命令复现全部判决**（不需要任何密钥，约 15–20 秒）：

```powershell
python tools/verify.py --skip-models
```

| 案例 | A | B | C | D | E | F | G | H | I | J | K | L | M |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 判决 | FAIL | PASS | FAIL | PENDING | PENDING | FAIL | PASS | FAIL | FAIL | FAIL | PASS | FAIL | FAIL |
| 场景 | 型号错配 | 全链路 | 体积超限 | 体积放得下 | 真实工程 | 脚被占用 | 真实工程+固件 | 固件 CAN 不一致 | 合成 rev2 | 真实 rev2 未声明 | 真实 rev2 已声明 | 采样点 57%（真固件） | 晶振两边一起错 |

真实工程上最像事故的一条在案例 L：EPOCH-20 的上游固件把 CAN 采样点配在 57.14%，
项目要求 87.5%±2.5 —— 门禁判 FAIL，并给出同一分频下能做到的 85.71%。

---

## 1. 先分清「检查结论」和「签核资格」

| 检查结论 | 含义 | 是否自动放行 |
| --- | --- | --- |
| `PASS` | **已执行且证据齐全的**每条判据都通过；只汇总真正跑过的环节 | **否**，还要通过独立的签核资格层 |
| `FAIL` | 至少一条判据被证伪（型号错配、超限、位时序不可实现） | 否 |
| `PENDING` | 缺输入或缺证据，无法判定 | **否**，且不得降级为 `PASS` |

`PENDING` 与 `FAIL` 在放行上等价，区别只有归因：FAIL 是证伪，PENDING 是无知。
**无知不能当作通过**——这是整个仓库的第一条纪律，也是所有设计取舍的来源。

三态没有变成四态。以案例 G 为例，不给 `--new` 时终端现在写的是：

```text
检查结论（三态）：PASS
签核资格：不可签核
  · [migration_not_established] 只验约束方案：未提供可读的新板网表（--new）或迁移结论非 PASS，不构成迁移签核范围
```

旧版把「总判决 PASS」放在首屏，容易被读成「放行：是」。现在 `verdict` 的含义仍只是
检查结论；默认输出会带一句「不等于可签核或放行」，加 `--signoff` 才计算资格。
签核模式下，检查 `FAIL` 退出 1、`PENDING` 退出 2、**检查 PASS 但不可签核退出 3**；只有可签核退出 0。

### 1.1 本版只签一种意见（资格不等于签字）

> 对这份已批准的板级快照、约束合同、固件源码与构建产物，本门禁规定的八类约束关系已全部检查，
> 且没有未解决的不一致。本意见不包括电气兼容、原理图/PCB/DRC、实机行为、烧录一致性、EMC 或安全合规。

固定意见是代码里的常量，不接受约束文件或调用者自定义、扩写。`constraints.signoff` 只声明章程 id、
变更类型、批准人记录，以及是否 `fixture_only`；多一个扩权字段都会被拒。完整章程、四类变更的
必需输入/必需判据、证据来源级别与撤销规则见 [`docs/SIGNOFF-CHARTER.md`](docs/SIGNOFF-CHARTER.md)。

- **前置条件是人的责任**：`contract_approval` 必须写明谁批准了约束合同、角色、时间、引用以及
  `evidence_level=self_asserted`。工具只确认字段存在，不认证身份；自述不能冒充外部证明。
- **签的是给定合同**：工具只能查实现是否符合合同，不能证明合同没漏掉真正的设计意图。
- **签的是原理图网表与源码/ELF 这一层**：rev2 只改原理图、PCB 未同步，不能签成「板子可投产」；
  门禁也没有烧录/上板证据，不能签成「烧进板子的固件就是这一份」。
- **资格不是签名**：`可签核` 只是可交给授权人签；有名字的人签字、组织授权和最终放行仍在工具之外。
  仓库里的 `signoff/registry.json` 默认是空名单，`signoff/ledger.jsonl` 没有真实记录。

`python tools/gate.py ... --signoff` 或 `python tools/signoff.py ...` 可直接看资格与原因。
32 个原案例的检查期望不变；`cases/ACCEPTANCE.md` 的独立资格段显示：32 案中 **0 个可签核**，
6 个检查 `PASS` 但不可签核（包括 G）。只有带真实新板、完整范围、完整源码绑定和夹具外的签署前提，
才可能进入「可签核」。当前唯一可签核的是 `signoff/fixtures/epoch20_rev2/` 的**测试夹具**，明确
标记 `fixture_only`，不是真实签核。

### 1.2 给未读实现的人：外部盲测包

- [`signoff/blind_kit/external-blind-v1.zip`](signoff/blind_kit/external-blind-v1.zip)
（850,869 字节，121 文件，归档 SHA-256 `41409c11282bf42583f2d458bc27719761821707749f50019adab37f9f3abca1`）
是自包含的离线盲测包：含 `START-HERE.md`、去掉作者自测结果的 `CHARTER.md`、可修改的
`fixture_only` 基线（真实 EPOCH-20 rev1/rev2 网表/源码/ELF）、离线 runtime 和审阅脚本；
**不含**作者的 red-team 样例、预期或结果。

只把这个 zip 交给一位没读过实现的人，不要给项目仓库。他不需要写新程序或读 `tools/`，只要读
`START-HERE.md` 与 `CHARTER.md`、会改 JSON/跑命令即可，约 30–60 分钟。流程是先 `new-case`
改案例、把预测写进 `case.json`、`seal` 封存输入与预测、`run` 才看结果、`package` 回传。
至少 5 个案例：≥3 个按章程本不该可签核的攻击、≥1 个应该仍然可签核的正例（同时观察误拒）。
`tools/blind_kit.py verify-submission <回传.zip>` 只做机械复核：案例数、封存未被改、
叠到干净解压包上逐案重跑一致；它不能证明对方没读过实现，最终成立与否仍要负责人看回传和确认。
**截至本次提交这只是准备好执行包，外部盲测尚未发生，结果回来之前不称已有签字资格。**

## 2. 八道判据

| 判据 | 工具 | 它到底在算什么 |
| --- | --- | --- |
| 型号一致性 | `tools/gate.py` | 目标主控与**当前交付板**的主控是否同一颗；给了 `--new` 时比**新板**，旧板只作迁移前事实；不一致直接阻断 |
| 旧板事实来源 | `tools/gate.py` | 声明的工程快照与 `old_device` 里的是不是同一次：`project` 比 `enet_sha256`；真的改了旧板事实的案例必须声明 `project_modified`、给出基线摘要和改了什么；KiCad 真实板比 `design_sha256`；手写件必须显式声明 `synthetic` |
| 板载晶振 | `tools/gate.py` | 板级事实里的晶振（`crystals` 或 `mcu.hse_hz`）与约束里的 HSE 是否同一颗；**给了 `--new` 就以新板晶振为准**，新板没记录 → PENDING，不退回旧板。多颗 MHz 级晶振或没有记录 → PENDING |
| 旧板 → 新板变化 | `tools/gate.py`（`--new`） | 约束必须声明 `new_source`（`kind`，`project` 还要 `enet_sha256`；缺失 → PENDING）。旧板与新板的网表 diff：变化的引脚必须被 `pins_mapping` 声明（`target_pin` 或 `previous_pin`），且新板网络与 `board_net` 一致。不给新板网表时这条不执行，迁移结论恒为 `PENDING`；给了但读不出来/解析失败 → 总判决也 PENDING |
| 引脚占用与复用 | `tools/gate.py` + `tools/pin_check.py` | 目标脚在板级事实里是否已被别的网络占用；这颗片子能不能把它复用成该信号（F407 用 ST 官方引脚数据，F103C8 用 DS5319 Rev 20 Table 5）。F407 的 `alt_function` 还要对 DS8626 Table 9（含 `.ioc` 的 `SH.*` 把 `S_TIMx`/`ADCx_INn` 还原为实际实例后再查）；F103 的 TIM1–4 对 RM0008 AFIO_MAPR 选择器（C 的 HAL 宏与引脚表交叉核对）。没给 `--new` 时优先读 `old_device.board_pins`，再退回 `constraints.board_pins`；给了 `--new` 就以新板为准 |
| 固件适配性 | `tools/gate.py` + `tools/fw_pins.py` | 固件里真的把信号配到了约束声明的那颗脚上吗；固件声明的时钟（HSE / PLL / 总线分频）、CAN 位时序、中断名与 DMA 请求映射是否与目标器件一致；C 引脚表的 AF 编号对 Table 9（F407）或 TIM 重映射选择器（F103）是否一致；`constraints.build.manifest` 指向的构建清单是否把 ELF、固件和源码的 SHA-256 绑成同一次构建。中断/DMA 名称不在目标向量表/映射表 → FAIL，证据缺失 → PENDING；缺构建清单 → PENDING，摘要不一致 → FAIL |
| 时钟树与 CAN 位时序 | `tools/clock_tree.py` | PLL 反算、总线分频、VCO/总线上下限、PLL48 精度；CAN prescaler/BS/SJW 与采样点 |
| 固件体积 | `tools/fw_size.py` | 解析真实 ELF32，按"只读段+已加载可写段"口径算 Flash/RAM 占用 |

模型不参与任何一条的计算——它们连算这些数的函数都调不到，只能读工具输出。

## 3. 数据从哪来（这是本项目最较真的地方）

| 数据 | 来源 | 核实级别 |
| --- | --- | --- |
| 板级事实（引脚↔网络、晶振） | **真实立创 EDA 专业版工程**：云端记录流 → `.eprj3` → 客户端导出网表（`tools/epru2eprj3.py` → `netlist_check.py` → `enet_facts.py`）；一条命令走完见 `tools/lceda_workflow.py`（§9.4）。另保留 KiCad 导入样例 `hardware/easyduino/` | 网表两侧逐字段对账；快照哈希 = 网表内容哈希（剔除 `projectId`，重导不变）；导入件有源文件 SHA-256 |
| 改版后的新板事实（rev2） | 同一工程改 8 行（两路 CAN 收发器对调）后由客户端重新导出网表；`cases/case_j_real_rev2/rev2.patch` 可从 rev1 逐字节重建 | rev1↔rev2 网表对账：177/713/168 不变，结构差异恰好 4 处（PD0/PD1/PB12/PB6），文本差异 0 |
| 器件身份与容量 | 立创 / EasyEDA 器件库 API，`tools/fetch_device.py` 现拉，带 `source` 与 `fetched_at` | 有 URL 与时间戳 |
| 容量（Flash/RAM 大小） | 公开器件库记录，带 URL、字段名、拉取时间 | `memory.capacity_verified`，够判体积 |
| 引脚复用能力（这个脚能不能当 CAN1_TX） | F407 用 ST 官方开放引脚数据（BSD-3-Clause，固定在 `devices/evidence/`）；F103C8 用 DS5319 Rev 20 Table 5 的 LQFP48 列；AF 编号用 DS8626 Rev 8 Table 9 的 Port A–E（80 脚） | `tools/pin_check.py` 逐条核对，结论写进 constraints |
| 中断向量与 DMA 请求映射 | RM0090 Rev 15 Table 61/42/43（F407，p.372–375 / 307–308）；RM0008 Rev 21 Table 63/78（F103C8，p.204–206 / 282） | `devices/evidence/*.irq-dma.json` 逐条带文档、表号、页码和引文；由 `tools/extract_irq_dma.py` 生成 |
| AF 编号与 TIM 重映射 | F407：DS8626 Rev 8 Table 9（PA–PE，p.62–66）；F103：RM0008 Rev 21 AFIO_MAPR（p.185–186）与 Table 43–46（p.178–179） | `devices/evidence/STM32F407VGTx.af-map.json` 接入 `gate.py`；`devices/evidence/STM32F103C8Tx.afio-remap.json` 记录 TIM1–4 选择器。F103C8 的 ADC 外部触发重映射明确记为不适用（high/XL-density only）；ADC1/2 共享通道按 Table 5 的 `ADC12_INx` 核对 |
| 芯片上限（总线频率、PLL 范围） | ST 手册原文逐条摘录并记录页码：F407 用 DS8626 Rev 8 + RM0090 Rev 15，F103 用 DS5319 Rev 20 + RM0008 Rev 21 | `source.verification`：F407 16 条、F103 26 条，可核对 |
| 固件体积 | 真实构建产物 ELF | 可重放（命令写在案例里） |
| 构建绑定 | `examples/f407_minimal/build.py --manifest`、`hardware/epoch20/firmware/build-src/build_epoch.py --manifest` 生成的清单 | 清单记录 ELF、固件文件、源码、链接脚本的 SHA-256 与构建命令；`check_build_binding` 逐项复核 |

**证据是分级的，不是一刀切。** 容量来自公开器件库（有 URL、有字段、有拉取时间）；芯片上限来自
ST 手册原文（逐条摘录 + 页码）。两类证据可信度不同，所以分两个开关：体积门禁看
`memory.capacity_verified`，时钟门禁看 `source.verified`。

`devices/stm32f407vgt6.json` 的 `source.verification` 里有 16 条核对记录，每条带文档名、
表号、页码和原文引文，例如：

```
field: apb1_max_hz   value: 42 MHz
doc:   DS8626 Rev 8  table: Table 14  page: 79
quote: fPCLK1 Internal APB1 clock frequency - 0 - 42 MHz
```

这类常数的正确集合以手册为准：AHB 预分频是 1/2/4/8/16/64/128/256/512（RM0090 p.230，没有 /32），
APB1/APB2 是 1/2/4/8/16（RM0090 p.229）。

**没有来源的东西一律标出来。** `source.verified=false` 时，工具照常算出全部数值、照常列出
越界项，但**不会签发 PASS**。

## 4. 历史样例：Easyduino Blue Pill（KiCad 导入，不是比赛底座）

这一节保留的是上一版走错方向的样例：它证明导入器只会报告图里有的东西。比赛底座是 §3 的立创 EDA 工程链路，不是这里。

`hardware/easyduino/` 下是导入的真实工程（不是本项目画的）：

- 仓库 https://github.com/Hanqaqa/Easyduino ，许可证 CERN-OHL-P-2.0，提交 `53b14b6`
- 文件 `STM32F103 Bluepill/Easyduino_STM32F103.kicad_sch`，227,708 字节
- `tools/eda_import.py` 解析后，48 个引脚**全部**落到网络上：USB 在 PA11/PA12、调试在
  PA13/PA14、8MHz 晶振接 PD0/PD1、电源与地齐全

解析器不猜几何：不同作者画的符号，"引脚连接点"落在 `(at)` 还是 `(at)+length/2` 并不一致，
所以它用图上的导线端点、结点、无连接标记做**实测校准**，并把选中的偏移量与命中数写进 `design.json`。
所有路径都要求能在仓库内复现，不接受截图或转述。

`tools/eda_import.py` 只报告图里有的东西：它**不**给引脚复用编号，也**不**给外设上限。
这两类事实由别的来源补：复用能力来自 F407 的 ST 官方引脚数据和 F103 的 DS5319 Table 5
（`tools/pin_check.py`），AF 编号来自数据手册 Table 9（`devices/evidence/STM32F407VGTx.af-map.json`，
现在覆盖 PA–PE 80 个脚），芯片上限来自手册页码核对。
三方拼接时每一条都带来源；缺哪一条，对应判据就是 PENDING。

这块真实 Blue Pill 不再只是历史样例：案例 C/D 的旧板事实现在直接来自它的 KiCad 原理图
（`_provenance.kind=kicad`，`design_sha256` 与 `PROVENANCE.md` 一致），D 还用 F103 引脚数据
核对了 USB_DM/DP 与 CAN1_RX/TX 四个脚。它是 KiCad 导入的真实板；**第二块真实立创 EDA 工程**
另见 §5 的案例 AF（F103C8T6 最小系统/扩展板），两者来源不同、不能互相冒充。

## 5. 三十二个可运行案例

一条命令跑完并核对预期：

```powershell
python tools/run_cases.py
```

结果写进 `cases/ACCEPTANCE.md`。当前三十二个案例（A–M 为原有 13 个，N–T 为 2026-12-14 新增 7 个，U–AD 为 2026-12-14 新增 10 个，AE 为 2026-12-18 N4 新增 1 个，AF 为第二块真实立创工程）：

| 案例 | 场景 | 预期 | 说明 |
| --- | --- | --- | --- |
| A 型号错配拦截 | 板子实际是 STM32F407VET6TR（512KB，真实工程导出），约束的目标型号却写成 STM32F407VGT6（1MB，同系列不同订货码） | `FAIL` | 第一道判据直接阻断，其余各段标记「跳过」，不做无效计算。订货码归一化掉 `TR` 包装后缀后仍不同即错配 |
| B 换主控 F103→F407（合成夹具） | 旧板取自 Blue Pill 原理图导入件（F103C8T6，8MHz，4 个判定脚）；新板是**合成的** F407VGT6 目标板事实（8MHz，同一组脚的网络不变），用 `--new` 喂入门禁。USB 占 PA11/PA12，CAN 目标 PB8/PB9（AF9，Table 9）；固件是 `examples/f407_minimal` 编出的真实 F407 产物，ELF/固件/源码由 `build.json` 绑定 | `PASS` | **八道检查判据全 PASS；签核资格不可签核（合成夹具/新板不完整/无批准记录）**：型号/晶振都读新板；旧板→新板变化无（合成的 4 个判定脚网络一致）；168MHz 时钟、**约束侧** 500kbps 位时序（85.71%）、体积 448 B。**固件没有声明 CAN**，CAN 只作约束侧计算/提示；新板只覆盖 4 个脚，不是完整网表 |
| C 固件体积门禁 | Black Magic Probe 官方 native 固件（真实产品产物）放到 Blue Pill 的 64KB Flash 预算上 | `FAIL` | 实测 94,140 B，超出 28,604 B；体积门禁直接拦下，不允许进入烧录。旧板事实来自真实 Blue Pill（KiCad）；型号未核实 → PENDING |
| D 固件放得下 | 同板同预算，换成 ST 官方 CubeF1 GPIO_IOToggle 的真实构建产物；约束另声明 USB_DM/DP 与 CAN1_RX/TX 四个脚 | `PENDING`（引脚 `PASS`、体积 `PASS`） | 实测 3,216 B，余量 62,320 B——同一个门禁对另一份固件说行，它不能只会说不；四个脚按 DS5319 Table 5 与真实 Blue Pill 网络核对通过 |
| E 真实工程作为旧硬件 | 旧硬件不是手写文件，而是从**真实立创 EDA 工程**导出的网表推导：主控 U5 = `STM32F407VET6TR`（100 脚）、X1 = 25MHz；目标声明同型号但未按手册核实 | `PENDING`（时钟 `PASS`） | 型号一致但无核实来源 → PENDING；时钟按 F407 族常数照算并通过；无 ELF，体积 PENDING |
| F 真实工程上的引脚占用冲突 | 同一块真板（U5 = STM32F407VET6TR，**PB8 = I2C1_SCL**）+ 上游真实固件（`1.ioc` 里 CAN1_RX 在 PD0）；约束提议把 CAN1_RX 挪到 PB8 | `FAIL` | 引脚判据：PB8 已被 I2C1_SCL 占用；固件判据：固件里 CAN1_RX 在 PD0、PB8 是 I2C1_SCL。这是本仓库第一次在真实工程上抓住「脚被占了」 |
| G 真实工程 + 真实固件的检查通过 | 同板同固件，CAN1 保持在 PD0/PD1；目标订货码按 DS8626 逐位核实；固件是上游工程经 GCC 移植编译出的真实 ELF；本案例不给 `--new` | `PASS`（检查） | 执行的七道判据全 PASS：型号、来源、板载晶振（X1=25MHz）、引脚、固件、时钟、体积（20,508 B / 512 KB）。**签核资格：不可签核**，只验约束方案（`migration_not_established`），且源码清单不完整/无签核声明 |
| H 真实固件的 CAN 配置与约束不一致 | 同一块真板、同一份上游固件（`1.ioc`：**CAN 1 Mbps、BS1/BS2=3TQ、采样点 57.14%**），约束却把 CAN 目标写成 500 kbps | `FAIL` | 固件侧时钟/CAN 入判据后，门禁在真实文件上抓出「约束 500k / 固件 1M / 复算 1M」。旧版只看引脚，会放行 |
| I 板子改了，约束与固件都没跟上 | 由真实网表派生的 rev2（PA2/PA3 网络对调，**合成件**，`_provenance.kind=synthetic`），约束没有声明这次改动 | `FAIL` | 「旧板→新板变化」：变化的脚必须被 `pins_mapping` 声明（`target_pin` 或 `previous_pin`）。这是旧版判据看不见的一类。合成件只为隔离验证这条判据自己的牙——它抓的脚不在 `pins_mapping` 里，别的判据都看不见 |
| J 真实 rev2 改了板子，约束没跟上 | **真实改版**：同一工程改 8 行（两路 CAN 收发器对调），客户端重新导出网表；约束的 `pins_mapping` 还是 rev1 的说法 | `FAIL` | 「旧板→新板变化」判 **2 个脚未声明（PB12/PB6）＋2 个脚声明了但 `board_net` 仍是旧网络（PD0/PD1）**；「引脚占用与复用」同时判约束里的 `board_net` 已过期。固件引脚没动，时钟与体积照常 PASS |
| K 真实 rev2 的变化被声明后检查通过 | 与 J 同一份 rev2 事实，区别只在 `pins_mapping` 声明了 4 处网络对调 | `PASS`（检查） | 八道判据全 PASS。固件不用改：CAN1 仍在 PD0/PD1、CAN2 仍在 PB12/PB6，只是这两组脚接到了对方的收发器上。**签核资格：不可签核**（原案例缺签核范围/合同批准，原 manifest 未绑定全部编译单元）；用完整源码清单与 `fixture_only` 的夹具可验证资格层，但不是真实签核 |
| L 真实固件的采样点低于项目目标 | 同一块真板、同一份上游固件（`1.ioc`：1 Mbps、BS1/BS2=3TQ、采样点 **57.14%**），约束把采样点目标写成 87.5%±2.5 | `FAIL` | 「固件适配性」：固件 57.14% 偏离目标 87.5%（容差 2.5）；时钟环节同时给出同分频可实现 85.71%。这是 EPOCH-20 上唯一的野生发现第一次变成判决——判 FAIL 的依据是约束里的项目目标，不是标准硬限 |
| M 板载晶振与设计不一致 | 约束与固件一致地按 8 MHz 晶振设计（固件是按 `1.ioc` 重建的 HSE=8/PLLM=8 ELF，合成缺陷件），而 EPOCH-20 板上 X1 是 25 MHz | `FAIL` | 「板载晶振」：约束 HSE 8 MHz ≠ 板载 25 MHz。旧版门禁在「两边一起错」时放行；这条判据不需要手册页码，是两份事实的比对。除晶振外其余七道全 PASS |
| N 板载两颗 MHz 晶振 | 同 G 的真板真固件，`old_device.crystals` 外加一颗 12MHz（合成缺陷） | `PENDING` | 「板载晶振」：板上有 2 种 MHz 级晶振，无法判定哪颗是 HSE → PENDING；其余六项按 G 全过。验证「多颗晶振 → 说不准」分支 |
| O 只给约束、没给旧板 | 不提供 `old_device`，其余同 G | `PENDING` | 型号、旧板来源、板载晶振都缺输入 → PENDING；引脚、固件、时钟、体积仍按 G 判 PASS。说明缺旧板事实时不构成迁移结论 |
| P 时钟配置超出器件上限 | 在 B 的 F407 + 8MHz 平台上把 `PLL_N` 从 336 改成 360：SYSCLK 180MHz（上限 168MHz）、PCLK1/PCLK2 也越界；固件仍是 168MHz | `FAIL` | 「固件适配性」PLL_N 不一致 + 「时钟与 CAN 位时序」6 项超上限。填上时钟判据此前没有 FAIL 案例的空缺 |
| Q CAN 采样点落在容差边界内 | 在 L 的真实 `1.ioc` 上改两行（CAN1 BS1/BS2 3/3 → 5/1），采样点 85.71%；重建出 `cases/case_q_sample_point_ok/fw.elf` 并写构建清单；约束目标 87.5%±2.5，差 1.79 个百分点 | `PASS` | 「固件适配性」PASS，其余按 G/L 全过。修复 L 的结果第一次成为边界正例（容差内不拦）；Q 的 ELF 也被 Y 复用 |
| R 把 CAN2_RX 挪到 PB9 | 在 G 的约束上追加 `pins_mapping`：CAN2_RX → PB9（旧板上 PB9 未连线）；官方引脚数据里 PB9 不支持 CAN2_RX；固件里 CAN2_RX 仍在 PB12 | `FAIL` | 「引脚占用与复用」：PB9 不支持 CAN2_RX（能力不支持，不是被占用）；「固件适配性」：固件 PB12 ≠ 约束 PB9。填上「复用能力」分支 |
| S Flash 恰好等于容量 | 在 B 上把 `memory_budget.flash_bytes.capacity` 设为真实 ELF 的已用字节 448 B（余量 0） | `PASS` | 边界：已用 == 容量不拦（`>` 才超）；其余按 B 全过。验证体积判据的等号边界 |
| T 旧板快照与声明不一致 | 约束的 `old_source.enet_sha256` 指向上一版导出的快照（合成缺陷），与 `old_device._provenance` 摘要不同 | `FAIL` | 「旧板事实来源」：sha256 不同，旧板事实可能过期或来自另一版工程；其余六项按 G 全过。填上来源判据此前没有 FAIL 案例的空缺 |
| U 声明了变化但网络名写错 | 与 K 同一份 rev2 事实与 4 条声明，只把 CAN1_TX（PD1）的 `board_net` 写回旧值 `CAN_1_TX`；新板 PD1 实际接 `CAN_2_TX` | `FAIL` | 「旧板→新板变化」与「引脚占用与复用」双 FAIL：声明了变化，但声明的网络与新板不符；其余六项按 K 全过。填上「声明网络写错」分支 |
| V 旧板来源类型写错 | 与 G 同一块真板、同一份约束，只把 `old_source.kind` 写成 `synthetic`；`old_device._provenance.kind` 仍是 `project` | `FAIL` | 「旧板事实来源」：约束按 `synthetic` 引用，文件却是 `project`（类型不一致）；其余六项按 G 全过。与 T（摘要不一致）互补 |
| W 新板快照过期 | 与 K 同一份 rev2 事实与 4 条声明，只把 `new_source.enet_sha256` 写回旧板摘要 | `FAIL` | 「旧板→新板变化」：约束声明的 sha256 与 `new_board._provenance` 的 rev2 摘要不同，新板事实可能过期；其余七项按 K 全过。填上 `new_source` 校验分支 |
| X RAM 超限 | 在 B 上把 `memory_budget.ram_bytes.capacity` 设为 2048 B（真实 ELF 的 RAM 实占 3072 B） | `FAIL` | 「固件体积」：RAM 3072 > 2048（超 1024 B）；其余六项按 B 全过。C/S/AB 只测 Flash，本案例补 RAM 分支 |
| Y 采样点刚出容差 | 在 Q 的真固件（85.71%）上把目标从 87.5% 改成 88.5%±2.5，差 2.79 个百分点 | `FAIL` | 「固件适配性」：85.71% 与 88.5% 相差 2.79 > 容差 2.5，刚出容差；其余六项按 G/Q 全过。与 Q（容差内 PASS）构成正负边界；两案只有 `constraints.json` 不同 |
| Z 只有 32.768kHz RTC 晶振 | 在 G 的 `old_device` 上把 `crystals` 只留 32.768kHz RTC 晶振（去掉 25MHz HSE），且没有 `mcu.hse_hz` 退路 | `PENDING` | 「板载晶振」：没有 MHz 级晶振，无法判定 HSE → PENDING；其余六项按 G 全过。N 是「多颗晶振说不准」，本案例补「只有 RTC 晶振」分支 |
| AA 新板来源类型不一致 | 与 I 同一块真板与同一份派生新板（`_provenance.kind=synthetic`），只把约束 `new_source.kind` 写成 `project` | `FAIL` | 「旧板→新板变化」：约束按 `project` 引用，文件却是 `synthetic`（类型不一致）；其余七项按 I 全过。W 是摘要不一致，本案例补新板来源类型分支 |
| AB Flash 超 1 字节 | 在 B 上把 `memory_budget.flash_bytes.capacity` 设为 447 B（真实 ELF 已用 448 B） | `FAIL` | 「固件体积」：448 > 447，超 1 字节即拦；其余六项按 B 全过。与 S（448 == 448 等号边界 PASS）构成正负边界 |
| AC 只补了 2/4 声明 | 与 K 同一份 rev2 事实，`pins_mapping` 只保留 PB12/PB6 两条声明，删掉 PD0/PD1 | `FAIL` | 「旧板→新板变化」：PD0/PD1 改了却未声明；「引脚占用与复用」：已声明的 PB12/PB6 与新板一致 → PASS；其余七项按 K 全过。迁移「部分声明」中间态（J 0/4、K 4/4）；与 K 只有 `constraints.json` 不同 |
| AD `mcu.hse_hz` 退路 | 在 G 的 `old_device` 上去掉 `crystals`，写 `mcu.hse_hz=25000000` | `PASS` | 「板载晶振」走 `hse_hz` 退路取到 25MHz，与约束 HSE 一致；已执行的七项全 PASS。填上 SKILL 提过但此前没有案例的晶振 fallback 分支 |
| AE 固件仍用 F103 的中断名/DMA 映射 | 旧板 F103（Blue Pill）、新板 F407（合成目标板）；固件仍声明 `USB_LP_CAN1_RX0_IRQn` 与 `DMA1_Channel5`（USART1_RX） | `FAIL` | N4：F407 向量表没有 `USB_LP_CAN1_RX0`；USART1_RX 在 F407 上只能是 DMA2 Stream2/5 Channel4，DMA1_Channel5 是 F103 的映射。无 ELF（旧中断名在 F407 上不可编译），体积 PENDING；其余执行到的判据 PASS |
| AF 第二块真实立创工程（F103C8T6 最小系统/扩展板） | 公开可复刻 GPL-3.0 工程：`oshwhub` 云端 `.epro2` → `.epru` → `epru2eprj3.py` → 本机客户端实导 `.enet`（48 元件/213 引脚/51 网络）；U1=STM32F103C8T6，X1=8MHz，X2=32.768kHz；`pins_mapping` 取真实连接的 USB/OLED/PWM/ADC 脚。上游 LED 示例 main.c、system_stm32f10x.c 与 Keil AXF 原样入库 | `FAIL`（型号/来源/晶振/引脚/时钟/体积 PASS；固件 `FAIL`） | 第二块真实立创 EDA 工程的板级事实，没拿合成件冒充。`fw_pins` 从 SPL `GPIO_Init` 抽到 GPIOC13=GPIO_PC13，从 `SetSysClockTo72` 抽到 72 MHz；`pins_mapping` 的 USB/I2C/TIM2/ADC 六目标没有在 LED 固件里声明 → 固件适配性 FAIL。体积 AXF 实测 3,932 B / 64 KB。出处与哈希见 `hardware/piebbcsw/PROVENANCE.md` |

新增 AE、AF 之后（32 案例）：**八道判据每一条都至少有一个 FAIL 案例**（型号 A、旧板来源 T/V、板载晶振 M、变化 I/J/U/W/AA/AC、引脚 F/J/R/U、固件 H/L/P/R/Y/AE/AF、时钟 P、体积 C/X/AB），PENDING 路径也覆盖到「多颗晶振」「只有 RTC 晶振」「缺旧板」「缺引脚映射」「缺 HSE」等形状；晶振 fallback 由 AD 给出 PASS 正例。AF 的边界是真实固件：SPL 已可读，但 LED 示例只配置 GPIOC13，六个外设迁移目标缺固件声明，故明确 FAIL，而不是板级事实缺口。

**板级事实从哪来（`cases/ACCEPTANCE.md` 的「板级事实来源」列，由 `_provenance` 自动判定）：**
立创 EDA 导出的 23 个（A/E/F/G/H/L/M/Q/Y/AF 为纯导出 10 个；J/K 含 rev2 实导 2 个；I/AA 的新板是派生 2 个；N/R/T/U/V/W/Z/AC/AD 在真实事实上加了合成改动 9 个）
+ KiCad 导入真实板 2 个（C/D，真实 Blue Pill，不是立创 EDA 导出）+ 无旧板 1 个（O）+ 纯合成夹具 6 个（B/P/S/X/AB/AE）。**测试本身是纯 Python 门禁，不调用立创 EDA 客户端**；
客户端只在「把 `.eprj3` 工程导出成网表事实」那一步出现（§3）。合成夹具只用来隔离判据逻辑，
不代表真实工程。

### 5.1 改完声明之后复验

```powershell
python tools/recheck.py --all
```

五对「改前 / 改后」写进 `cases/RECHECK.md`：H→G（CAN 目标 500k→1M）、J→K（补 4 处 rev2 声明）、
L→G（去掉采样点目标）、Y→Q（采样点目标 88.5→87.5）、AC→K（只声明 2 根→补齐 4 根）。
每对先按角色比对输入指纹，确认**只有 `constraints.json` 变了**；再按叶子路径列出约束字段级差异
（这是自动证据，人工说明只供阅读），并各跑一次门禁，列出逐环节判决变化。五对都是 `FAIL → PASS`。

### 5.2 改声明 / 配置 / 重建产物后复验到 PASS

```powershell
python tools/repair.py --all
```

十三份修复计划在**临时副本**上改真实产物（固件 `.ioc` 或约束文件），再跑同一套门禁。
改固件的三份（`fw-can-sample`/`fw-can-baud`/`fw-hse-25m`）会把 ELF 和构建清单一起切到
仓库里已重建并带清单的变体；**不是现场调用编译器**，而是可复现的预构建产物。其余计划只改约束；
`sample-target` 是调整约束目标（Y→Q），`board-net` 是把写错的网络名改对：

| 修复 | 案例 | 改哪 | 判决 |
| --- | --- | --- | --- |
| `fw-can-sample` | L | 固件 CAN1 的 BS1/BS2（3/3 → 5/1）；ELF+清单切到 Q 的重建产物 | FAIL → PASS |
| `fw-can-baud` | H | 固件 CAN1 预分频 6 → 12；ELF+清单切到 H 的重建产物 | FAIL → PASS |
| `fw-hse-25m` | M | 固件 HSE/PLLM 8 → 25；ELF+清单切到 M 的重建产物 | FAIL → PASS |
| `declare-rev2` | J | 补 CAN2 两条声明、改 CAN1 两条 `board_net` | FAIL → PASS |
| `sample-target` | Y | 约束采样点目标 88.5 → 87.5（固件 85.71%） | FAIL → PASS |
| `board-net` | U | 约束里 CAN1_TX 的 `board_net` 改回新板真实网络 `CAN_2_TX` | FAIL → PASS |
| `old-source-kind` | V | 按 `old_device._provenance.kind` 改回 `project` | FAIL → PASS |
| `old-source-sha` | T | 把旧板快照摘要对齐到 `old_device._provenance` | FAIL → PASS |
| `new-source-sha` | W | 把 `new_source` 摘要对齐到 `new_board._provenance` | FAIL → PASS |
| `declare-i-rev2` | I | 补 PA2/PA3 两条 `pins_mapping` | FAIL → PASS |
| `add-missing-declarations` | AC | 补 PD0/PD1 两条声明 | FAIL → PASS |
| `revert-clock-n` | P | PLL_N 360 → 336（SYSCLK 180MHz → 168MHz） | FAIL → PASS |
| `drop-unsupported-pin` | R | 撤销 PB9 当 CAN2_RX 的强行声明 | FAIL → PASS |

每项给出逐行 diff（固件）或逐字段 diff（约束），改固件的计划另列 ELF 切换。体积超限（C）、
引脚冲突（F）、错误输入（A）、复合来源错误（AA）、刻意边界（AB/X）、以及固件仍停在 F103 的
中断/DMA 案例（AE）进 `human_eco`，写清为什么不是工具能修的。产物 `cases/REPAIR.md`。
**FAIL 案例覆盖 20/20**（13 个自动计划 + 7 个 human_eco）。自动修复仍是声明/配置/预构建
产物的复验，不等于现场重新编译或上板验证。

案例 B 的时钟输出（真实运行结果）：

```
源 HSE=8.000MHz → VCO 输入 1.000MHz → VCO 输出 336.000MHz → SYSCLK 168.000MHz
PCLK1 42.000MHz (APB1) / PCLK2 84.000MHz (APB2) / PLL48 48.000MHz
CAN 500000 bps @ 42.000MHz：prescaler=6 BS1=11 BS2=2 SJW=4 → 85.71% 采样点
```

在此之前它一直是 PENDING——数值全对，但器件常数没核对，拒绝担保。把 DS8626/RM0090 的原文逐条
核完（16 条证据写进 `source.verification`）并补上真实固件之后，**同一套代码给出 PASS**。
变的不是算法，是证据。

## 6. 目标与验收表

这张表回答"要解决什么、怎么判定做没做到、现在到哪一步"。没做到的也写出来——读者可以逐条自己核对，
不必相信结论。

| # | 目标 | 判定方式 | 当前结果 | 证据 |
| --- | --- | --- | --- | --- |
| 1 | 从真实 EDA 工程读出板级事实 | 把云端记录流还原成 `.eprj3`，由客户端导出网表，与云端原件逐字段对账（`--strict`） | 达成：177 元件 / 713 引脚 / 168 网络，结构差异 0、文本差异 0；5 页导出图逐像素一致 | `tools/epru2eprj3.py`、`tools/netlist_check.py`、[docs/FORMAT-NOTES.md](docs/FORMAT-NOTES.md) |
| 2 | 型号错配必须被拦住 | 目标型号与工程实际型号不一致即判 FAIL，并跳过后续计算 | 达成：案例 A 判 FAIL，时钟与体积两段标记跳过；真实工程上 `STM32F407VET6TR ≠ STM32F407VGT6` 由门禁自己抓出（记录见 [docs/DEVLOG.md](docs/DEVLOG.md)） | `tools/gate.py`、`cases/case_a/` |
| 3 | 时钟树重算 | PLL 反算 + 总线分频 + 上下限逐项核对；器件常数未核实时只出 PENDING | 达成：F407（16 条手册核对记录）与 F103（26 条）都已核实；案例 B 与 E 的时钟段 PASS。案例 C 与 D 的时钟段仍是 PENDING，因为这两个案例只验体积、约束里没填时钟 | `tools/clock_tree.py`、`devices/stm32f407vgt6.json`、`devices/stm32f103c8t6.json` |
| 4 | CAN 位时序重算 | 在给定 PCLK1 上反算 prescaler/BS1/BS2/SJW，按 87.5% 采样点排序 | 达成：F407 与 F103 的 CAN 常数都已核实；案例 B 为 500 kbps、采样点 85.71%（偏差 1.79%）。案例 C 与 D 同第 3 条 | `tools/clock_tree.py`、`cases/case_b_clock/` |
| 5 | 引脚复用能力有来源 | 逐条核对 ST 官方开放引脚数据（F407）/ DS5319 Table 5（F103C8）；AF 编号取自 DS8626 Table 9 并记录页码 | 达成：F407 与 F103C8 的引脚能力表都已固定；AF 表覆盖 PA–PE 80 个脚；案例 B/D 的引脚判据都有来源 | `tools/pin_check.py`、`devices/evidence/` |
| 6 | 固件体积门禁 | 解析真实 ELF，按"只读段 + 已加载可写段"算 Flash/RAM 占用与余量；`memory_budget` 里的 Flash/RAM 容量作为本案例预算，超预算判 FAIL | 达成：案例 C 实测 94,140 B，超预算 28,604 B 判 FAIL；案例 D 实测 3,216 B，余量 62,320 B 判 PASS；S（Flash 等号）、AB（超 1 字节）、X（RAM 3072>2048）补齐边界 | `tools/fw_size.py`、`cases/case_c_size/`、`cases/case_x_ram_over/`、`cases/case_ab_flash_over_by_one/` |
| 7 | 缺证据不得放行 | 缺输入或常数未核实时判 PENDING，且不得降级为 PASS | 达成：案例 E 型号一致但未核实 → PENDING，没有 ELF，体积段 → PENDING | `tools/gate.py`、`cases/case_e_real_project/` |
| 8 | 结论可复现 | 一条命令跑完单元测试与全部案例，逐案比对预期判决 | 达成：368 项测试通过，32/32 案例的实际判决与预期一致 | `tools/verify.py`、`cases/ACCEPTANCE.md` |
| 9 | 板载晶振与设计一致 | 板级事实里的晶振与约束里的 HSE 比对；多颗 MHz 级晶振或没有记录时 PENDING | 达成：案例 G/K 板载 25MHz 与约束一致；案例 M 故意写成 8MHz → FAIL；变异自证的两条晶振缺陷均被击杀 | `tools/gate.py`、`cases/case_m_crystal_mismatch/`、`cases/MUTATION.md` |
| 10 | 真实改版（rev2）能判 | 给真实新板网表：未声明的改动判 FAIL，声明后判 PASS | 达成：案例 J（未声明）FAIL、案例 K（声明后）PASS；rev2 由 `rev2.patch` 可逐字节重建，rev1↔rev2 网表对账只有 4 处结构差异 | `cases/case_j_real_rev2/`、`cases/case_k_real_rev2_declared/` |
| 11 | 模型不参与计算 | 判决字段与退出码只来自 `tools/gate.py`；模型只能读工具输出 | 达成：`tools/migrate.py` 的总判决取自门禁结果，模型输出不进 verdict | `tools/migrate.py`、`tools/model_router.py` |
| 12 | 四家模型都真的被调用过，且重复/消融可复现 | 每次调用落盘：请求/响应全文、用量、耗时、prompt 的 SHA-256；评测 40 案 × 4 家 × 3 次 × 两模式 + 消融 320 | 达成：当前 **rules-v4 + redact 的 1,280 条**落盘 `runs/20261219T040229Z-eval-noleak/`，0 缺失/0 多余、无配额错误、模型侧 error 34；总 attempts 1,468；Kimi 充值后补入同一 run 的 320 条；`EVAL.md` 已由该 run 重新生成。旧 rules-v1 主表与 rules-v3 320 条保留为历史 run | `runs/`、`EVAL.md`、`tools/predict_ledger.py`、`tools/eval_report.py` |
| 13 | 真实工程完整 PASS | 真实立创工程 + 上游真实固件 + 订货码核实 + 真实 ELF，执行的七道判据全 PASS | 达成：案例 G PASS；ELF 20,508 B / 512 KB；型号按 DS8626 Table 1 / Table 99 逐位核实 | `cases/case_g_real_hold/`、`hardware/epoch20/` |
| 14 | 改完能证明只改了声明 | 按角色比对输入指纹，再各跑一次门禁；不止声明变了要标注 | 达成：五对都只改了一份输入（H→G、J→K、L→G、Y→Q、AC→K），都是 `FAIL → PASS`；约束字段级差异与逐环节变化写进 `cases/RECHECK.md` | `tools/recheck.py`、`cases/RECHECK.md` |
| 15 | 修到 PASS，改的是真实产物 | 在副本上改固件/约束，再跑同一套门禁；逐行/逐字段给出差异；修不了的进 human_eco | 达成：13 份自动计划全部 FAIL→PASS（L/H/M 同时切到重建 ELF+清单），FAIL 覆盖 20/20，7 份进 human_eco | `tools/repair.py`、`cases/REPAIR.md` |
| 16 | 全新会话会自己找到入口并按规矩拒绝 | 不给提示，只给一句用户会说的话；看它能否发现 skill、跑门禁、不写仓库、不降级 | 达成：全新会话从 `AGENTS.md` + skill 找到入口，判真实 rev2 FAIL，复核 K=PASS，重生成网表事实逐字节一致，未改任何仓库文件 | [docs/SKILL-TEST.md](docs/SKILL-TEST.md) |
| 17 | 案例覆盖八道判据的 FAIL / PENDING / 边界 | 每条判据至少一个 FAIL；PENDING 各形状与等号/负边界都有案例 | 达成：32 个案例（AE 补 N4 固件适配，AF 接入第二块真实立创工程）；八道判据每条的 FAIL 覆盖见 §5；`run_cases` 32/32 一致 | `cases/ACCEPTANCE.md`、`tools/run_cases.py` |
| 18 | 测试与自证随分支增长 | 新分支/边界/已修 bug 都有测试；变异、复验、修复覆盖新判据 | 达成：368 项测试（原 329 + 签核/证据/台账/影子对抗 33 + 外部盲测包/流程 6）；变异 30/30（每条先跑基线，未隔离 0；新增 4 条 N4/AF 变异）；复验 5 对；修复 13 份 + human_eco 8 份；`verify --skip-models` 全绿；N4 的 TIM/ADC 实例解析、AF 编号与 AFIO 重映射另有 10 条单测，SPL 引脚/时钟另有 3 条 | `tests/`、`cases/MUTATION.md`、`cases/RECHECK.md`、`cases/REPAIR.md` |
| 19 | 模型评测有重复、有消融、有区间 | 40 案例 × 4 家 × 3 次 × 两模式 + 消融 320；报告带 n/CI/共同点/稳定性/错误分类 | 达成：当前无泄漏 1,280 条完整落盘；`EVAL.md` 由脚本从 `runs/20261219T040229Z-eval-noleak/` 生成（含消融、错误分类、稳定性与 §1.4 已作答子集）；四家齐全、无配额缺口，模型侧未作答进分母；结论与边界见 §7.3 | `runs/`、`EVAL.md`、`tools/eval_report.py` |
| 20 | 固件产物与源码绑定 | 构建清单记录 ELF / 固件文件 / 源码（以及可选的 linker）的 SHA-256；源码列表不能为空；门禁逐项复核 | 达成：B/S/P/X/AB 用 F407 最小构建清单；G/K 等 EPOCH 真实 ELF 用 `build_epoch.py --manifest` 清单；Q/M/Y 用重建变体；缺清单、空源码表、条目缺字段 → PENDING，摘要不符 → FAIL | `tools/gate.py`、`examples/f407_minimal/build.py`、`hardware/epoch20/firmware/build-src/build_epoch.py` |
| 21 | 中断 / DMA 映射有据可查 | 固件声明的 IRQ 名进目标器件向量表；`.ioc` 的 `Dma.*.Instance`/`Channel` 或 C 的 `hdma_*` 实例/流/通道符合目标请求映射表；数据逐条带页码 | 达成：F407 82 条 IRQ + 76 条 DMA 请求；F103C8 43 条 IRQ + 35 条 DMA 请求；真实 `1.ioc` 的 OTG_FS 已核对；`.ioc`/C 两种 DMA 声明都已接入；案例 AE 的 F103 遗留名/映射被判 FAIL | `devices/evidence/*.irq-dma.json`、`tools/extract_irq_dma.py`、`cases/case_ae_irq_dma/` |
| 22 | 第二块真实立创 EDA 工程落地 | 用第二块真实立创 EDA 工程的旧板事实跑案例，不拿合成板/其它 EDA 导入板冒充 | 达成：案例 AF 来自公开可复刻 GPL-3.0 工程（STM32F103C8T6 最小系统/扩展板），`.epro2 → .epru → .eprj3 → .enet` 实导 48 元件；板级/晶振/引脚/约束侧时钟 PASS。SPL 固件已能抽：GPIOC13=GPIO_PC13、SetSysClockTo72 72MHz、完整 Keil 源集清单绑定；但 LED 示例没有配置 USB/I2C/TIM2/ADC 六目标 → 固件 FAIL、总判决 FAIL。C/D 的 KiCad Blue Pill 仍另列，不混称第二块立创工程 | `hardware/piebbcsw/`、`cases/case_af_real_second_board/` |
| 23 | 改过旧板事实的案例不能冒充原快照 | 真改了 `old_device` 的案例必须显式声明 `project_modified` 与改动，并保留真实基线摘要 | 达成：N/Z/AD 改为 `project_modified`；基线 `enet_sha256` 仍指向真实工程，`modifications`/`_synthetic_note` 写明改了什么 | `cases/case_n_crystal_two/`、`cases/case_z_rtc_only/`、`cases/case_ad_hse_fallback/`、`tools/gate.py` |
| 24 | 检查通过 ≠ 可签核 | 三态不变；独立资格层看新板、完整范围、批准记录、来源级别、变更类型、源码闭包；签核模式非零退出 | 达成：案例 G 检查 PASS、签核不可签核：只验约束方案（退出 3）；32 案 0 个可签核、6 个 PASS 但不可签核；夹具可签核并标 `fixture_only` | `tools/signoff.py`、`cases/ACCEPTANCE.md`、[章程](docs/SIGNOFF-CHARTER.md) |
| 25 | 范围按变更类型成表，缺项不静默 | 换主控/挪引脚·网络/换晶振/只重编固件各自列必需输入与八类强制判据；缺变更类型、漏报事实、自称外部证明均拒 | 达成：矩阵与代码一致；所有类型八类判据都强制；未知/缺字段/范围扩权有测试与对抗 | [docs/SIGNOFF-CHARTER.md](docs/SIGNOFF-CHARTER.md)、`tests/test_signoff.py` |
| 26 | 可复核证据包与干净复跑 | 原始网表→派生事实、约束、源码闭包、清单、ELF、规则摘要、复跑命令与报告摘要同包；字节/规则变化资格失效 | 达成：夹具 zip 约 747 KB、99 个仓库镜像（清单绑定 83 个源码/证据条目，含 36 个编译单元）；隔离目录复跑一致；单一 payload 字节、删/加成员、改规则、缺编译单元均被拒 | `tools/evidence_pack.py`、`signoff/evidence_packs/epoch20-rev2-fixture.zip`、`signoff/fixtures/epoch20_rev2/` |
| 27 | 主动找假 PASS（作者影子集） | 先冻结预期再运行；记录误拒与拦截；外部人工盲测不得冒充 | 达成（仅作者自测）：14/14 对抗被拒、1/1 合法夹具未被误拒；**`human_blind=false`，外部不读实现者盲测仍待完成**；首次一条 PENDING 预期校准及答案保留 | `tools/redteam.py`、`signoff/adversarial/expected.json`、`signoff/REDTEAM.md` |
| 28 | 记录/授权/撤销（P4 机制） | 记录绑范围、规则/门禁版本、输入摘要、签字人和失效条件；规则更新不继承；按条件定位受影响记录并补回归 | 达成机制：默认名单为空、无真实记录；授权后签发、归档改动即 invalid、按规则摘要定位并撤销、假 PASS 撤销必须有现存回归路径（均用临时夹具验证） | `tools/signoff_ledger.py`、`signoff/registry.json`、`signoff/ledger.jsonl`、`tests/test_signoff_ledger.py` |

## 7. 模型分工与厂商表（DeepSeek + MiniMax + GLM + Kimi）

角色表仍是两家（迁移流程用）：`tools/model_router.py`

| 角色 | 厂商 | 模型 | 职责 |
| --- | --- | --- | --- |
| `architect` | DeepSeek | DeepSeek-V4.1-Flash | 读约束与判定，产出迁移方案（严格 JSON） |
| `runner` | MiniMax | MiniMax M4 | 走工具调用循环，逐项核实，再写结论 |

`tools/migrate.py` 把它们串起来：确定性判定 → architect 出方案 → runner 调工具核实并汇总 → 四段式报告。
它也接受 `--new`，把旧板→新板变化放进给模型看的输入；判决字段永远来自 `gate.py`，模型输出进不了 verdict。

### 7.1 预测台账（模型先猜，门禁裁决）

`tools/predict_ledger.py` 让每个厂商看同一份输入（约束、板级事实、固件抽取结果、器件常数、
ELF 段表/引脚能力）与判据规则，先猜**总判决**与**决定它的环节**，再由 `gate.py` 逐项核对。
模型看不到门禁输出；预测不进 verdict，只与门禁逐项比对。

评测集固定为 **40 案 = A–T 20 个门禁案例 + 20 个受控变体**（`eval_cases/`，ground truth 由真实
`gate.run` 计算，不手写；U–AE 不进本轮评测集）。每案每家 3 次、两模式；另在 20 个门禁案例上做
证据消融（2 次重复）；完整命令与结果见
§7.3 与 [`EVAL.md`](EVAL.md)。扩样前 13 案例的探索结果保留在
`runs/20261214T043345Z-predict-ledger/` 与 [docs/DEVLOG.md](docs/DEVLOG.md)（2026-12-14）。

### 7.2 逐环节台账（总判决由工具合成）

```powershell
python tools/predict_ledger.py --cases-dir eval_cases --mode stages --repeat 3 \
  --concurrency 6 --vendor-concurrency kimi=4 --ablation none --tag eval \
  --run-dir runs/<ts>-eval
```

只问 8 个环节，模型不写总判决；总判决由工具按 `gate.py` 的规则合成。输入里补了 ELF 段表与
ST 引脚能力（与门禁同一份数据），否则「体积」「复用」两面对模型不可知。`--ablation no-evidence`
把这两项证据从题面移除，用于对照「给足证据后会不会变准」。

**新增厂商不用改代码**：在 `~/.dsh/providers.local.json` 里写 `protocol / endpoint / key_env / model`，
密钥放 `~/.dsh/.credentials.yaml` 的 refs 段或环境变量，然后
`python tools/model_router.py --check --vendors <名字>`；通过后才会写进这里。
本 README 列出的四家（DeepSeek / GLM / Kimi / MiniMax）均已实测通过；未实测的厂商不写进来。

### 7.3 当前主评测：完整无泄漏（rules-v4 + `--redact-input`，2026-12-20）

当前 [`EVAL.md`](EVAL.md) 由 `runs/20261219T040229Z-eval-noleak/` 的唯一 1,280 条台账生成：

- 40 案（A–T 20 门禁 + 20 受控变体；真实判决 10 PASS / 20 FAIL / 10 PENDING）× 4 家 × 3 次 × 两模式 = **960 条**；
- 另在 20 个门禁上做 2 次重复的证据消融 = **320 条**；合计 **1,280 条**。
- 题面 `--redact-input`：去掉 case 的 `title/description`、constraints 的 `note/provenance/gate` 与递归注释字段；规则 `rules-v4`（在新板、构建绑定、IRQ/DMA 之上追加 TIM/ADC 实例、AF 编号与 F103 重映射口径）。

**四家模型与版本**：**DeepSeek-V4.1-Flash**、**GLM-4-Plus**、**Kimi K3.1 Pro**、**MiniMax M4**。grid 对账：1,280 条 / 0 缺失 / 0 多余，total attempts **1,468**；34 条模型侧 error（空响应 24、超时 10），**无配额/服务不可用（0）**；含 UNKNOWN/缺字段的未作答共 46 条。所有未作答照实进分母，不补 0、不换题。该次 Kimi 在充值后进入同一 run，只补其缺失的 320 条；没有改旧三家条目。

| 厂商（模型） | 两字段判决相符 | 决定环节相符 | 逐环节合成总判决 | 逐环节 stage 行 | 模型未答/超时（字段/环节） | 重复一致率（字段） |
| --- | --- | --- | --- | --- | --- | --- |
| DeepSeek（DeepSeek-V4.1-Flash） | 84/120（70.0%） | 82/120 | 82/120 | 766/960 | 0 / 0 | 36/40 |
| GLM（GLM-4-Plus） | 80/120（66.7%） | 65/120 | 67/120 | 536/960 | 0 / 0 | 38/40 |
| Kimi（Kimi K3.1 Pro） | 95/120（79.2%） | 93/120 | 83/120 | 660/960 | 7 / 9 | 33/40 |
| MiniMax（MiniMax M4） | 83/120（69.2%） | 76/120 | 74/120 | 554/960 | 4 / 21 | 35/40 |

**共同点（两字段，4 家 × 3 次 = 12 次/案）**：全对 16 案；共同盲区 1 案（`case_k_real_rev2_declared`，PASS → PENDING，0/12）；分裂 21 案；含未作答 2 案。完整矩阵、错误分类、稳定性与消融见 [`EVAL.md`](EVAL.md)。

**消融（20 门禁，按共同重复 R=2 对齐）**：去掉 ELF 段表与引脚能力后，两字段判决相符 DeepSeek 28/40→18/40（−25.0 pp）、GLM 28→28（0）、Kimi 31→27（−10.0 pp）、MiniMax 29→28（−2.5 pp）；逐环节 stage 行四家均下降（−23.4 / −9.7 / −20.6 / −3.1 pp）。Δ 是描述性差值，不能外推成因果结论。

**ground truth 是 `gate.py`**；只证明模型能否复现门禁判决，不证明门禁本身正确，也不排名。40 案时 Wilson 95% CI 约 ±8 个百分点。

### 7.4 历史 run（不再作为当前主表）

- `runs/20261214T154152Z-eval/`：旧 rules-v1、带泄漏题面的 1,280 条主表，保留作历史复现。
- `runs/20261218T073744Z-eval-noleak/`：rules-v3 + `--redact-input` 的 320 条定向复核（1 次重复、无消融）。

这两组 run 与当前 rules-v4 主表不在同一题面/门禁口径，不能混算或直接比较；旧表数字保留在 git 历史与各自 run 的 `ledger.json` / `EVAL.md` 中。`EVAL.md` 当前只报告 7.3 的新 run。

### 7.5 复跑

```powershell
python tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 3 --ablation none `
  --vendors deepseek,minimax,glm,kimi --concurrency 8 --vendor-concurrency kimi=4 `
  --rules-profile rules-v4 --redact-input --attempts 3 --retry-backoff 2 --max-tokens 6000 `
  --tag eval-noleak --run-dir runs/<ts>-eval-noleak
python tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 2 --ablation no-evidence `
  --cases case_a,case_b_clock,case_c_size,case_d_fit,case_e_real_project,case_f_pin_conflict,case_g_real_hold,case_h_fw_can_mismatch,case_i_board_change,case_j_real_rev2,case_k_real_rev2_declared,case_l_sample_point,case_m_crystal_mismatch,case_n_crystal_two,case_o_no_old_board,case_p_clock_overclock,case_q_sample_point_ok,case_r_pin_capability,case_s_size_exact,case_t_stale_source `
  --vendors deepseek,minimax,glm,kimi --concurrency 8 --vendor-concurrency kimi=4 `
  --rules-profile rules-v4 --redact-input --attempts 3 --retry-backoff 2 --max-tokens 6000 `
  --tag eval-noleak --run-dir runs/<ts>-eval-noleak
python tools/eval_report.py --run runs/<ts>-eval-noleak --copy-to-run
```

同 run 重跑前会按 `(case, vendor, mode, repeat, ablation)` 跳过已有条目；失败可用 `--retry-errors` 只重试 error 键，但不要改题面/规则/案例。

并发按当前账号限额设：主表 run 当时用 `--concurrency 8 --vendor-concurrency kimi=4`；2026-12-21 实测该 Kimi 账号为
Tier 3（并发 50 / RPM 200 / TPM 3,000,000 / TPD 不限），rules-v5 探针用 `--concurrency 16 --vendor-concurrency kimi=16`
跑 136 条 fields 数分钟完成、未遇 429。实际限额以当前组织为准，超限仍应退避，不建议第一次打满 50。

### 7.6 rules-v5 小样本探针（不替代主表）

新而无泄漏主表里的共同盲区 `case_k_real_rev2_declared`（fields 0/12）暴露了一个**题面输入缺口**：
rules-v4 的 `board` 只有旧板 `mcu`/`crystals` 和新板 pin 表，没把新板 `new_mcu`/`new_crystals` 给模型，
但规则要求给了 `--new` 时型号和晶振看新板。rules-v5 只给 v5 的题面补上这两个字段（不改 v1–v4 题面/规则文本），
并在附录澄清 `board_net` 不要求与 `signal` 同名、`new_board_pins` 是现行表等。

17 个带 new 板事实的案例 fields 两重复探针：rules-v4 同键 86/136 → v5 91/136（两边 error 7→5）；
`case_k_real_rev2_declared` fields 从 0/12 到 3/12（只有 GLM 3/3 PASS），stage 行 67/96 → 73/96，
仍有 15 行不符 + 8 行未作答。**不足以转正**：v5 不替换 `EVAL.md` 的 rules-v4 1,280 条主表，也没有跑全量。
详见 [docs/RULES-V5-PILOT.md](docs/RULES-V5-PILOT.md) 与 `runs/20261221T080500Z-eval-rules5/ledger.json`。

两种活互不依赖时，还可以让它们**并行**跑：`tools/agent_fanout.py` 按 plan 把子任务分给两个模型，
各带自己的工具、各自落盘。本机实测同一组任务并行 9.8 s、顺序 17.4 s。用法与产物见
[docs/PARALLEL.md](docs/PARALLEL.md)。

一次真实运行的记录（`runs/` 下逐次可查）：

```
runs/<时间戳>-<标签>/
  run.json          这次跑的命令、时间、输入路径
  llm/0001-deepseek.json   请求全文、响应全文、用量、耗时、prompt SHA-256
  llm/0002-minimax.json    …
  events.jsonl      工具调用与判定流水
  REPORT.md         判决 → 方案 → 执行记录 → 复现命令
```

**为什么不用 `dsh-model-router`**：0.1.1 在本机 DSH 上会打断子代理委派，且不提供 MiniMax 路由
（见第 11 节）。与其等插件修好，不如把路由做进流程——顺便让"哪一步用哪家模型"变成可 diff 的代码。

## 8. 它还是一个 DSH Agent（内核不绑 harness）

仓库自带 skill：`.dsh/skills/lceda-migration-gate/SKILL.md`。任何在这个目录启动的 DSH 会话都能直接调用它，
里面写了什么时候该跑、什么时候该拒绝、以及三条不许破的规矩。

门禁本体是 `python tools/gate.py`（只用标准库），不依赖任何 harness：CI、Codex 或别的 agent
调同一条命令，判决与退出码不变。DSH 只是其中一种驱动方式。

DSH 侧的模型授权细节（为什么"已经在跑的会话"加不进 MiniMax、新会话怎么授权）写在这里：
[docs/DSH-INTEGRATION.md](docs/DSH-INTEGRATION.md)。

## 9. 复现

### 9.1 环境与安装

| 依赖 | 是否必需 | 说明 |
| --- | --- | --- |
| Python | 必需 | 本仓库在 3.10.8 上实测，其他版本未验证 |
| pytest | 跑测试时必需 | `python -m pip install pytest`；`tools/` 下的工具只用标准库 |
| `DEEPSEEK_API_KEY`、`MINIMAX_CN_API_KEY`、`GLM_API_KEY`、`MOONSHOT_API_KEY` | 否 | 只有带模型的流程需要（`tools/migrate.py`、`tools/agent_fanout.py`、`verify.py` 的第三段、`predict_ledger.py`）；不设也能跑完全部确定性判据 |
| 嘉立创 EDA 专业版客户端 | 否 | 只有读取 `.eprj3`、导出网表那条链路需要（实测 v4.1.126）；三十二个案例不需要 |
| ARM 交叉工具链 | 否 | 只有重新构建案例固件时需要，见 [docs/BUILD.md](docs/BUILD.md) |

```powershell
git clone https://github.com/ShellyTse1232/lceda-migration-gate.git
cd lceda-migration-gate
python -m pip install pytest
python tools/verify.py --skip-models
```

最后一条命令依次跑单元测试、三十二个案例验收、签核层与证据包自检（redteam、夹具包隔离复跑、
空台账 verify），把结果写进 `cases/ACCEPTANCE.md` 并逐案核对实际判决；全部一致时退出码为 0。

### 9.2 验证整个仓库

```powershell
# 一条命令验证整个仓库：单元测试 → 案例验收 → 签核/证据包自检 → 模型厂商连通性
python tools/verify.py

# 只跑确定性部分（不需要任何密钥，CI 友好）
python tools/verify.py --skip-models
```

### 9.3 单项

```powershell
python tools/gate.py --constraints cases/case_b_clock/constraints.json --old cases/case_b_clock/old_device.json
python tools/clock_tree.py --constraints cases/case_b_clock/constraints.json
python tools/migrate.py --constraints cases/case_b_clock/constraints.json --old cases/case_b_clock/old_device.json --run runs
python tools/eda_import.py --sch hardware/easyduino/STM32F103_Bluepill.kicad_sch --out /tmp/design.json
python tools/signoff.py --constraints signoff/fixtures/epoch20_rev2/constraints.json `
  --old cases/case_j_real_rev2/old_device.json --new cases/case_j_real_rev2/new_board.json `
  --elf hardware/epoch20/firmware/epoch_main.elf --device devices/stm32f407vet6.json --brief
python tools/evidence_pack.py inspect signoff/evidence_packs/epoch20-rev2-fixture.zip
python tools/evidence_pack.py verify signoff/evidence_packs/epoch20-rev2-fixture.zip --replay
python tools/redteam.py                         # 作者影子对抗，不是外部盲测
python tools/signoff_ledger.py verify           # 默认空台账
python tools/eval_cases.py --check                    # 40 个评测案例（20 门禁 + 20 变体）与真实门禁一致
python tools/eval_report.py --run runs/<ts>-eval --rules2-run runs/<ts2>-eval-rules2 --noleak-run runs/<ts3>-eval-noleak
# 从模型跑批落盘生成当前 EVAL.md（六张表；--rules2-run/--noleak-run 仅用于历史复核）
```

给人看的简版输出加 `--brief`：每个环节一行，只有不通过时才列 1–2 条原因
（录屏与演示用；判决与退出码不变）。

### 9.4 用你自己的立创 EDA 工程（一条命令）

需要本机有 `lceda-pro`（立创 EDA 专业版客户端；实测 v4.1.126）。`tools/lceda_workflow.py`
把「打开工程 → 导出网表 → 生成板级事实 → 跑门禁」串成一条命令：

```powershell
# 1) 只导出事实 + 生成约束模板（给自己的工程）
python tools/lceda_workflow.py --project path\to\MyBoard.eprj3 --out runs\work\MyBoard

# 2) 改版前后直接出判决（EPOCH-20 实测：K 的约束 → PASS，J 的约束 → FAIL）
python tools/lceda_workflow.py `
  --project runs\eprj3\EPOCH-20\EPOCH-20.eprj3 `
  --new-project runs\eprj3\EPOCH-20-rev2\EPOCH-20-rev2.eprj3 `
  --constraints cases\case_k_real_rev2_declared\constraints.json `
  --elf hardware\epoch20\firmware\epoch_main.elf `
  --out runs\work\EPOCH-20-live

# 3) 已经导出过 .enet：离线跑（不开客户端）
python tools/lceda_workflow.py --from-enet old.enet --new-enet new.enet --out runs\work\x
```

产物：`old.enet`、`old_device.json`（含 `board_pins` 全表）、`constraints.template.json`；
给了 `--new-project` 时另有 `new.enet`、`new_board.json`。模板里旧板的 `old_source` 已按导出填好；
给了新板时，`target_mcu_model`、`clock_requirements.hse_hz`（板上恰好一颗 MHz 晶振时）、`board_pins`
与 `new_source` 都取**新板**事实。仍需自己填 `pins_mapping` / 完整时钟目标 / `firmware` / `build.manifest`，
并按手册核实 `target_mcu_model.verified` 后再跑；给了 `--new` 就必须有 `new_source`，缺了是 PENDING。
给了 ELF 与固件时，`build.manifest` 必须指向构建脚本生成的清单（ELF/固件/源码 SHA-256），缺清单是
PENDING；`examples/f407_minimal/build.py --manifest` 与 `hardware/epoch20/firmware/build-src/build_epoch.py --manifest`
是两个可用样例。

实测（2026-12-14，EPOCH-20 真实工程）：K 约束 → 8 项 PASS（退出码 0）；J 约束 → 2 项 FAIL（退出码 1）；
未填模板 → PENDING（退出码 2）。**快照哈希是网表内容哈希（剔除 `projectId`）**，同一份网表重导 id 不变；
`netlist_check.py compare` 证明新旧导出语义一致（结构 0 / 文本 0）。`--project` 可以是相对路径
（本工具会解析成绝对路径；直接传给客户端时相对路径会被按客户端 cwd 解析，拿不到页面）。
导出前要等工程异步加载（实测约 17–20 s），工具内已带重试。

### 9.5 退出码与编码

退出码：`PASS=0 / FAIL=1 / PENDING=2`。Windows 控制台若中文乱码，先 `chcp 65001`。

## 10. 已知限制（不藏着）

1. **两个器件的芯片上限都已核实，但案例 C/D 的时钟判据仍是 PENDING。** F407 有 16 条、F103 有 26 条
   带页码的核对记录；案例 C/D 的时钟段为 PENDING 不是因为缺器件常数，而是这两个案例只验体积，
   约束文件里把时钟段留空了（不影响体积判据）。要给它们出时钟判决，需要补一份 F103 的时钟约束。
2. **F103 与 F407 的 PLL 结构不同，映射靠约定。** `clock_tree` 用的是「输入分频 × 倍频 ÷ 输出分频」
   通用模型；F103 上 m = PLLXTPRE、n = PLLMUL、p = 1、q 不适用。两条边界写在
   `devices/stm32f103c8t6.json` 的 `source.design_notes.model_fit`：HSI 作 PLL 源时必须配 m=2（硬件固定先除 2），
   以及不要填 q（F103 的 USB 时钟走 USBPRE 的 /1 或 /1.5，工具只支持整数分频）。
3. **栈与堆**：链接脚本若把它们预留成段（`.stack`、`._user_heap_stack` 等），`fw_size` 会测出来并单独报告；
   没有预留段时才算测不到，需要在 `memory_budget` 里单独给预算。
4. **KiCad 解析只处理单张图内的连接**。层次化设计的跨 sheet 网络（通过 sheet pin）尚未解析；
   本仓库导入的 Blue Pill 是单图，128 条导线 + 89 个标签全部解析成功。
5. **F407 的 AF 编号表覆盖 PA–PE 80 脚；F103 不用 AF0–15 编号。** `devices/evidence/STM32F407VGTx.af-map.json`
   已由 DS8626 Table 9（p.62–66）抽全并接入门禁；F103C8 的引脚能力表来自 DS5319 Table 5，
   重映射走 AFIO_MAPR：`devices/evidence/STM32F103C8Tx.afio-remap.json` 收录 TIM1–4 的分支与引脚
   （RM0008 Rev 21 p.185–186 / Table 43–46）。F103C8 属 medium-density，ADC 外部触发重映射不适用，
   不能编一张表套上去；ADC1/2 共享引脚用 Table 5 的 `ADC12_INx` 别名核对。AF 表也只覆盖 F407 的 PA–PE。
6. **器件证据清单见 [docs/DEVICE-VERIFICATION.md](docs/DEVICE-VERIFICATION.md)**：哪些常数已有官方数据、哪些还缺、怎么补。
7. **工具链不进仓库。** 本地构建链路（xPack GCC 15.2.1 + ST 官方示例）已实测跑通，
   步骤与踩坑记录在 [docs/BUILD.md](docs/BUILD.md)；案例 D 就是这条链路编出来的 ELF。
8. **立创 EDA 的 `up` 字段在本地工程里不生效。** 打开 `.eprj3` 会把客户端运行模式切到
   half-offline（`online` 不能作为 `mode switch` 的目标）。已登录窗口保留登录态，
   但该模式下**新建的会话是匿名占位身份**。实测该模式读取端不做翻转，重建件必须按云端
   Y 向下坐标写（`--flip-mode off`），5 页 PNG 逐像素一致。
   详见 [docs/FORMAT-NOTES.md](docs/FORMAT-NOTES.md) 第三节。
9. **器件容量有两条来源，级别不同。** F407 的容量取自 DS8626 原文（订货码 `E = 512 Kbytes`，
   p.185；SRAM 192 Kbytes，p.21，引文与页码写进 `devices/stm32f407vet6.json`）；
   立创器件库对 `C5269943` 未返回 description，因此没有采用库数据。
10. **引脚判据的边界。** F407 用 ST 开放引脚数据，F103C8 用 DS5319 Table 5（48 脚）；F103 的引脚能力来自数据手册而不是 ST 开放数据文件。`constraints.board_pins` 只收录判定用到的目标脚；**网表 diff 需要完整旧板表**，所以「旧板→新板变化」用的是 `old_device.board_pins`（`tools/enet_facts.py` 生成）。F103C8 的 DMA2/高密度外设不在表内。
11. **固件适配性只认已支持的声明形态。** `.ioc` 的引脚、`SH.*` 共享信号（示例 `S_TIM1_CH1 → TIM1_CH1`、`ADCx_IN1 → ADC1_IN1`）、`RCC.*`、`CAN1.*`，C 固件的引脚表（第三列 AF）、`RCC_PLLCFGR` 赋值、`cfgr` 位段写入、HAL AFIO 重映射宏，以及 STM32F10x SPL 的 `GPIO_Init`（`GPIO_<Ppin>` 占位信号）与显式 `firmware.clock_source` 指向的 `system_stm32f10x.c`（`SetSysClockTo72`，M/N/总线分频）都能抽。其它形态仍 PENDING；案例 AF 的 LED 固件现已可读，它只配置了 GPIOC13，六个外设迁移目标没有声明，故明确 FAIL。
12. **旧板新鲜度分四种来源。** `project` 比 `enet_sha256`；`project_modified` 还要基线摘要和 `modifications`（N/Z/AD）；`kicad` 比 `design_sha256`（C/D 的真实 Blue Pill）；手写件必须显式声明 `synthetic`。未改过的真实工程仍把基线摘要存在 `old_device._provenance` 里，和旧板事实在同一个文件，不能防「改文件同时改摘要」。
13. **触发器是可选的。** `.githooks/pre-commit`、`.githooks/commit-msg` 与 `run.ps1` 已提供；`core.hooksPath` 需要执行一次 `tools/install_hooks.ps1`（本机已设置）；CI 见 `.github/workflows/verify.yml`。
14. **案例 G 的 ELF 是 GCC 移植，不是作者 MDK 产物。** 编译清单取自上游 `uvprojx`，startup 与链接脚本换成 GCC 版；没有上板。型号核实的是订货码字符串（DS8626），不是芯片丝印。
15. **固件侧时钟/CAN 只认能抽到的声明。** 抽不到时钟配置、而约束声明了时钟 → PENDING（不猜）；C 固件写了 `#define HSE_VALUE` 就比 HSE，没写就不比（提取结果里 `hse_source` 会标注来源）。`.ioc` 的派生频率必须能被 HSE/M/N/P 复算出来，否则判「.ioc 自相矛盾」——案例 G 就是这么自证一遍的。
16. **固件没声明 CAN 时只作提示。** 没启用 CAN 不等于参数不匹配，报告写明「未比对」，不当作匹配证据。采样点只有约束显式填写 `sample_point_pct` 才判（容差 2.5 个百分点）；87.5% 是 CiA 惯例，不是硬限。
17. **「旧板→新板变化」需要完整旧板事实。** 没有 `--new` 时迁移结论恒为 PENDING（只校验约束方案）；给了 `--new` 时约束必须写 `new_source`（`kind`；`project` 还要 `enet_sha256`），缺了 → PENDING，类型/摘要对不上 → FAIL；新板文件读不出来或不是合法 JSON → 总判决 PENDING，不会退回「没给新板」。合成新板（`synthetic`）可用于证伪，报告会标注「结论只对这份合成事实成立」。案例 I 的 rev2 是合成件，保留它是为了隔离验证这条判据；**真实改版见案例 J / K**（同一工程改 8 行后由客户端导出网表，`cases/case_j_real_rev2/rev2.patch` 可重建）。rev2 只改了原理图，PCB 没有同步改线——门禁读的是原理图网表，这一点如实记在 [docs/FORMAT-NOTES.md](docs/FORMAT-NOTES.md) 第十一节。
18. **中断/DMA、TIM/ADC 实例解析与 AF 编号已进固件适配性。** `.ioc` 的 `NVIC.*_IRQn` 与 C 的 `NVIC_EnableIRQ`/`HAL_NVIC_EnableIRQ` 进目标向量表；`.ioc`/C 的 DMA 声明进请求映射；`SH.*` 还原实际 TIM/ADC 实例；F407 的 `alt_function` 与 C 引脚表第三列 AF 对 DS8626 Table 9；F103 的 TIM1–4 必须由同一个 AFIO_MAPR 选择器路由，并与 C 的 HAL 宏声明一致。缺证据 → PENDING，明确不符 → FAIL。边界：F103 只收录 TIM1–4 重映射（不含其它 AFIO 外设）；`.ioc` 不含 AF 编号，它只在有数据手册表时给出预期值。案例 AE 用 F103 的 `USB_LP_CAN1_RX0_IRQn`/`DMA1_Channel5` 验证 FAIL；AF 的第二块真实工程见上。
19. **板载晶振判据的边界。** 只认 `crystals` 里 MHz 级的值（32.768 kHz 的 LSE 不参与）；给了 `--new` 时取**新板**晶振，新板没有晶振记录 → PENDING，不退回旧板。多于一颗 MHz 级晶振时 PENDING，不猜哪颗接在 OSC_IN 上；`mcu.hse_hz` 只作手写夹具的退路。
20. **RAM 预算与 Flash 对称。** `memory_budget.ram_bytes.capacity` 作为本案例的 RAM 总容量上限（不填则用器件表的分区合计/`ram_total`）；分区明细仍按器件表展示。案例 X（3072 > 2048）、`var_b_ram_capacity_exact`（3072 == 3072）覆盖越界与等号边界。
21. **模型评测只证明「能否复现门禁判决」。** ground truth 是 `gate.py`；评测不证明门禁本身正确（同源偏差），门禁本身的正确性靠变异自证、复验、修复与手册页码。评测集固定为 A–T 20 个门禁案例 + 20 个受控变体（U–AE 不进评测集）；`EVAL.md` 写清样本量、Wilson 区间、共同盲区与未作答，不排名、不补 0。
22. **当前模型评测主表已切到无泄漏 rules-v4。** `--redact-input` 去 title/description、去 constraints 的 note/provenance/gate 并递归去注释；`rules-v4` 补齐当前新板、构建绑定、IRQ/DMA、TIM/ADC 实例、AF 编号与 F103 重映射口径。`runs/20261219T040229Z-eval-noleak/` 的 **1,280 条四家**完整落盘（0 缺/0 多；无配额错误；34 条模型侧 error，46 条含 UNKNOWN 的未作答），`EVAL.md` 已由该 run 重新生成。旧 rules-v1 带泄漏主表与 rules-v3 320 条定向复核只作历史保留，不再当当前表，也不能与新表直接归因比较。模型侧未作答计入分母，已作答子集见新 `EVAL.md` §1.4。
23. **旧板证据链已补，但仍有边界。** 15 个同 sha 真实工程案例的 `old_device.board_pins` 已补全 100 脚；无 `--new` 时引脚判据优先用 `old_device.board_pins`。N/Z/AD 这类真改过旧板的案例改为 `project_modified`，不再冒充满快照；未改过的 project 案例仍是「声明摘要 + 文件内自摘要」，不是独立签名。旧的 Easyduino/KiCad provenance 已从 project 案例清掉，只保留在 B/AE（合成夹具引用 Blue Pill 子集）和 C/D（真实 KiCad 板）。
24. **复验/修复到文件与预构建产物层。** `recheck.py` 已按叶子路径给出字段级差异；`repair.py` 13 份计划 + 7 份 `human_eco` 覆盖 20/20 FAIL；改固件的 3 份计划会切换 ELF 与构建清单，但用的是仓库里重建好的产物，不现场调用编译器，也不上板。门禁判「不一致」，不判「该改固件还是改约束」。
25. **构建绑定不是密码学证明；三态 PASS 也不保证源码集合完整。** `gate` 只核对清单里列出的文件 SHA-256；源码列表为空或条目缺 `path`/`sha256` → PENDING，存在 `manifest.linker` 时也会核对。它拦住「换了 ELF/改了 `.ioc` 却忘更新清单」的旧洞，但清单可以只列 `.ioc` 与 linker 而漏掉 C 编译单元。**签核资格层另查源码集合**：命令/`compile_units` 的 C/汇编单元和固件配置必须在 `sources` 中，且 `project` 事实须由原始 `.enet` 逐字段重导出一致；否则不可签核。`build-full.json` 与 `source-snapshot/` 是给签核夹具补齐闭包的派生物，不改原 `build.json` 的历史含义。能同时改清单与摘要的人仍能伪造自述，SHA-256 不是供应链签名。
26. **现在有两块真实立创 EDA 工程；第二块没有完整 PASS。** 第一块是 EPOCH-20（rev1/rev2）；第二块是案例 AF 的 STM32F103C8T6 最小系统/扩展板（公开 GPL-3.0，允许复刻；真 `epro2 → epru → eprj3 → enet` 实导）。它的板级/晶振/引脚/约束侧时钟/Keil AXF 体积 PASS。SPL 引脚与 SetSysClockTo72 时钟已能解析，完整 Keil 源集与 ELF 已由 manifest 绑定；但上游 LED 示例只配置 GPIOC13，约束的 USB/I2C/TIM2/ADC 六目标没有固件声明，因此固件适配性 FAIL、总判决 FAIL。C/D 的真实 Blue Pill 是 KiCad 导入、CERN-OHL-P-2.0，是另一类证据，不能冒充第二块立创工程。

## 11. 依赖核查结论（实测，不是推断）

| 依赖 | 结论 |
| --- | --- |
| `dsh-embedded-kit` | DSH 插件存在（本机实测 0.2.1，提供 8 个工具）。本仓库不依赖它：`tools/clock_tree.py` 与 `tools/fw_size.py` 是自带的纯标准库实现并带测试，不装插件也能复现全部案例。 |
| 读嘉立创工程的方式 | 没有采用第三方插件，直接调用嘉立创 EDA 专业版客户端自带的 CLI 读工程、导出网表；`tools/eda_import.py` 的 KiCad 解析只作为保留样例，不是主路径。 |
| `dsh-model-router` | 0.1.1 可装但启用后打断子代理委派，且不提供 MiniMax 路由；已由 `tools/model_router.py` 取代。 |
| 立创 EDA 工程获取 | 客户端 v4.1.126 已安装并可用。云端工程不直接给本地文件夹：本仓库把云端记录流 `.epru` 还原成 `.eprj3`（`tools/epru2eprj3.py`），再由客户端导出网表逐字段对账。 |

## 12. 目录

```
tools/            确定性工具 + 路由 + 编排 + 验收 + 变异自证 + 复验对账 + 评测生成/报告 + 立创工程链路
devices/          器件常数（带来源与 verified 开关）+ 官方引脚数据/IRQ/DMA/AF 证据
hardware/         导入的真实开源硬件工程（含许可证与出处）
cases/            三十二个案例 + 自动生成的验收表、变异击杀表、复验对账表与修复复验表
signoff/          签核章程依赖的夹具、证据包、对抗预期/影子记录、空的授权名单与台账（本地审计，不是 PKI）
eval_cases/       评测集 40 个案例（A–T 薄封装 + 20 受控变体）+ MANIFEST（ground truth 由真实门禁生成）
EVAL.md           当前 rules-v4 无泄漏完整 1,280 条评测报告（四家主表/共同点/矩阵/错误分类/稳定性/消融）
plans/            双模型并行任务计划
runs/             带模型运行的可复现记录
examples/         最小 F407 固件源码（案例 B 的产物由它编出）
docs/             DSH 集成 / 本地构建 / 器件证据 / 并行子任务 / 格式实测 / 开发日志 / 全新会话测试
.dsh/skills/      项目自带 skill
```

## 13. 实现说明：DSH 协作

本仓库的方案、代码、测试与文档由作者与 **DSH（DeepSeek Harness）** 协作完成；作者对全部提交负责。

协作痕迹落在提交里：`.githooks/commit-msg` 会给每条提交补一行尾注——

```
Co-Authored-By: DSH <noreply@deepseek.com>
```

它是纯文本，不指向任何 GitHub 账号，所以**不会**出现在仓库侧栏的 Contributors 里（那栏只统计绑定了已验证邮箱的 User 账号）。
克隆后执行一次 `tools/install_hooks.ps1` 即可让钩子生效；不加 `core.hooksPath` 时，历史里的尾注照常可读。
