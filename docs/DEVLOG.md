# 开发日志

> 按日期倒序。只写**做成了什么、拿什么证明、还差什么**。

---

## 2026-12-24 · 外部盲测包（给未读实现的人，先封存预期再运行）

- 用户选择 B：准备外部盲测执行包。新 `signoff/blind_kit/external-blind-v1.zip` 是自包含离线包
  （850,869 B / 121 文件 / SHA-256 `41409c11282bf42583f2d458bc27719761821707749f50019adab37f9f3abca1`）：
  `START-HERE.md`、`CHARTER.md`（从章程删掉第 8 节作者自测结果以防锚定）、`blind_review.py`、
  可跑的 `fixture_only` 基线、真实 EPOCH-20 rev1/rev2 `.enet`/事实/源码闭包/ELF 和离线 runtime。
  明确不含 `signoff/adversarial`、REDTEAM、作者预期/结果或实现解释；包内 runtime 源码仍在，
  但审阅人只需读两页说明、改 JSON、跑命令，不读 `tools/`。`tools/blind_kit.py verify` 检查
  成员 SHA、路径、入口文件、无作者答案。
- 参与流程：`baseline` → `new-case`（复制并自动 rebase 输入相对路径）→ 把预测写进 `case.json` →
  `seal`（案例/预测 SHA 封存，不能看到结果后倒推；替换会留历史）→ `run`（验证封存后运行并写逐案
  实际/原因码/误拒/漏拦）→ `package`（回传 zip）。至少 5 案、≥3 个预期不可签核攻击、≥1 个预期可签核
  合法控制；不要求审阅人写代码或读实现，30–60 分钟。
- 新增 `blind_kit.py verify-submission`：把回传叠到全新解压包，先核 `SUBMISSION/SEALED/RESULTS` SHA
  与包版本，再逐案独立重跑并比对；篡改已测会失败。机械校验不等于证明审阅人独立；仍需负责人确认
  他此前未读实现并人工看案例质量。**外部盲测到现在只准备好执行包，尚未发生**；没有真实签字人。
- 新增 `tests/test_blind_kit.py` 6 条（包无泄露/确定性、离线 baseline、封存运行回传全流程、最小案例、
  封存后改预测拒跑、回传篡改检出），当前 **368 测试**；`verify.py` 第 3 段加 `blind_kit.py verify`。

### 还没发生的外部动作

用户把 zip 交给一位没读过实现的人；对方回传 submission；负责人跑 `verify-submission` 并人工复核。
在这些结果回来并确认之前，不改 `REDTEAM` 的 `human_blind=false`，也不宣称已有真实签字资格。

---

## 2026-12-23 · 检查通过 ≠ 可签核：独立资格层、覆盖矩阵、证据包、影子对抗、撤销登记

> 直接用户要求：把「检查通过」与「可放行」分开；先堵口径漏洞，按 P0–P4 全部落代码与证据，
> 先不新增第九条判据。事实边界先说清：**没有真实授权签字人，没有真实签核记录；作者自测不等于
> 外部人工盲测，P3 外部闸门仍未关闭。**

### 做了什么

- **P0 口径与独立层**：README §1 改为「三态检查结论」与独立「签核资格」两栏，删除 PASS「是否放行：是」。
  `gate.render` 首屏改为「检查结论（三态）：PASS」并明说只汇总已执行检查；默认不改三态/32 案期望。
  `tools/signoff.py` 只在 `gate --signoff` 时附加 `signoff` 字段：G 检查 PASS 但只验约束方案→
  `migration_not_established`、不可签核；签核模式退出码 FAIL=1/PENDING=2/**PASS 但不可签核=3**/
  可签核=0。`run_cases` 的验收表增加独立资格段，32 案 **0 可签核、6 检查 PASS 但不可签核**。
- **P1 章程与矩阵**：新增 `docs/SIGNOFF-CHARTER.md`：固定唯一意见（排除电气、PCB/DRC、实机、烧录、
  EMC、安全、最终放行）；批准约束合同是人的前置责任（自述 `evidence_level=self_asserted`，
  `approval_authenticated=false`）。换主控/挪引脚·网络/换晶振/只重编固件四行矩阵分别列观察事实、
  额外必需输入、八类强制检查与拒绝条件。缺变更类型、漏报事实、多出扩权字段、自称外部证明都拒；
  八类判据全部强制，没有自动「不适用」。
- **P2 证据包**：新增 `tools/evidence_pack.py`（build/verify/inspect）。`project` 事实必须可由原始
  `.enet` 经 `enet_facts` 重导出逐字段一致；包是仓库相对镜像，逐成员 SHA、规则逐文件 SHA、包 ID、
  语义结果摘要、复跑命令齐备；隔离目录用当前 checkout 规则复跑，任一朵/规则变/复跑不同都非零。
  新 `hardware/epoch20/firmware/build-full.json` + `source-snapshot/`（82 个快照文件、36 个编译单元、
  完整头文件闭包）只作签核夹具闭包，不改原 `build.json` 的历史含义。产出
  `signoff/evidence_packs/epoch20-rev2-fixture.zip`（约 747 KB，99 个镜像）。夹具明确 `fixture_only`；
  它沿用真实 rev1/rev2 `.enet` 与 EPOCH 源码/ELF，但批准记录是测试占位，不是真实合同。
- **P3 作者影子对抗（不是盲测）**：`tools/redteam.py`、`signoff/adversarial/expected.json` 先冻结预期
  再运行；1 个合法夹具控制（防一律拒签）、14 个攻击：缺 --new、扩权、缺批准/变更类型/证据、
  漏报变更、清单漏编译单元/固件配置、自述冒充外部、合成板、删新板引脚表、改 payload/删成员/
  加成员/改规则字节。最终 **14/14 命中、1/1 正例通过、误拒 0**。首次 13/14：只有删引脚表的检查
  结论预期 PENDING 实际 FAIL（gate 回退到约束 board_pins 并报网络冲突），安全结论仍不可签核；
  首跑保留 `signoff/REDTEAM.first-run.{md,json}` 并记录校准，没有抹掉失败。报告显式
  `human_blind=false`、外部人工盲测仍 pending。
- **P4 授权/撤销机制**：新增 `tools/signoff_ledger.py`，本地名单/记录/失效/撤销，默认
  `signoff/registry.json` 空名单、`ledger.jsonl` 空台账，工具不能自行授权。签发必须 active 授权人、
  完整复跑且非夹具；记录绑范围/意见/规则与门禁版本/规则摘要/包 SHA/输入摘要/责任人/失效条件。
  `verify --replay` 会重查归档 SHA、规则与复跑，旧记录变 invalid（不继承）；`impact` 按规则摘要/
  包/输入定位；`revoke-impact`（及单条假 PASS 撤销）要求授权撤销人并补一个存在的回归路径。
  这是本地审计登记，不是 PKI 签名；身份未认证。
- **测试**：新增 `test_signoff.py`、`test_evidence_pack.py`、`test_signoff_ledger.py`、`test_redteam.py`
  共 33 条；全量 **362 passed**（原 329 未回退）。`verify.py` 增加第 3/4 段：redteam、已提交包复跑、
  台账有效性。

### 拿什么证明 / 边界

- `python tools/verify.py --skip-models` 全绿；`python tools/evidence_pack.py verify
  signoff/evidence_packs/epoch20-rev2-fixture.zip --replay` 完整性/规则/复跑全过。
- `python tools/signoff.py --constraints signoff/fixtures/epoch20_rev2/constraints.json ... --brief`：
  PASS、可签核但仅夹具；`python tools/gate.py ... --signoff` 同例退出 0，G 退出 3。
- 没有做：真实授权人的授权/签字、外部不读实现者的盲测、外部人工复核误拒/复审工时、把夹具包说成
  产品证据、或宣告已有「签字人」资格。P3 外部环节与 P4 真实运行是人的组织流程，不是代码能证明的；
  在外部盲测完成前只称预检/第二双眼睛。

---

## 2026-12-21 · SPL 抽取收口 AF + N4 补 4 条变异 + 提交/推送

### 做了什么

- **N4 判据补 4 条变异**（`tools/mutate.py`）：约束 AF 编号写错（`pin-alt-wrong`）、C 表 AF 写错
  （`fw-c-af-wrong`）、`.ioc` SH 实例指向错外设（`ioc-sh-wrong`）、器件缺 `af_map` 应 PENDING
  （`af-map-missing`）。`mutate.py` 从 26/26 到 **30/30**，0 漏判 / 0 未隔离 / 0 语义偏差。
- **STM32F10x SPL 固件现在可读**（`tools/fw_pins.py`）：
  - `GPIO_InitStructure.GPIO_Pin = ...` + `GPIO_Init(GPIOx, &...)` → `GPIO_<Ppin>` 占位信号
    （案例 AF 的 LED 固件抽到 `GPIOC13 → GPIO_PC13`；多处 assignment/OR 组合/注释不会被误当配置）；
  - 新增显式 `constraints.firmware.clock_source`：读 `system_stm32f10x.c` 的 `SetSysClockTo72`
    与 `#define SYSCLK_FREQ_72MHz`，解得 M=1,N=9,P=1、SYSCLK 72MHz、PCLK1 36MHz、PCLK2 72MHz；
    `hse_hz` 在另一头文件，留空不猜；
  - `gate.check_firmware` 用该时钟做固件侧比对；没写 `clock_source` 时行为不变。
- **AF 的判决从 PENDING 变明确 FAIL**：上游 LED 固件只配置 GPIOC13，六个 `pins_mapping` 目标
  （USB_DM/DP、I2C1_SCL/SDA、TIM2_CH2、ADC1_IN0）没有在固件中声明 → 固件适配性 FAIL、总判决 FAIL；
  型号/来源/晶振/引脚/约束侧时钟/体积仍 PASS。`case.json`/constraints/测试/ACCEPTANCE 同步；
  没有为了 PASS 改约束目标或合成 C 表。
- **构建绑定落到 AF**：`hardware/piebbcsw/firmware/led-project/` 原样镜像 `Project.uvprojx` 列出的
  58 个文件（加 `Project.uvprojx`，共 59 条），`build.json` 逐项绑 SHA-256，并绑 `main.c`、`fw.axf`
  （上游 Keil 原件，不重编）。`constraints.build.manifest` 让 `check_build_binding` 通过；清单只证明
  原件未改，不证明可在本机重编或上板。
- `repair.py` 将 AF 归入 `human_eco`（要补固件并重编/或改设计目标，不是改声明）；FAIL 覆盖
  21/21（自动计划 13 + human_eco 8）。`run_cases.py`/`mutate.py`/`repair.py` 报告已重生成。
- 上一步的里程碑已提交并推送：`b96c4ac`（N4 重映射、第二真实工程、1,280 条无泄漏 EVAL）。
- **rules-v5 小样本归因（不转正）**：v4 题面的 `_compact_board` 只给旧板 mcu/crystals 和新板 pins，
  **漏了 new_mcu/new_crystals**，导致 K 的型号/晶振阶段被判 PENDING。v5 只给 v5 题面补两字段 +
  澄清 `board_net` 不比 signal 同名、new_board_pins 为现行表、change_kind 仅说明、verified=false 不使固件 PENDING；
  v1–v4 题面/规则冻结。17 new 板案 fields×2：v4 同键 86/136 → v5 91/136；K fields 0/12→3/12，
  stage 行 67/96→73/96（仍有 15 行不符+8 行未作答），5 条 MiniMax 空响应。**不足以转正**，全量主表仍 rules-v4。

### 拿什么证明

- `python -m pytest tests -q`：**329 passed**（新增 3 条 SPL 引脚/时钟测试）。
- `python tools/verify.py --skip-models`：**329 passed + 32/32 案例**。
- `python tools/mutate.py`：**30/30**；`python tools/repair.py --all`：自动 13/13 到 PASS、FAIL 覆盖 21/21。
- 直接用 `gate.run` 跑 AF：总判决 FAIL，固件适配性 FAIL（6 条缺失信号）；细节含
  `SPL 时钟声明来自 system_stm32f10x.c：SetSysClockTo72 M=1, N=9, SYSCLK=72000000 Hz` 和
  `PLL_N：固件 9 与约束一致`，`构建清单` 绑定通过。

### 还差什么 / 边界

- SPL 解析仍是模式级：只支持 `GPIO_Init` 的两段式 GPIO_Pin 赋值与 `SetSysClockTo72` 这一个
  标准时钟函数；不推导重映射、不还原外设信号，也不把 GPIO 占位 `GPIO_<Ppin>` 当 CAN/I2C 等外设信号。
- AF 仍然没有完整 PASS；要 PASS 必须让固件真的配置六个外设目标并重编 ELF，或由设计决定缩小迁移目标。
- 完整 Keil 清单不重跑编译（本地没有 ARMCC）；只绑了源文件与 ELF 的原样 SHA-256。

## 2026-12-19 · N4 收口：TIM/ADC 实例、AF 编号、F103 重映射；第二块真实立创工程

### 做了什么

- **`.ioc` 的共享信号按 `SH.*` 还原实例**（`tools/fw_pins.py`）：`PA8.Signal=S_TIM1_CH1`
  由 `SH.S_TIM1_CH1.0=TIM1_CH1,...` 还原为 `TIM1_CH1`；`PA1.Signal=ADCx_IN1` 还原为
  `ADC1_IN1`（可同时有 `ADC2_IN1`）。`pins` 保留 .ioc 原样，历史 rules-v1 prompt 的 SHA 不变；
  新 `signals` / `pin_signals` 才用于门禁匹配。多 ADC 实例共享同一脚不再误判「一脚两信号」冲突。
- **AF 编号进判据**：C 引脚表第三列读到 `pin_af`；`gate.check_firmware` 对数据手册 Table 9 核对，
  `check_pins` 也核对 constraints 的 `alt_function`。`devices/stm32f407*.json` 接上已有 AF 表；
  `extract_f407_af_map.py` 修了 PDF 文本层的 `TIM 2_CH1` / `TIM 5_CH1` 字间空格并重生成表（80 脚）。
- **F103 的 AFIO_MAPR 重映射有据可查**：新增 `devices/evidence/STM32F103C8Tx.afio-remap.json`
  （RM0008 Rev 21 p.185–186、Table 43–46；TIM1–4 选择器与逐脚映射）；`gate` 要求同一 TIM 的
  多个信号可由**同一个** TIMx_REMAP 选择器同时路由，C 的 `__HAL_AFIO_REMAP_TIMx_*` 宏若声明则
  还必须相容。F103C8 是 medium-density，ADC 外部触发重映射明确记为不适用，不编造。
- **别名和规范化**（`tools/pin_check.py`）：F103 的 `ADC12_INx` ↔ `ADC1_INx`/`ADC2_INx`、
  `TIM2_CH1_` → `TIM2_CH1`；F407 的 `PA0-WKUP` ↔ `PA0`（check_pins 的 board map 也归一）。
- **第二块真实立创 EDA 工程（案例 AF）**：公开、允许复刻、GPL-3.0 的
  `team_piebbcsw/new-project_2025-07-05_16-32-13`（STM32F103C8T6 最小系统板和扩展板）。
  客户端公开 API 取 `.epro2`（SHA-256 `3974ff2e…`）→ 包内 `.epru` → `epru2eprj3.py` 重建
  （自检 PASS，147 文档）→ 本机客户端导出原生网表 48 元件 / 213 引脚 / 51 网络
  （内容 sha256 `84dff7b1…`）→ `enet_facts.py` 输出板级事实：U1=STM32F103C8T6、48 脚、
  X1=8MHz、X2=32.768kHz。出处、许可证、失败的外部校验项与复现命令写在
  `hardware/piebbcsw/PROVENANCE.md`；原样网表和上游 LED 示例的 main.c + Keil AXF 一并入库。
- **案例 AF 的判决是 PENDING，不是 PASS**：型号/来源/晶振/引脚/约束侧 72MHz 时钟/Keil AXF 体积
  （3,932 B / 65,536 B）全 PASS；上游固件是 ST 标准外设库 SPL `GPIO_Init` 写法，当前 `fw_pins`
  抽不到引脚声明 → 固件适配性 PENDING。没有把 SPL 源码改写成合成 C 表来凑 PASS。
- **rules-v4 只为当前新门禁追加规则文本**：新增 rules-v4 appendix（AF 编号、`.ioc` SH 实例、
  F103 选择器），v1/v2/v3 文本与旧 prompt SHA 保持冻结；`tools/predict_ledger.py` 可显式选择。

### 拿什么证明

- `python -m pytest tests -q`：**325 passed**（N4 相关新增 10 条 + 第二真实工程 2 条；其余为既有）。
- `python tools/verify.py --skip-models`：**325 passed + 32/32 案例**，退出 0。
- 完整无泄漏评测：Kimi 充值后（`model_router.py --check --vendors kimi` 恢复 `kimi-k3.1-pro` PONG）
  在同一 run 补完 320 条，最终 **1,280 条（四家，0 缺/0 多）**、attempts 1,468、
  error 34（全部模型侧：空响应 24、超时 10；无配额）、未作答 46；
  `python tools/eval_report.py --run runs/20261219T040229Z-eval-noleak --out EVAL.md --copy-to-run`
  已重新生成当前主表，`EVAL.md` 不再报告旧 rules-v1 表。
- `python tools/eval_cases.py --check`：40/40 与当前门禁一致（40 案 ground truth 未因 N4 变化）。
- 新 `case_af_real_second_board` 的实际阶段：型号 PASS；来源 PASS；晶振 PASS；引脚 PASS；
  固件 PENDING；时钟 PASS；体积 PASS；总 PENDING（与 `case.json` 预期一致）。

### 还差什么 / 边界

- 第二块真实工程已经接入板级事实，但固件适配性尚未闭合：当前不解析 STM32F10x SPL
  `GPIO_Init` 的引脚声明，案例 AF 如实 PENDING。它不能写成「第二块真实工程全 PASS」。
- F103 AFIO 只编入并核对 TIM1–4 的映射；其它 AFIO 外设重映射（USART/SPI/I2C 等）仍不解析。
  `.ioc` 本身不存 AF 编号，AF 编号只在 F407 由数据手册 Table 9 查得；F103 无 AF0–15 概念。
- `extract_remap_evidence.py` 的 TIM 映射为按手册表格逐项转录的静态证据表（带页码/哈希），
  不是从 PDF 自动解析表格；改动需人工对页复核。
- 完整 `rules-v4 + --redact-input` 无泄漏跑 `runs/20261219T040229Z-eval-noleak/` 已收口：
  1,280 条；四家齐全；34 条模型侧未作答（24 空响应 + 10 超时）已如实保留，不补 0。
  两字段判决相符：DeepSeek 84/120、GLM 80/120、Kimi 95/120、MiniMax 83/120。
  旧 rules-v1 主表与 rules-v3 320 条复核只作为历史 run 保留，不能混进新主表。

---

## 2026-12-19 · 打磨：`.ioc` 的 DMA 声明也进入目标映射核对

### 做了什么

- `tools/fw_pins.py` 的 `.ioc` 解析器增加 `Dma.<request>.<n>.Instance` 与 `Dma.<request>.<n>.Channel`：
  F4 的 `DMAx_Streamn` + `DMA_CHANNEL_n`、F1 的 `DMAx_Channeln` 都转成与 C 固件相同的 DMA 记录；
  `Channel` 在 `Instance` 前后出现都能拼上。`Dma.Request0=...` 只作索引，不单独当作映射证据。
- 这样 N4 的“固件声明 → 目标器件 DMA 请求映射表”覆盖 `.ioc` 与 C 两种输入，不再有 `.ioc` DMA 行的空白。
  现有 EPOCH `.ioc` 没有 DMA 声明，所以不影响既有 31 个案例的判决。
- 新增 2 个 `.ioc` DMA 解析测试（F4 stream+channel、F1 channel），覆盖字段顺序与控制器/流/通道三元组。
- 三态补齐：`.ioc` 写了 `Dma.RequestN` 却没有 `Instance`、或 F4 stream 没有 `Channel`、或 F1 缺 channel 时，
  固件适配性转 PENDING（缺证据），不再当成「未声明」或「映射不符」；有明确 F1/F4 风格冲突的仍判 FAIL。
- 构建绑定也收紧：清单 `sources` 为空或条目缺 `path`/`sha256` → PENDING，不再静默跳过；
  B 最小固件把链接脚本放在 `manifest.linker`，现在 `check_build_binding` 也会核对它。

### 拿什么证明

- `python -m pytest tests/test_fw_pins.py tests/test_gate.py -q`：80 passed。
- `python tools/verify.py --skip-models`：**313 passed + 31/31 案例**，退出 0。

### 还差什么 / 边界

- `.ioc` 的 TIM/ADC 外设实例重映射、重映射后的 AF 编号仍未覆盖。
- 没有新增端到端 `.ioc` DMA 案例；解析路径目前由单元测试和 `check_irq_dma` 共用逻辑覆盖。

---

## 2026-12-18 · 第二轮审查：构建绑定、N4、来源/板级证据与题面去泄漏

### 做了什么

- **固件构建绑定（`tools/gate.py`）**：`check_firmware` 在给 ELF 时要求 `constraints.build.manifest`；
  清单由 `examples/f407_minimal/build.py --manifest` / `hardware/epoch20/firmware/build-src/build_epoch.py --manifest`
  生成，记录 ELF、固件文件、源码、链接脚本的 SHA-256 与构建命令。缺清单/摘要 → PENDING，摘要不一致 → FAIL。
  案例 B/S/P/X/AB、Q/M/Y、G/K 等接入清单；Q/M 的变体 ELF 与 H 的修复 ELF 已重建。
- **N4 中断/DMA（原先缺数据源）**：用 `tools/extract_irq_dma.py` 从项目已有的 RM0090 Rev 15 与
  RM0008 Rev 21 抽出向量表与 DMA 请求映射：F407 82 IRQ / 76 个请求，F103C8（medium-density）
  43 IRQ / 35 个请求，逐条带表号、页码、引文，落在 `devices/evidence/*.irq-dma.json`。
  固件侧抽 `.ioc` 的 `NVIC.*_IRQn` 与 C 的 `NVIC_EnableIRQ`/`HAL_NVIC_EnableIRQ`、`hdma_*.Instance`/`Init.Channel`；
  目标向量表/请求映射不符 → FAIL，证据缺失 → PENDING。新增案例 AE（F103 中断名/DMA 映射留在 F407 上）→ FAIL。
- **第二块真实板**：案例 C/D 的旧板事实换成真实开源 Blue Pill 的 KiCad 导入件（48 脚、8MHz、`_provenance.kind=kicad`，
  `design_sha256` 与 `hardware/easyduino/PROVENANCE.md` 一致）；D 增加 USB/CAN 四脚映射并用 DS5319 Table 5 的
  F103 引脚数据核对。F103C8 引脚能力装进 `devices/evidence/STM32F103C8Tx.pin-data.xml`（48 脚/155 条）。
  F407 的 AF 编号表扩展到 PA–PE 80 脚（DS8626 Table 9 p.62–66）。
- **旧板来源/题面证据清理**：15 个同 sha 真实工程案例的 `old_device.board_pins` 补全 100 脚；gate 在无 `--new`
  时优先读 `old_device.board_pins`。N/Z/AD 真改过旧板，改为 `project_modified` + `base_enet_sha256` + `modifications`
  并补 `_synthetic_note`；C/D 用 `kicad`；project 案例的旧 Easyduino/KiCad provenance 已清掉。
- **修复/复验**：`recheck.py` 增加约束叶子路径字段级差异；`repair.py` 计划从 6 扩到 13（覆盖 20 个 FAIL 案例中的
  13 个；另 7 个 human_eco），改固件的 L/H/M 计划会切换重建 ELF + 清单；`cases/RECHECK.md` 与 `cases/REPAIR.md` 重生成。
- **题面去泄漏与无泄漏复核**：`predict_ledger.visible_input` / prompt 加 `--redact-input`（去 title/description、
  constraints 的 note/provenance/gate 与注释字段），新增 `rules-v3`（追加当前新板语义、new_source、构建绑定、
  IRQ/DMA、来源类型）；清理了一批会泄漏预期判决的 note/description。独立 run
  `runs/20261218T073744Z-eval-noleak/`：40 案 × 4 家 × 两模式 × 1 次 = 320 条，无消融；当前门禁、当前 eval_cases。
  首次 40 条模型侧空响应（MiniMax 22、Kimi 18）用 `--retry-errors --max-tokens 6000` 重试后，最终还有 19 条
  （MiniMax 2、Kimi 17），已作答 300/320；字段/逐环节结果见 `EVAL.md` §10。
- **自证**：新增 2 条变异（构建清单 ELF 摘要、KiCad 来源摘要）和 N4/F103 引脚测试；`mutate.py` 26/26 击杀，
  `verify --skip-models`、`run_cases --check`、`eval_cases --check` 全绿。

### 拿什么证明

- `python -m pytest tests -q`：**311 passed**；`verify --skip-models`：311 passed + 31/31 案例。
- `python tools/mutate.py`：**26/26 击杀**（基线隔离，0 未隔离 / 0 漏判 / 0 语义偏差 / 0 变异失败）。
- `python tools/eval_cases.py --check`：40/40；`python tools/recheck.py --all`、`repair.py --all`：5 对 / 13 份全绿，
  FAIL 覆盖 20/20。
- 无泄漏 run 的逐条结果与报告见 `EVAL.md` §10（生成自 `--noleak-run`）；字段模式四家
  DeepSeek 27/40、GLM 25/40、Kimi 29/40、MiniMax 28/40；阶段模式四家 26/40、22/40、23/40、27/40。

### 还差什么 / 边界

- **无泄漏只跑 1 次重复、无消融**，不能替代主表的重复/消融；主表 1,280 条仍是旧题面/旧门禁。
- **N4 只到 IRQ 名与 DMA 请求映射**：`.ioc` 的 DMA 行、TIM/ADC 外设实例重映射、重映射后的 AF 编号未覆盖；
  F103 只有引脚能力表，没有 AF 编号表。
- **来源新鲜度仍非独立签名**：未改过的 project 案例的 `old_source` 摘要仍与旧板事实同处一个文件；
  `project_modified`/`kicad` 只是把改动和基线说清楚，不能防同时改文件与摘要。
- **构建绑定是清单一致性检查**，不是密码学证明；清单可以由构建脚本生成，但也能被手工改写。
- **第二块真实板是 KiCad Blue Pill**，不是第二个立创 EDA 工程；真实立创工程仍只有 EPOCH-20 rev1/rev2。
- **C/D 的时钟仍是 PENDING**；没有上板验证。

---

## 2026-12-18 · 回应审查：新板语义与自证口径修正

### 做了什么

- **修四个假 PASS 洞**（`tools/gate.py`）：
  1. `--new` 指向不存在/非 JSON/非 UTF-8 文件 → 新增「旧板→新板变化」PENDING 环节，总判决随之 PENDING；不再静默退回「没给新板」。
  2. 型号判据在给了 `--new` 时比**新板**主控（旧板只作迁移前事实）；订货码 `TR` 后缀与 `fw_pins.normalize_mcu` 同口径归一。新板缺主控 → PENDING，不退回旧板。
  3. 板载晶振在给了 `--new` 时取**新板**晶振；新板缺晶振记录 → PENDING。换晶振/换主控不再只看旧板。
  4. `new_source` 在 `--new` 时必填：缺整段 → PENDING，缺 `kind` → PENDING，类型/摘要不符 → FAIL；来源校验不再被 `if decl` 跳过。
- **固件适配性 PASS 摘要**不再在固件未声明 CAN 时写「CAN 配置均与约束一致」，改为「CAN 未比对」。
- **体积证据开关按 README 口径拆开**：`fw_size.py` 只用 `memory.capacity_verified`，不再用 `source.verified` 兜底——时钟手册常数核实了不代表容量可签 PASS；补一条反向测试。
- **`migrate.py` 接回新板**：新增 `--new`，把新板计入 `gate.run` 与给模型的输入；`run_gate` 描述从「三道校验」改成八道；补两个测试（`--new` 传参 + `--no-llm` CLI）。
- **`lceda_workflow` 模板**：给了新板时 `target_mcu_model` / `clock_requirements.hse_hz` / `board_pins` / `new_source` 取新板事实；`--constraints` 的器件匹配优先用 target 主控。
- **案例 B 改成真正的换主控夹具**：旧板取 Blue Pill 原理图导入件（F103C8T6 / 8MHz / 4 个判定脚），新板是合成的 F407VGT6 目标板事实，用 `--new` 跑；八道判据全 PASS。B 相关的 9 个评测变体也随之带新板，分发仍保持 10/20/10。
- **变异自证加基线隔离**：每条变异先跑原案例；目标环节基线已同判的计入「未隔离」、不算击杀，并把 4 条原本挂在 FAIL 基线案例 H 的变异移到 PASS 基线案例 G；新增 `new-source-missing`、`new-unreadable`、`new-board-crystal-8m`、`new-board-mcu-wrong` 四条。结果 24/24 击杀、0 未隔离。
- **`eval_report.py`**：§1.4 从「配额中断厂商」扩为「有未作答厂商」，模型侧未作答也给出已作答子集；无配额但有未作答时主表说明同步改写。`EVAL.md` 重生成。
- **测试/文档**：新增 15 个回归测试（293 项）；README/SKILL 收窄口径（B 改为 F103→F407 合成夹具并给 `--new`、J 是 2 未声明 + 2 个 board_net 过期、修复只改声明/配置不重编 ELF、评测题面带答案线索、原始追加日志 1,451 行/2,004 attempts 与最终 ledger 的差异）；SKILL 修正 `epru2eprj3` 链路与 half-offline 表述；`verify.py` / `agent_fanout.py` 的「双厂商 / 六道判据」旧文案同步；`agent_fanout` 的 `run_gate` 也支持 `new` 参数。

### 拿什么证明

- `python -m pytest tests -q`：**293 passed**；`python tools/verify.py --skip-models`：293 passed + 30/30 案例。
- `python tools/mutate.py`：**24/24 击杀**（基线全部 PASS，0 未隔离 / 0 漏判 / 0 语义偏差 / 0 变异失败）。
- `python tools/eval_cases.py --check`：40/40；`var_g_new_board_old_pins_missing` 的合成新板补带 G 的主控/晶振，避免额外引入两个 PENDING。
- `python tools/eval_report.py --run runs/20261214T154152Z-eval --rules2-run runs/20261217T084845Z-eval-rules2 --copy-to-run`：EVAL 重生成，新增 §1.4 已作答子集（MiniMax 两字段 100/113、逐环节 80/82；Kimi 逐环节 106/118）。
- 复验 `python tools/recheck.py --all`、修复 `python tools/repair.py --all` 仍为 5 对 / 6 份全绿。

### 还差什么 / 边界

- **评测题面泄漏未修**：`predict_ledger.visible_input` 仍原样带 `title/description` 与 constraints 的 `note`/`provenance`；本轮只在 README §10 第 22 条与 EVAL 口径里声明，未做无泄漏复核。
- **题面与旧 run 有 11 案差异**：案例 B 改成真正的 F103→F407 夹具（B 与 9 个 `var_b_*` 变体），另为保住 `var_g_new_board_old_pins_missing`「只验旧板缺引脚表」的意图给它的合成新板补了主控/晶振；这 11 案的当前题面与 2026-12-14/17 run 记录时不再逐字相同，其余 29 案未动。未重跑模型，EVAL 结论仍是旧题面的结果。
- **复验仍是文件级指纹**：`recheck.py` 只按角色比 SHA，未做字段级 diff；修复计划仍未标明「该改固件还是改约束」的判据。
- **旧板事实缺口仍在**：9 个纯导出案例的 `old_device.board_pins` 为空；23/30 个 constraints 的 provenance 仍指向旧 Easyduino/KiCad 数据；`old_source` 仍只比声明摘要与 `_provenance` 摘要。
- **范围未扩**：N4 中断/DMA/外设实例映射、第二块真实板、ELF 与 `.ioc`/源码的构建绑定、跨主控的完整端到端真实案例仍未做。

---

## 2026-12-17 · Kimi 补跑完成：四家完整 1,280 条评测 + rules-v2 小样本复核

### 做了什么

- **Kimi 补跑（同一 run 目录、同一 rules-v1 题面）**：完整证据 78 条（Step 1）→ 71 条恢复、7 条空响应；消融 80 条（Step 2）→ 74 条恢复、6 条空响应；6000 token 预算重试残余空响应（Step 3a/3b/3c，含 `var_b_ram_over` 补充）：完整证据再恢复 5 条、消融再恢复 6 条，最终只剩 **2 条模型侧空响应**（`case_b_clock`/`var_b_no_pins_mapping` 逐环节），无 HTTP 429/配额错误。`entries.jsonl` 是追加日志（1,451 行），`ledger.json` 去重后仍 1,280 条；总 attempts 从 1,769 降到 **1,491**（≤1,600）。旧配额状态保留在 `ea5cc6c`。
- **工具修正（无配额口径）**：`tools/eval_report.py` 修正无配额时仍写死「三家为主 / † / §1.4」等文案、非配额消融不适用误标、超预算归因、`meta.vendors` 子集与 `entries.jsonl` 追加重复的读取选择；补 7 个测试（`test_eval_report.py`）。
- **P7 rules-v2**：`tools/predict_ledger.py` 加 `--rules-profile rules-v1|rules-v2`（默认 rules-v1 与旧 `RULES` 逐字节相同、prompt SHA 逐案复现；rules-v2 只在末尾追加「采样点容差 2.5 个百分点」与「verified 语义」两条澄清）；`eval_report.py` 加 `--rules2-run`，主 `EVAL.md` 末尾生成 §8（独立 run、不并入主表）；补 8 + 4 个测试，共 **278 项**（原 259）。
- **P7 小样本**：独立 run `runs/20261217T084845Z-eval-rules2/`，8 案 × 4 家 × 3 次 × 两字段 = 96 条（1 条 Kimi 空响应，attempts 113），与主 run 同 8 案 fields/none 对齐比较。
- **重生成与同步**：`EVAL.md` / `runs/20261214T154152Z-eval/EVAL.md` 由脚本重生成（含 §8）；README §6/§7.3、SKILL、DEVLOG 与本地 PLAN/AGENTS/视频脚本同步。

### 结果

- **主评测（四家完整，n=120/家/模式）**：
  - 两字段判决相符：DeepSeek **91/120（75.8%）**、GLM **99/120（82.5%）**、Kimi **107/120（89.2%，82.3–93.6）**、MiniMax **100/120（83.3%，7 未答）**。
  - 逐环节合成总判决：DeepSeek **99/120（82.5%）**、GLM **89/120（74.2%）**、Kimi **106/120（88.3%，2 未答）**、MiniMax **80/120（66.7%，38 未答）**；Kimi stage 行 807/960（84.1%）。
  - 失败 39 条 = MiniMax 37（完整 31 + 消融 6，空响应）+ Kimi 2（完整逐环节空响应）；配额/服务不可用 0；未作答/超时（模型侧）57 条（含 18 条 MiniMax 答非所问）；总 attempts 1,491。
  - 过度自信只有 GLM 3 次（全在 `case_d_fit`，PENDING→PASS 3/3）；保守（PASS→PENDING）两字段 DS 19 / GLM 12 / Kimi 13 / MM 13，逐环节 21 / 25 / 12 / 2。
- **共同点（4 家 × 3 次 = 12 次/案）**：全对 24/40；共同盲区 1（`var_g_sample_target_57_5`：PASS→FAIL×9 / PASS→PENDING×3，0/12）；分裂 15（多数对 9 / 多数错 5 / 各半 1）；含未作答 0。该盲区归因是题面规则缺口（容差与 `verified` 语义未写），不是模型能力结论。
- **消融（20 门禁 × repeat 1–2，每臂 n=40）**：DeepSeek 两字段 31→26（-12.5pp）、合成 36→28（-20.0pp）、stage 行 275→213（-19.4pp）；GLM 36→36（0.0pp）、31→28（-7.5pp）、234→220（-4.4pp）；Kimi 38→30（-20.0pp）、38→30（-20.0pp）、283→232（-15.9pp）；MiniMax 36→29（-17.5pp）、32→25（-17.5pp）、235→188（-14.7pp）。12 格中 11 降 1 平。
- **P7 rules-v2 小样本（96 条，独立 run，不并入主 1,280）**：8 案合计判决相符 v1 55/96 → v2 **67/96**（+12）；`var_g_sample_target_57_5` 0/12 → **9/12**（三家 6/9 达标、Kimi 3/3 PASS）；`var_q_sample_target_75`、`case_l_sample_point` 仍 12/12 全 FAIL；`var_q_sample_target_88` 6/12 → 6/12（无改善）；`case_d_fit` 过度自信 3 → 3（GLM 仍在）；B/G/S 保守误判 5/4/9 → 7/3/6（合计 18 → 16）。结论：**主盲区基本闭合，但 `verified` 语义与 88/边界已读仍不完整；不自动把 rules-v2 转正**，是否全量重跑另议（PLAN §21.5 P7b）。

### 拿什么证明

- `python tools/eval_report.py --run runs/20261214T154152Z-eval --rules2-run runs/20261217T084845Z-eval-rules2 --copy-to-run`：`EVAL.md` 与 run 副本同哈希；1,280 条、失败 39、attempts 1,491；无 `†`/`不适用（配额）`/`去 Kimi 三家`/`162/240`/`1,769`；§8 四家 /12 + 关键检查由数据计算。
- `runs/20261214T154152Z-eval/`：`ledger.json`（1,280 唯一键、0 重复、0 配额错误、`meta.vendors` 四家、`rules_profile=rules-v1`）、`entries.jsonl`（追加日志）、`llm/`（补跑请求/响应/用量/耗时/prompt SHA 落盘）、`EVAL.md`；全 1,280 条 `prompt_sha256` 与 rules-v1 复算逐条一致。
- `runs/20261217T084845Z-eval-rules2/`：96 条、`rules_profile=rules-v2`、1 条 Kimi 空响应、attempts 113；`LEDGER.md`/`ledger.json`/`llm/` 齐全。
- `python -m pytest tests -q`：**278 passed**；`python tools/verify.py --skip-models`：278 passed + 30/30；`python tools/eval_cases.py --check`：40/40；`git status --short` 核对提交范围。

### 还差什么 / 边界

- **P7b 未做**：rules-v2 是否设为默认并全量重跑 1,280 条，需用户确认；主表仍 rules-v1，§8 不与主表混算。
- **Kimi 残余**：2 条逐环节空响应（`case_b_clock` r3、`var_b_no_pins_mapping` r2）已按 6000 token 重试一次仍空，照实记模型侧未作答，不补答、不换题。
- **MiniMax 37 条空响应未重试**：仍按未作答；B/S 长题面 4096/8192 均空（见 2026-12-14 记录）。
- **历史不篡改**：2026-12-15 条目保留当时 Kimi 配额中断、162/240、1,769 的事实；`ea5cc6c` 可恢复旧状态；`entries.jsonl` 行数不是 1,280，去重后的 `ledger.json` 才是。
- **其他未做**：第二块真实立创工程、豆包实测、N4 中断/DMA、演示视频 v7 录制/上传；表单待填。

---

## 2026-12-15 · 30 案例 / 259 测试 / 1,280 次模型评测：把「多测」落成一本可复现的账

### 做了什么

- **门禁案例 20 → 30（U–AD）**：声明网络写错（U）、旧板来源类型（V）、新板快照过期（W）、
  RAM 超限（X）、采样点刚出容差（Y）、只有 RTC 晶振（Z）、新板来源类型（AA）、Flash 超 1 字节（AB）、
  只补 2/4 声明（AC）、`mcu.hse_hz` 退路（AD）。来源自动统计六类：立创EDA导出 9 / rev2 实导 2 /
  派生新板 2 / 含合成改动 9 / 无旧板 1 / 合成夹具 7（合计 30；真实导出及派生 22）。
- **测试 160 → 259（+99）**：覆盖 U/V/W/AA/AD/Z/X/AB/Y/APB1/NOBITS/CAN 采样点/模板多晶振/重试/
  并发/续跑/消融/Wilson/六张报表等。`verify --skip-models` = 259 passed + 30/30。
- **自证扩展**：变异 15 → **20/20**；复验 3 → **5 对**（+Y→Q、AC→K，均只有 constraints 变）；
  修复 4 → **6 份**（+sample-target、board-net）；修不了的仍进 human_eco（C/F）。
- **评测工具**：`eval_cases.py` 生成 40 案（A–T 20 门禁薄封装 + 20 受控变体；真实判决由 `gate.run`
  计算；PASS 10 / FAIL 20 / PENDING 10；`--check` 可复核）；`predict_ledger.py` 加
  `--cases-dir / --repeat / --concurrency / --vendor-concurrency / --ablation / --run-dir 续跑 /
  --retry-errors / --mode both / --timeout / --retry-backoff`；`eval_report.py` 从 ledger 生成
  `EVAL.md` 六张表 + 附录（带 Wilson CI、共同点、矩阵、错误分类、稳定性、消融、失败/条目核对）。
- **工具修正**：`fw_size` 新增 `memory_budget.ram_bytes.capacity` 覆盖（与 Flash 对称，X/ram-over 依赖）；
  `RunRecorder` 并发安全与续跑序号接续；`predict_ledger` 续跑默认跳过 error（`--retry-errors` 才重试）。
- **跑批**：完整证据 40×4×3×2 = 960；消融 no-evidence 20 门禁×4 家×2 模式×2 次重复 = 320；同一 run 目录，
  先跑 20 门禁×4 家×3 次两字段验证管线，再续跑全量，共 **1,280 条**（`runs/20261214T154152Z-eval/`）。

### 结果

- 门禁 30/30；来源六类 9/2/2/9/1/7；`eval_cases --check` 40/40；变异 20/20；复验 5/5；修复 6/6。
- 评测主表（完整证据，n=120/家/模式）：
  - 两字段判决相符：DeepSeek **91/120（75.8%）**、GLM **99/120（82.5%）**、MiniMax **100/120（83.3%，7 未答）**、Kimi† 76/120（已作答 76/85 = 89.4%）。
  - 逐环节合成总判决：DeepSeek **99/120（82.5%）**、GLM **89/120（74.2%）**、MiniMax **80/120（66.7%，38 未答）**、Kimi† 72/120（已作答 72/77 = 93.5%）。
  - 过度自信：两字段仅 **GLM 3 次**（全在 `case_d_fit`，PENDING→PASS，3/3）；逐环节 0。保守（PASS→PENDING）集中在 B/G/S 等 PASS 案例，常见根因是误读 `memory_budget.verified` / `clock_requirements.verified`。
- **共同点**：四家口径全对 16/40、共同盲区 0、分裂 23、含未作答 1（`var_g_sample_target_57_5`，Kimi 配额缺口）；
  去 Kimi 三家（DeepSeek/GLM/MiniMax）全对 24/40、**共同盲区 1**（`var_g_sample_target_57_5`：9/9 全错，PASS→FAIL×6 / PASS→PENDING×3）、分裂 15。
  该盲区是**题面规则缺口**：门禁容差 2.5 个百分点（57.14 对 57.5 差 0.36 → PASS），但 `RULES` 没写容差；应改题面再测，不改门禁。
- **消融**（20 门禁、repeat 1–2、每臂 n=40）：DeepSeek 两字段 31→26（-12.5pp）、合成 36→28（-20.0pp）、stage 行 275→213（-19.4pp）；
  MiniMax 36→29（-17.5pp）、32→25（-17.5pp）、235→188（-14.7pp）；GLM 36→36、31→28、234→220；Kimi 不适用（配额）。
  9 个适用格 8 降 1 平——证据（ELF 段表 + 引脚能力）对逐环节/对 DeepSeek、MiniMax 明显有用。
- **服务端与未作答**：失败 195 条 = 配额/服务不可用 149（Kimi 完整 69 + 消融 80，HTTP 429 `exceeded_current_quota_error`，
  账户余额不足）+ 模型侧空响应 46（MiniMax 37、Kimi 9）；另有 18 条 MiniMax 逐环节返回两字段 JSON/缺字段，按未作答。
  Kimi 完整 240 条中 162 条有效、消融 0/80 → 标 `†` / 不适用；总 attempts 1,769（429 每条 3 次尝试，超过 1,600 如实记录）。

### 拿什么证明

- `python tools/run_cases.py`：30/30；`python tools/verify.py --skip-models`：259 passed + 30 案例全过。
- `python tools/mutate.py` 20/20；`python tools/recheck.py --all` 5/5；`python tools/repair.py --all` 6/6；`python tools/eval_cases.py --check` 40/40。
- `runs/20261214T154152Z-eval/`：`ledger.json`（1,280 条）、`entries.jsonl`、`llm/` 请求/响应/用量/耗时/prompt SHA、`EVAL.md`；
  根目录 `EVAL.md` 由 `tools/eval_report.py` 生成，数字不手改。
- `README.md` §5/§6/§7.3、`AGENTS.md`、`.dsh/skills/.../SKILL.md`、`PLAN.local.md` §16/§20、`VIDEO-SCRIPT.local.md` 第 11 段已同步。

### 还差什么 / 边界

- **Kimi 配额**：账户余额不足导致 149 条配额 429（完整 69 + 消融 80）；本轮无法充值/重试，Kimi 只作已作答子集参考；充值后可 `--retry-errors --vendors kimi` 续跑，未补 0、未换题。
- **落盘边界**：`llm/` 1,329 条为 HTTP 200 往返（含空响应/重试）；Kimi 149 条配额 429 的 3 次尝试记在 `entry.error / attempt_errors / attempts`（无模型响应体可落盘），1,280 条台账齐全。
- **8 环节覆盖**：PLAN §19.3 的「每环节 ≥5 FAIL 与 ≥5 PENDING」未全达（40 例结构性上限；MANIFEST §2.4 已列缺口）；判决分布 10/20/10 达标，8 个环节都有 PENDING 形状。
- **题面缺口**：采样点容差 2.5 未写进 `RULES`，导致 `var_g_sample_target_57_5` 成为三家共同盲区；应改题面规则重测（不改门禁），本轮未混入主结果。
- **同源偏差**：评测只证明模型能否复现门禁判决，不证明门禁本身正确。
- **未做**：第二块真实工程（合成夹具仍 7 个）、豆包、变体转正、N4 中断/DMA；视频第 11 段已换新表但仍待录制/上传。

---

## 2026-12-14 · lceda_workflow：从 .eprj3 一条命令到判决（附三个复导坑）

### 做了什么

- 新增 `tools/lceda_workflow.py`：`lceda-pro open → netlist_check export → enet_facts → [gate]`，
  一条命令把真实的立创 EDA 工程变成门禁输入；产物有 `old.enet`、`old_device.json`（含 `board_pins` 全表）、
  `constraints.template.json`，给了 `--new-project` 时另有 `new.enet` / `new_board.json`。
  带导出重试、绝对路径解析、按订货码自动匹配 `devices/`。
- 快照哈希改为**网表内容哈希**（`enet_facts.content_sha256`，剔除 `projectId`）：
  同一份网表换路径重导，id 不变。26 个文件里的旧原始字节哈希（`e37093a4…` / `66ff64ef…`）
  更新为内容哈希（`1445cab71c64be00…` / `819f792a16d0d9a4…`）；案例 T 的旧快照摘要故意保持过期。
- 案例 A 改挂真实工程：旧板 = EPOCH-20 导出（STM32F407VET6TR），目标故意写成同系列 1 MB 的
  STM32F407VGT6（订货码错配）。来源分布：立创EDA导出 8 + rev2 实导 2 + 派生新板 1 +
  含合成改动 3 + 无旧板 1 + 合成夹具 5。
- 测试 +4（`content_sha256`、workflow 3 项）：160 项。

### 实测（2026-12-14，本机真跑）

- EPOCH-20 + rev2 → 案例 K 的约束：**8 项 PASS，退出码 0**；案例 J 的约束：**2 项 FAIL，退出码 1**；
  未填模板：**PENDING，退出码 2**。
- 重导的 `old.enet` 与 `netlist-local.enet`：`netlist_check compare --strict` → 177/713/168、
  结构 0 / 文本 0；字节只差 `projectId`（工程位置派生）。
- 三个坑：① 相对路径传给客户端 → 拿不到页面（必须绝对路径）；② 工程异步加载，约 17–20 s 后才能导出；
  ③ `projectId` 让原始字节哈希不稳定 → 快照哈希改内容哈希。已写进 `docs/FORMAT-NOTES.md`。

### 拿什么证明

- 实测产物在 `demo.local/work/live-k`、`live-j`、`tpl`（本地，不入库；`runs/work/` 已加入 `.gitignore`）。
- `python tools/verify.py --skip-models`：160 项测试 + 20 案例全过（`run_cases` 20/20）。
- README §9.4 写了完整命令与产物；SKILL.md 的链路块同步成一条命令。

### 还差什么

- 合成夹具仍有 5 个（B/C/D/P/S）：B/C/D 需要第二块真实立创工程（F103 旧板）才能换；P/S 是 B 的派生。
- 目前只在 EPOCH-20 一块真实工程上跑通；第二块真实工程待用户提供或从立创云端取。

---

## 2026-12-14 · 门禁案例 13 → 20：补齐八道判据的 FAIL 路径与边界

### 做了什么

新增 7 个验收案例（N–T），`cases/` 从 13 个到 20 个；`run_cases.py` 逐案比对预期，20/20 一致。

| 新案例 | 输入 | 预期 | 补的缺口 |
|---|---|---|---|
| N 多颗晶振 | 同 G；`old_device.crystals` 外加一颗 12MHz（合成） | PENDING | 板载晶振「多颗 → 说不准」 |
| O 没给旧板 | 不提供 `old_device` | PENDING | 缺旧板时型号/来源/晶振都 PENDING；不再签迁移结论 |
| P 时钟越界 | B 的 F407 + 8MHz 平台，PLL_N 336→360 → SYSCLK 180MHz；固件仍 168MHz | FAIL | 时钟判据此前没有 FAIL 案例 |
| Q 采样点边界 | 真实 `1.ioc` 改两行（CAN1 BS1/BS2 3/3 → 5/1），采样点 85.71%，目标 87.5%±2.5 | PASS | 修复 L 的结果第一次成为边界正例（容差内不拦） |
| R 引脚能力 | G 的约束追加 CAN2_RX → PB9（旧板未连线；官方数据不支持该复用） | FAIL | 引脚「能力不支持」分支（区别于被占用） |
| S 体积等号边界 | B 上把 Flash 容量设为真实 ELF 已用 448 B（余量 0） | PASS | 已用 == 容量不拦（`>` 才超） |
| T 旧板快照不一致 | 约束 `old_source.enet_sha256` 指向上一版导出快照（合成） | FAIL | 旧板事实来源判据此前没有 FAIL 案例 |

新增后覆盖面：**八道判据每一条都有至少一个 FAIL 案例**（型号 A、来源 T、晶振 M、变化 I/J、引脚 F/J/R、固件 H/L/P、时钟 P、体积 C）；PENDING 覆盖到多颗晶振、缺旧板、缺映射、缺 HSE 等形状。

### 拿什么证明

- `python tools/run_cases.py`：20/20 与 `case.json` 的预期一致（`cases/ACCEPTANCE.md` 重新生成）。
- `python tools/verify.py --skip-models`：156 项测试 + 20 案例全过。
- 验收表新增「板级事实来源」列（`tools/run_cases.py` 从 `_provenance` 自动判定，不手写）：立创EDA导出 7、立创EDA导出 + rev2 实导 2、立创EDA导出 + 派生新板 1、立创EDA导出（含合成改动）3、无旧板 1、合成夹具 6。
- 新案例的约束/固件/网表均为可复现输入；合成件（N/P/S/T 与 R 的映射提议）在 `case.json` 里写明。

### 还差什么

- 模型台账仍是扩样前 13 案例的旧数据（52 次 + 275 项）；评测扩展按本地 PLAN §十九执行（40 案例、每家 3 次、两模式、消融）。
- 视频第 11 段的模型表与 README §7 的旧表，等重跑后替换。

---

## 2026-12-14 · 逐环节台账：把「总结」和「判据」分开

### 做了什么

- 台账加 `--mode stages`：只问 8 个环节，**总判决由工具按 `gate.py` 的规则合成**，不采信模型的总判决。
- 题面补了两样门禁本来就有、之前没给模型的证据：ELF 段表与 ST 官方引脚能力（否则「体积」「复用」对模型不可知）。
- 三家 × 13 案例：DeepSeek、GLM、Kimi。MiniMax 不做逐环节——8 环节题面下 3000 / 8192 token 都只出思考，已有记录。

### 结果（`runs/20261214T045237Z-predict-ledger-stages/`）

- 环节 275 项：相符 248、不符 27、未作答 0、过度自信 0；合成总判决 35 相符 / 3 不符 / 1 未作答。
- DeepSeek 90/94、总判决 12/13；GLM 71/94、11/13；Kimi 87/87、12/13（B 超时）。
- **GLM 在两字段台账里的「过度自信」在逐环节里其实是 PENDING**：案例 D 它每个环节都判得对，
  写成总判决时却输出了 PASS。错在总结，不在判据；工具合成后这次过度自信消失。
- GLM 的 23 处环节错集中在两类：型号 FAIL 后其余环节没标 SKIPPED（案例 A 只有 1/7 相符）；
  把 `memory_budget.verified` / `clock_requirements.verified` 当成「器件未核实」。
- DeepSeek 的 4 处错：G 的时钟判 PENDING（同上的字段误读）、E/F 的 SKIPPED 传递。
- Kimi 答出的 87 个环节全对；唯一没答的 B 是超时——它把 4000 token 用于思考。

### 拿什么证明

- `runs/20261214T045237Z-predict-ledger-stages/`：39 条记录，含请求/响应全文与用量。
- `python tools/verify.py --skip-models`：153 项测试 + 13 案例一致。

### 还差什么

- MiniMax 没做逐环节（预算问题已记录）；Kimi 一次超时，说明 4000 token 仍不宽裕。
- 「SKIPPED 传递」这类规则跟随错误，说明题面里的规则还可以写得更硬。

---

## 2026-12-14 · 四家厂商台账：第一次抓到「过度自信」

### 做了什么

- 接入 GLM（`glm-4-plus`）与 Kimi（`kimi-k3.1-pro`），跑 13 案例 × 4 家 = 52 次预测。
- 模型名和参数是实测出来的：Moonshot 的 `/v1/models` 只给 `kimi-k3 / k3.1-pro / k2.6 / k2.7-code`
  （`kimi-latest` 是 404）；Kimi 只接受 `temperature=1`；GLM 的 4.6 / 5 是思考档（64 token 只出 "P"），
  `glm-4-plus` 才是非思考档。
- Kimi 是思考型：台账预算写到 4000 token（厂商配置的 `max_tokens`），1200 只够思考、没有正文。

### 结果（`runs/20261214T043345Z-predict-ledger/`）

| 厂商 | 相符 | 不符 | 过度自信 | 未作答 |
|---|---|---|---|---|
| DeepSeek | 9 | 4 | 0 | 0 |
| GLM | 12 | 0 | **1** | 0 |
| Kimi | 11 | 1 | 0 | 1 |
| MiniMax | 9 | 0 | 0 | 4 |

- **GLM 在案例 D 上判 PASS，门禁是 PENDING**（型号没按手册核实）——台账第一次出现「过度自信」。
  这正是这套比对存在的理由：模型会替你把「说不准」说成「放行」。
- DeepSeek 的 4 处、Kimi 的 1 处都是低估；MiniMax 的 4 处是空响应；Kimi 另有 1 次超时。

### 拿什么证明

- `python tools/model_router.py --check`：四家全通（Kimi 用 64 token 的 PONG 探活）。
- `runs/20261214T043345Z-predict-ledger/`：52 条记录，含请求/响应全文、用量、耗时、prompt SHA-256。

### 还差什么

- 豆包暂不做（用户决定）；GLM 只用了非思考档，思考档没测。
- Kimi 在长输入上仍会 4000 token 才收敛，成本与延迟明显高于 GLM。

---

## 2026-12-14 · 厂商表可配置：新增厂商不再改代码

### 做了什么

- `model_router` 从「两家写死在代码里」改成「厂商表 + 本地配置」：
  内置 deepseek / minimax，其余放 `~/.dsh/providers.local.json`（不进 git），
  字段是 `protocol / endpoint / key_env / model`；`--list` 看已配置，`--check` 逐个探活，
  `--vendor` 按厂商名调用；`load_api_key` 改成按密钥名取值，不再和厂商名绑死。
- 预测台账支持 `--vendors`，默认仍是两家；台账里的 `vendor` 字段改用厂商名（此前是角色名）。
- 用户确认放开厂商名单，铁律 3 改为「清单以 PLAN §十八 为准，新增厂商先实测」。

### 拿什么证明

- `python -m pytest tests -q`：147 项通过（新增 4 项多厂商测试：本地配置合并、覆盖、按厂商调用、缺字段报错）。
- `python tools/model_router.py --list`：列出 5 家（deepseek / minimax 已实测，glm / kimi / doubao 待填密钥）。
- `python tools/model_router.py --check --vendors glm,kimi,doubao`：三家各自报缺哪个密钥 / 字段，不假装通过。

### 还差什么

- glm / kimi / doubao 的密钥与模型名还没填；`--check` 通过前不写进 README 与提交表单。
- doubao 的模型字段要填方舟的 endpoint ID，不是模型名。

---

## 2026-12-14 · 修复复验：从「只改声明」走到「改工程本身」

### 做了什么

- **`tools/repair.py`。** 修复计划在临时副本上改真实产物（固件 `.ioc` / 约束文件），
  再跑同一套 `gate.py`；输出判决变化 + 逐行 diff（固件）/ 逐字段 diff（约束）。
  修不了的进 `human_eco`，不硬凑「修好了」。
- 四份计划：L（采样点 BS1/BS2 3/3 → 5/1）、H（CAN 预分频 6 → 12，含 `.ioc` 里声明的波特率）、
  M（HSE/PLLM 8 → 25，声明同步）、J（补 CAN2 两条声明 + 改 CAN1 两条 `board_net`）。
- `human_eco`：C（94 KB 放进 64 KB 预算，要改代码或换片）、F（PB8 被 I2C1_SCL 占用，要改板或换脚）。

### 拿什么证明

- `python tools/repair.py --all`：4/4 到达 PASS，`cases/REPAIR.md` 里每项都有 diff。
- `python tools/verify.py --skip-models`：143 项测试（新增 8 项）+ 13 案例一致。

### 还差什么

- 修复计划是代码不是魔法：新一类缺陷要么加一条计划，要么进 `human_eco`。
- 只改副本，不改仓库里的真实工程；真实工程上的修复仍要人执行。
- 物理/电气纵深（仿真、降额、间隙爬电）没补：那是另一个产品，不在本轮硬塞。

---

## 2026-12-14 · 用 MiniMax 复测预测台账：错误方向都是低估

### 做了什么

- 对 DeepSeek 判错的 4 个案例（B / G / K / C），用 MiniMax 各重试 3 次（同一 prompt、`max_tokens=1200`）。
- 再用「只判总判决」的短题面测 B / G（PASS）与 C（FAIL）。
- 给 C 补上 ELF 段表、给引脚补上 ST 官方能力表，看信息缺口能不能修正结论。
- 用逐环节题面问 DeepSeek（关思考）case G，定位它错在哪一环。

### 结果

- **MiniMax 重试**：C、K、E 在第 2 次起答对（C=FAIL、K=PASS、E=PENDING）；B、G 3 次全空
  （思考吃满 1200 token，没有正文）。
- **MiniMax 短题面**：B 三次都答 PENDING；G 两次 PENDING、一次空——与 DeepSeek 同向（低估 PASS）。
- **C 补 ELF 段表后**：DeepSeek 与 MiniMax 都答 FAIL（正确）。C 是信息缺口，不是判据误读。
- **case G 逐环节**：DeepSeek 8 个环节全判 PASS，总判决却写 PENDING——聚合/保守偏差，
  不是缺证据。
- 两家在 PASS 案例上最容易耗尽思考预算或低估；**没有任何一次把 FAIL / PENDING 说成 PASS**。

### 拿什么证明

- 上面每个数字都来自 2026-12-14 的临时复测（`model_router.ask` + 台账同一 prompt，未落盘）；
  台账本身仍以 `runs/20261213T152721Z-predict-ledger/` 为准，4 条「不符」的归因按本节修正。
- 首轮「B/K 把容量未核实误当 PENDING」的判断是错的，本节更正：B/G/K 是聚合偏差。

### 还差什么

- 台账的题面把「总判决」与「逐环节」分开问；要测聚合能力，应只问逐环节、由工具按规则合成
  总判决，避免把聚合错误算成判据错误。
- MiniMax 在需要「全部通过」才能下结论的案例上仍会耗尽思考预算；重试只能补回一部分。

---

## 2026-12-13 · 板载晶振：变异测试抓到的第一个真窟窿

### 做了什么

- **变异自证（`tools/mutate.py`）。** 15 条已知缺陷注入案例输入，逐条看门禁抓不抓得到。
  首跑 13/15：存活的两条都指向晶振——`old_device.crystals` 只有 `enet_facts.py` 在产出，
  `gate.py` / `clock_tree.py` / `fw_pins.py` 都不读它。
- **新增第八道判据「板载晶振」。** 板级事实里的晶振（`crystals`，退路 `mcu.hse_hz`）与
  约束里的 HSE 比对；多颗 MHz 级晶振或没有记录 → PENDING，不猜哪颗接在 OSC_IN 上。
  这是两份事实的比对，不需要手册页码。
- **C 固件的 HSE 也认。** `fw_pins.py` 现在读 `#define HSE_VALUE`（真实固件常写在
  `stm32f4xx_hal_conf.h`）；`.ioc` 路径不变。
- **案例 M**：约束与固件一致地按 8 MHz 设计（固件是 `1.ioc` 的两行改动，合成缺陷件），
  板载 X1 是 25 MHz → 只有「板载晶振」FAIL，其余七道 PASS。
- **案例 L**：同一块真板、同一份真固件，约束把 CAN 采样点目标写成 87.5%±2.5 →
  「固件适配性」FAIL（固件 57.14%），时钟环节同时给出同分频可实现的 85.71%。
  EPOCH-20 上唯一的野生发现第一次变成判决。
- **复验对账（`tools/recheck.py`）。** 按角色比对输入指纹，再各跑一次门禁：先证明
  只有 `constraints.json` 变了，再列出逐环节判决变化。内置三对 H→G、J→K、L→G。
- **预测台账（`tools/predict_ledger.py`）。** 模型看输入与规则，先猜总判决与决定它的环节，
  再由门禁核对；预测不进 verdict。8 环节全问的版本在 MiniMax 上不可用：3000 与 8192 token
  预算下都只输出思考、没有正文；改成两字段后两家都能答。

### 拿什么证明

- `python tools/mutate.py`：15/15 击杀，exit 0（修复前 13/15，两条存活记在当时的 `cases/MUTATION.md`）。
- `python tools/verify.py --skip-models`：135 项测试 + 13 案例，判决与 `case.json` 一致，exit 0。
- 案例 M 的报告里同时给出「板载晶振 X1 = 25MHz」与「约束 HSE = 8000000 Hz」。
- 案例 L 的报告里并列「固件 57.14% / 目标 87.5% / 同分频可实现 85.71%」。
- `python tools/recheck.py --all`：三对都是单变量，FAIL→PASS，写进 `cases/RECHECK.md`。
- `python tools/predict_ledger.py`：13 案例 × 2 家 = 26 次预测，总判决相符 19、不符 4、
  未作答 3、过度自信 0（`runs/20261213T152721Z-predict-ledger/`）。DeepSeek 的 4 处错：
  B/K 把「容量未核实」误当 PENDING，C 的 ELF 不可见；MiniMax 3 个空响应。

### 还差什么

- 晶振只认 MHz 级值与唯一候选；多晶振板（HSE + 有源时钟）还没有夹具。
- 真实世界的同类缺陷（BlackPill F411 板载 25 MHz、固件沿用默认 8 MHz）只作为背景引用，
  没有做成案例——第三方板级事实还没拿到结构化数据。
- 台账只覆盖总判决与决定环节，没有逐环节与数值预测；8 环节版本要等模型能收敛
  （或把题面拆小）。

---

## 2026-12-12 · 真实 rev2：合成件旁边多了两个真案例

### 做了什么

- **做了一个真实改版。** 同一份 EPOCH-20 复制成 rev2，只改 `MCU.esch2` 的 8 行（两路 CAN 收发器对调），
  由客户端重新导出网表。`cases/case_j_real_rev2/rev2.patch` 能从 rev1 逐字节重建 rev2（已验证）。
- **案例 J**：真实 rev2 + 约束没跟上 → FAIL（「旧板→新板变化」与「引脚占用与复用」各判 FAIL）。
- **案例 K**：同一份 rev2 + 约束声明了 4 处变化 → 七道判据全 PASS。
  **这是本仓库第一次在真实改版上给出完整 PASS。**
- 案例 I 保留（合成件）：它隔离验证「变化判据」自己的牙——它抓的脚不在 `pins_mapping` 里，
  真实 rev2 替代不了这个作用。

### 拿什么证明

- rev1↔rev2 网表对账：177 元件 / 713 引脚 / 168 网络不变，结构差异恰好 4 处（PB12、PD0、PD1、PB6），
  文本差异 0、编码伪影 0。
- `format validate` 零错误零警告；改动前后 `MCU.esch2` 字节数相同，只有 8 行不同。
- `python tools/verify.py --skip-models`：106 项测试 + 11 案例，逐案判决与 `case.json` 一致，exit 0。

### 一个差点踩到的坑

第一版方案是「把 `CAN_1_*` / `CAN_2_*` 的标签名对调」。那样各网络的成员集合不变——板子的连接关系没变，
门禁却会判 4 个脚「变了」，是假阳性。所以改的是线段端点：线换到哪颗脚，标签就跟到哪颗脚。
详见 [docs/FORMAT-NOTES.md](FORMAT-NOTES.md) 第十一节。

### 还差什么

- rev2 只改了原理图，PCB 没有同步改线（门禁读的是原理图网表）。
- 模式切到 half-offline 后头两次新建会话加载不到工程，之后恢复正常；**原因未查清**。
- N4（中断 / DMA）仍未做，理由不变：缺带页码的数据源。

---

## 2026-12-11 · 七道判据：固件侧时钟/CAN 与旧板→新板变化

### 做了什么

- **固件侧不再只读引脚。** `tools/fw_pins.py` 现在从 `.ioc` 抽 `RCC.*`（HSE / PLLM/N/Q / APB 分频 /
  派生频率）与 `CAN1.*`（Prescaler / BS1 / BS2 / CalculateBaudRate），从 C 固件抽 `RCC_PLLCFGR` 位段与
  `cfgr |=` 写；`gate.py` 做三方对账（约束 vs 固件 vs 复算），并检查 `.ioc` 的派生频率能不能被
  HSE/M/N/P 复算出来。
- **新增第七道判据「旧板→新板变化」。** `--new` 接 `enet_facts.py` 生成的 `new_board.json`；
  旧板→新板网络 diff 里变化的脚必须被 `pins_mapping` 声明（`target_pin` 或 `previous_pin`），
  新板网络必须与 `board_net` 一致。没有 `--new` 时这条不执行，报告写明「迁移结论 PENDING」。
- `tools/enet_facts.py` 现在输出完整 `board_pins`（引脚→网络），并支持 `--provenance project|synthetic`。
- 契约清理：删 `elapsed_electrical`；`previous_pin` / `change_kind` 真正被用上。
- CI：`.github/workflows/verify.yml`（确定性部分 + 判决表进 job summary）。

### 案例变化

- **案例 G 的约束从 500 kbps 改为 1 Mbps。** 500k 与上游固件（`1.ioc`：1 Mbps、BS1/BS2=3TQ、
  采样点 57.14%）对不上；改后 G 仍是 PASS。**这不是为了让案例变绿：旧值本身就是门禁抓出来的一个不一致。**
- **案例 H**：同一份真实固件 + 500 kbps 约束 → `固件适配性` FAIL（约束 500k / 固件 1M / 复算 1M 并列）。
- **案例 I**：合成 rev2（真实网表 PA2/PA3 网络对调）→ `旧板→新板变化` FAIL（板子改了、约束没声明）。
  rev2 是合成件，`_provenance.kind=synthetic`，报告写明结论只对合成事实成立。

### 为什么 N4 没做

中断/DMA 判据需要 IRQn 表与 RM0090 的 DMA 请求表逐条录入并带页码；没有这两张表，判据只能恒 PENDING
或靠编——两者都违反本仓库的规矩。所以这一条**明确不做**，理由与所需数据写在 `PLAN.local.md` §十五 N4-1。

### 验证

- `python tools/verify.py --skip-models`：106 项测试 + 9 案例，逐案判决与 `case.json` 一致，exit 0。

---

## 2026-12-11 · 改名：`dsh-migration-gate` → `lceda-migration-gate`

### 为什么改（含两次自我更正）

- **只动两个词：`dsh` → `lceda`，其余保持原意。** `dsh-` 把确定性内核说成某个 harness 的附庸
  （`gate.py` 纯标准库，DSH / Codex / CI 都能驱动）；补上「立创」是因为输入就是立创 EDA 工程，
  顺手消掉「这是 KiCad 项目」的误读——README §4 的历史样例已经让读者误读过一次。
- 中文全名保持原意：「软硬件约束迁移门禁」。六道判据的共性就是「约束在软硬件两侧是否一致」：
  型号与旧板快照是迁移的**输入校验**，引脚/固件/时钟/体积是迁移的**结果校验**。
- 更正 1（当次）：初稿写过「型号、来源两道跟迁移无关」→ 说过头，它们是迁移的输入校验。
- 更正 2（当次）：中途把 slug 取成 `lceda-revision-gate`（改版）→ 不贴切。中文名说「迁移」、
  slug 说「改版」，两层各说一件事；项目也没有因此多出「改版」能力。slug 与中文名必须是同一个词：
  `lceda-migration-gate`。

### 改了什么

- 仓库名 / skill 名：`migration-gate` → `lceda-migration-gate`（目录 `.dsh/skills/lceda-migration-gate/`）。
- README 标题下并列中文全名「立创 EDA 软硬件约束迁移门禁」，SKILL 标题用同名；§8 补一句内核不绑
  harness、§9 的 clone 命令；`docs/DSH-INTEGRATION.md` §1；`tools/gate.py` 与 `tools/agent_fanout.py`
  的 description；`tools/netlist_check.py` 与 `docs/FORMAT-NOTES.md` 的注释。
- 硬编码绝对路径改成从 `__file__` 推导：`hardware/epoch20/firmware/build-src/build_epoch.py`
  （`REPO = HERE.parents[3]`）、`research/eda/parse_pins.py`（`os.path.dirname(__file__)`）；
  `research/toolchain/build.py` 只是注释。目录以后再改不会断。
- 本地目录同日改名：`D:\EDA\dsh-migration-gate` → `D:\EDA\lceda-migration-gate`。DSH 进程持有项目根目录
  期间 `Rename-Item` 被拒（子目录可改、根目录 `access denied`）；DSH 重启后其工作目录不再是项目根，
  改名一次成功。**应用自己占着的根目录，只能在应用之外/重启之间改**——这条对任何自举式工具都成立。

### 没改什么（也不能改）

- `runs/**`：双厂商请求响应、用量、prompt SHA-256、时间戳，是证据，不是文案。
- 本文件旧条目与 git 历史：改名不追改过去，只追加这一条。

### 验证

- `python tools/verify.py --skip-models`：92 项测试 + 7 案例，逐案判决与改名前一致，exit 0。

---

## 2026-12-11 · 真实工程第一次完整 PASS：案例 G

### 做了什么

- 把上游 EPOCH-20 的 CubeMX + MDK 工程用仓库自带的 xPack GCC 移植编译（清单/宏/包含路径取自
  上游 `1.uvprojx`；startup 换成 CMSIS 的 GCC 版，链接脚本 512 KB / 128 KB），产出真实 ELF。
  构建脚本与链接脚本随仓库放在 `hardware/epoch20/firmware/build/`。
- 型号 `STM32F407VET6TR` 按 DS8626 Rev 8 逐位核实：Table 1 p.2（器件在列）、Table 99 p.185
  （V=100 pins、E=512 KB、T=LQFP、6=−40..85 °C、TR=tape and reel），`verified=true`。
- 案例 G 从 PENDING 改为 PASS：六道判据全 PASS（型号 / 旧板来源 / 引脚 / 固件 / 时钟 / 体积）。

### 拿什么证明

- `python tools/verify.py --skip-models`：92 项测试通过，7/7 案例与预期一致，案例 G 实际 `PASS`。
- ELF：`hardware/epoch20/firmware/epoch_main.elf`，SHA-256
  `8e9d0742769b8694402d0cb6ab9f3cd7263b121bbd6d64041bd3b59a981c52a5`；
  Flash 20,508 B / 512 KB，RAM 9,984 B（含链接脚本预留 1,536 B 栈堆）。
- 门禁输出：型号、来源、引脚、固件、时钟、体积六段全 `PASS`。

### 还差什么

- 这是 GCC 移植，不是作者 MDK-ARM 二进制的复现；体积与指令不可能逐字节一致。**没有上板**。
- 型号核实的是订货码字符串，不是板子上芯片的丝印（没有实物）。
- 门禁仍不判「已声明的 CAN 采样点是否合规」：作者 6/3/3 的配置采样点是 57.14%，门禁只问
  「有没有更接近 87.5% 的方案」和「波特率是否自洽」，不会拦这条。
- `.init_array` / `.fini_array` 带可写标志，`fw_size` 把这 8 字节同时计入 Flash 与 RAM，
  会报一条「未登记区域」告警；是 newlib 常见现象，不影响判决。

---

## 2026-12-11 · 判定层补齐：旧板来源、引脚占用、固件适配

### 做了什么

- `gate.py` 从三道判据扩到六道：型号 → 旧板事实来源 → 引脚占用与复用 → 固件适配性 → 时钟/CAN → 体积。
- 新增 `tools/fw_pins.py`：从 CubeMX `.ioc` 或固件 C 引脚表提取「信号↔引脚」，提取不到就报错，不猜。
- 新增案例 F（真实工程上把 CAN1_RX 挪到 PB8 → 引脚 FAIL、固件 FAIL）与案例 G（CAN1 保持 PD0/PD1 → 引脚、固件、时钟 PASS，总判决 PENDING）。
- 新增 `.githooks/pre-commit` 与 `run.ps1`；本机已设 `core.hooksPath=.githooks`，提交前会跑确定性验证。

### 拿什么证明

- 92 项测试通过；7/7 案例与预期一致（`python tools/verify.py --skip-models`）。
- 案例 F 的判决（真实网表 + 上游真实固件）：

```
[FAIL] 引脚占用与复用 —— PB8 在旧板上接的是 I2C1_SCL，本次要接 CAN1_RX（期望网络 CAN_1_RX）
[FAIL] 固件适配性 —— 固件把 CAN1_RX 配在 PD0，约束声明在 PB8；固件把 PB8 配成 I2C1_SCL
```

- 案例 G 的对应判据全部 PASS，但总判决仍是 PENDING——因为型号未核实、没有 ELF。

### 还差什么

- 真实工程仍无完整 PASS：缺 EPOCH-20 固件的构建产物（ELF），VET6TR 未按手册核实。
- F103 没有 ST 官方引脚数据，引脚判据对 F103 只到 PENDING。
- 固件适配性只支持 `.ioc` 与 C 引脚表两种声明形态；其它固件形态未覆盖。
- `board_pins` 只收录判定用到的目标脚，不是整板引脚表。

---

## 2026-12-11 · F103 的时钟与 CAN 常数补齐；两家模型换成指定版本

### 做了什么

**F103C8T6 的 clock / can 段已录入**（`devices/stm32f103c8t6.json`），26 条核对记录，每条带文档、页码与原文引文。
两份手册这次直接从 ST 官网下载：DS5319 Rev 20（2025-07，114 页）与 RM0008 Rev 21（2021-02，1136 页）。
页码一律取页眉的 `N/总页数`；核对方法与逐条出处见 [docs/DEVICE-VERIFICATION.md](docs/DEVICE-VERIFICATION.md)。

顺带补了 SRAM 区域（20 KB @0x2000 0000，RM0008 p.53 + DS5319 p.1/p.34），
所以案例 C 里「3 个段落无法归区」的告警消失了。

**模型换成指定的两个版本**：`architect` → `deepseek-flash`，`runner` → `MiniMax-M4`。
改之前 DeepSeek 侧请求的是 `deepseek-chat`、接口返回 `deepseek-flash`，请求名与返回名不一致；
现在两边请求名与返回名一致。

### 拿什么证明

模型连通性（`python tools/model_router.py --check`，2026-12-11 实跑）：

| 厂商 | 请求模型 | 返回模型 | 结果 | 耗时 |
| --- | --- | --- | --- | --- |
| DeepSeek | `deepseek-flash` | `deepseek-flash` | `PONG` | 409 ms |
| MiniMax | `MiniMax-M4` | `MiniMax-M4` | `PONG` | 817 ms |

F103 时钟门禁用三组临时约束实跑（约束文件在系统临时目录，没有入库）：

| 输入 | 判决 | 关键读数 |
| --- | --- | --- |
| HSE 8 MHz，m=1、n=9、p=1，AHB /1、APB1 /2、APB2 /1 | **PASS** | SYSCLK 72 / PCLK1 36 / PCLK2 72 MHz，全部贴着上限；CAN 500 kbps 采样点 87.5% |
| HSE 8 MHz，m=1、n=16、p=1 | **FAIL** | 128 MHz，6 项越界（PLL 输出、SYSCLK、HCLK、PCLK1、PCLK2、CAN 时钟） |
| HSI 8 MHz，m=2、n=16、p=1 | **PASS** | 64 MHz，与 RM0008 p.93「HSI 作 PLL 输入时系统时钟最高 64 MHz」一致 |

全量验证：77 项测试通过，5/5 案例与预期一致（`python tools/verify.py --skip-models`）。
**案例判决没有变化**——案例 C/D 的时钟段仍是 PENDING，但原因从「器件文件没有 clock 段」
变成了「约束里没填时钟」，后者才是真原因。

### 还差什么

- 案例 C/D 要出时钟判决，得补一份 F103 的时钟约束；这两个案例的设计意图是只验体积，所以没动。
- F103 的引脚复用能力与 AF 编号仍未录入（现有案例不做引脚判定）。
- **F103 与 F407 的 PLL 结构不同，映射靠约定**：`clock_tree` 用的是「输入分频 × 倍频 ÷ 输出分频」，
  F103 上 m = PLLXTPRE、n = PLLMUL、p = 1、q 不适用。两条边界写在器件文件的
  `source.design_notes.model_fit`：HSI 作 PLL 源时必须配 m=2（硬件固定先除 2，工具拦不住 m=1）；
  不要填 q（F103 的 USB 时钟走 USBPRE 的 /1 或 /1.5，工具只支持整数分频，填了会误判）。
- 工具输出里的「PLL VCO 输入 / 输出」是 F4 的叫法；在 F103 上对应数据手册的 fPLL_IN / fPLL_OUT，算术一致。

---

## 2026-12-08 · 更正：打开本地工程会把整个客户端切到 half-offline

文档里原先写着「本机是 online 模式」，**这句是错的**。实测：

| 时刻 | mode |
| --- | --- |
| 打开本地 `.eprj3` 前 | `ONLINE` |
| 打开之后 | `HALF_OFFLINE` |
| 关闭该会话之后 | `HALF_OFFLINE`（不回退） |

CLI 文档也写明：`online` 不能作为 `mode switch` 的目标，只有重新登录才会回到 online；
`eda` 命名空间里也**没有** login 类接口（`doc api --search login` 返回 0）。

**影响**：之前那组像素实验，实际是在 half-offline 下做的。这恰好是 eprj3 本地工程的
正式使用模式，所以结论不变；但"offline 未验证"那句作废——**测的就是它**。

已更正 `README.md` 第 10 节第 7 条与 `docs/FORMAT-NOTES.md` 第三节。

**运维含义**：本地工程与云端在线是两种运行模式。切到 half-offline 后，**新建会话**拿到的是
匿名占位身份（`username: "LCSC"`），而**已登录的窗口保留自己的登录态**——不会把人踢下线。
回 online 需要重新登录，且没有可脚本化的入口（`mode switch` 不接受 `online`）。

---

## 2026-12-08 · 结案：「网格灰度差」是复现方法问题，5/5 逐像素一致

之前留了个尾巴：POWER / MCU 两页 `mean|Δ灰|≈12`，原因没定位。这次查清了。

**排查路径**（每一步都排除了一个假设）：

1. 网格线位置：整页 113 条线的质心**逐条重合**，步距 9.9995 px 两边一致 → 不是缩放、不是错位。
2. 像素值：POWER 云端 211 / 本地 245；MCU 云端 245 / 本地 211 —— **两页的值正好互换**。
3. 这个"互换"指向状态而非数据：两页在各次导出里恰好各当了"当前激活页"。

**根因**：导出 PNG 时，**当前激活的图页网格画得更淡（245），其余页是 211**。
云端会话当时激活 MCU，我导出时默认打开第一页 POWER，于是每次各有一页被记成"异常"。

**验证**：两边都激活 MCU 再导出 → IO / MCU / Protection **差异像素 0**；
POWER / SIGNAL 各约 1990 px，全部落在标题栏工程名那一行。
把工程名也对齐（`--name "EPOCH-20 rev1（克隆自 buff_x）"`）后重新导出：

**5/5 页逐像素完全一致，差异像素 0。**

**教训**：对比两次渲染时，当前激活页和工程名都是会改像素的变量。不固定它们，
就会把状态差异误判成数据差异——这正是之前那条"未解决"的来源。

---

## 2026-12-08 · 证据审计：把「抄来的」和「验过的」分开

案例 E 的 `constraints.json` 是从案例 B 复制后改的。复制这件事本身没问题，
问题是**改漏了四处**，每一处都会让读者以为那是本工程的事实：

| 位置 | 写着什么 | 实际是什么 |
| --- | --- | --- |
| `target_mcu_model` | `title`/`lcsc`/`family` 还是 VGT6 与 C12345 | 本工程是 VET6TR，LCSC C5269943 |
| `clock_requirements.source` | `hardware/easyduino/…kicad_sch` | 与本工程无关，那是另一块板子 |
| `hse_hz` | 8 MHz | 本工程晶振是 **25 MHz**（网表 X1） |
| `pins_mapping` | 4 条 `verified: true`，带手册页码 | 那些是案例 B 的目标引脚，不是本工程的 |

其中 HSE 那条最要命：错的输入照样能算出一个「PASS」，但那个 PASS 说的是别的板子。

**修正后**：

- 型号与 LCSC 按网表填；`verified` 一律 `false`，并写明「来自网表、未按手册核实」。
- `hse_hz` 改为 25 MHz，PLL 取 25/336/2/7（目标设定），`clock_requirements.source`
  指向 `old_device.json` 的 X1。
- `pins_mapping` 清空（本案例不做引脚迁移判定），`memory_budget` 置空。
- 判决不变仍为 `PENDING`，但现在是**因为该 PENDING 而 PENDING**：
  型号未核实；时钟按 25 MHz 算出 SYSCLK 168 / PCLK1 42 / PCLK2 84 MHz，PASS。

器件文件同步补了两处说明：`identity.description` 标注为**摘要而非手册原文**；
`source.inherited_from` 明说 clock/can 的 16 条核对记录**继承自 VGT6、未重新核对**，
容量部分才是本次按 DS8626 p.185 / p.21 核对过的。

### 顺带核过的既有声明

| 声明 | 核对结果 |
| --- | --- |
| vgt6 有 16 条证据、每条带 quote+page | 16 条，全部带页码与引文 ✅ |
| 案例 B 体积 352 B | 实测 352 B ✅ |
| 案例 C 94,140 B、超 28,604 B | 实测 94,140 B，容量 65,536 B ✅ |
| 案例 D 3,216 B、余量 62,320 B | 实测 3,216 B，余量 62,320 B ✅ |
| 并行 9.8 s / 顺序 17.4 s | run 记录 `elapsed_ms` = 9812 / 17376 ✅ |
| ST 数据手册链接可用 | HTTP 200，`application/pdf` ✅ |

---

## 2026-12-07 · 端到端接通：真实工程 → 网表 → 硬件事实 → 门禁

### 做了什么

补上最后一段桥：`tools/enet_facts.py`（网表 → 门禁认识的 `old_device.json`），
配套 `tests/test_enet_facts.py`（8 个用例）。

现在整条链路是：

```
.epru 记录流
  └─ tools/epru2eprj3.py ──► .eprj3 工程
        └─ 客户端 open ──► tools/netlist_check.py export ──► .enet
              └─ tools/enet_facts.py ──► old_device.json
                    └─ tools/gate.py ──► PASS / FAIL / PENDING
```

### 实跑（两种判决都验证了）

| 输入 | 结果 | 退出码 |
| --- | --- | --- |
| 目标 `STM32F407VGT6`（case_b_clock） | **FAIL** 型号错配：`STM32F407VET6TR ≠ STM32F407VGT6`，下游全部跳过 | 1 |
| 目标 `STM32F407VET6TR`，`verified=false` | **PENDING** 型号一致但未核实；时钟 **PASS**（SYSCLK 168 / PCLK1 42 / PCLK2 84 MHz） | 2 |

第一条值得单独说：**VGT6/VET6 这个错配此前一直靠人工记录，现在是门禁自己抓到的**，
不是人肉比对出来的。这条链路第一次证明了它的用途。

### 踩的坑

- **晶体识别第一版是错的**：用"任何 prop 含 MHz"去认晶体，把磁珠的 `@100MHz`、
  芯片简介里的 `168 MHz` 全算了进去，输出 12 条假晶体。收紧为
  「位号 X/Y 开头」+「值形如 `25MHz`」两条同时成立，才只剩 X1 一条。

### 已知缺口（量体积前必须补）

- `devices/stm32f407vet6.json` 还不存在。现在跑门禁借的是 `stm32f407vgt6.json`，
  它是 **1 MB Flash**，而真实工程是 **512 KB**。当前没有 ELF，体积环节是 PENDING，
  容量没被用到；一旦开始量体积，这就是个会给出**错误余量**的隐患。
  需要按 DS8626 核实后新建该文件，不能拿 VGT6 改个数字了事。

### 现状

- 全量测试：**77 passed**。

---

## 2026-12-07 · 网表等价验收：把它变成一条命令

### 目标

上一轮口头说过"网表一致"，但那是一次性比对。这轮把它变成仓库里能重跑的验收。

### 新增

- `tools/netlist_check.py`：`export`（从会话导出 `.enet`）+ `compare`（对账并给 PASS/FAIL）
- `tools/eda_js/export_netlist.js`：在客户端里跑的一段导出代码
- `tests/test_netlist_check.py`：10 个用例，覆盖网络改动、缺元件、缺引脚、身份字段、
  编码伪影、strict 模式

### 结果（云端原件 vs 重建件）

```
元件 177 / 引脚 713 / 网络 168   —— 两侧完全相同
差异：结构 0 / 文本 0（编码伪影 0）
结论：PASS（--strict 也是 PASS）
```

### 两个踩到的坑（都会让人得出错误结论）

1. **CLI 的文本通道会改写中文**。上一轮那 3 个 `U+FFFD` 不是源数据的问题，
   是网表文本经过 PowerShell 管道时被终端编码弄坏的。改成返回 base64 后消失。
   —— 教训：跨进程传含中文的观测值时，不要走文本通道。
2. **`getNetlistFile` 的类型不是枚举名**。传 `'JLCEDA_PRO'` 返回 `undefined`，
   实际要传 `'JLCEDA'`。这种"不报错只返回 undefined"的接口必须逐个试。

### 判定口径（写进脚本，不靠人看）

- 剔除 `projectId`（必然不同）。
- 结构性差异：元件集合、引脚集合、引脚→网络、器件身份字段（位号/器件/符号/封装）。
- 文本差异：其余 props 取值；若一侧含替换符、另一侧正常且能按通配匹配 → 记为编码伪影，
  默认不判失败，`--strict` 下判失败。

### 现状

- 全量测试：**69 passed**。
- 复现命令见 `docs/FORMAT-NOTES.md` 第九节。

---

## 2026-12-07 · 像素级验收：读取端不翻转，`--flip-mode off` 才是对的

### 起因

上一轮把 `.epru → .eprj3` 跑通了，但"画得对不对"只有间接证据。这次用客户端自己的
渲染结果做逐像素比对，把这个洞补上。

### 做法

1. 云端原工程会话（`EPOCH-20 rev1`）导出 5 张图页：
   `eda.sch_ManufactureData.getPngFile()` → `schematic.zip`。
2. 重建工程同法导出，逐页 `np` 比对。
3. 卡了几次才发现：**`getPngFile` 要求先激活文档**。没有当前文档时它不报错、直接挂住
   （120s / 240s / 600s 都等过）。正确姿势是
   `openDocument(uuid)` → `waitForDocumentReady`（且要加超时兜底，文档已就绪时它可能永不 resolve）。

### 结果

同源数据、三种写法，与云端原图的结构差异像素占比：

| 模式 | POWER | MCU | SIGNAL | IO | Protection |
| --- | --- | --- | --- | --- | --- |
| `up` | 40.5% | 54.5% | 45.2% | 43.6% | 41.8% |
| `negate` | 40.5% | 54.5% | 45.2% | 43.6% | 41.8% |
| `off` | **0.18%** | **0.13%** | **0.12%** | **0.000%** | **0.000%** |

IO 与 Protection 在 `off` 下**逐像素完全一致**。

### 结论（与官方格式参考冲突，以实测为准）

- 读取端**完全忽略 `up` 字段**：`up` 与 `negate` 的渲染结果一模一样。
- 按格式参考取反后再写盘，会让整页**上下镜像**——这就是之前看到的镜像图。
- 直接写云端 Y 向下坐标（`off`）才与云端一致。工具默认已改为 `off`。
- 风险边界：本机 `online` 模式不可切换，**offline / half-offline 下是否翻转未验证**。
  换模式前必须重跑这个实验。

### 顺带修掉的两个真问题

- **内嵌类型串了**：引用闭包是传递的，`DEVICE` 同时指向 SYMBOL 和 FOOTPRINT，
  结果 `.esch2` 里被塞进了 FOOTPRINT、`.epcb2` 里被塞进了 SYMBOL。
  改成按宿主类型白名单后，外部校验从 **3/6 通过提升到 5/6**。
- **`.evar`**：官方模板是 0 字节空文件，已补（不含任何语义）。
  `.ecfg` 仍不生成——模板里是真实 RULE 行（铜厚/线宽），套模板等于替用户定设计规则。

### 仍未解决（截至当时；两条均已在 2026-12-08 条目中查清）

- POWER / MCU 两页有 mean|Δ灰|≈12 的网格灰度差（结构差仅 0.1%–0.2%）。
  两页的 `CANVAS` 与云端完全相同（`originX/Y` 均为 0），原因未定位。
  → 后查明是导出时「当前激活页」不同造成的渲染差异，非数据问题。
- 标题栏显示的是工程名：我们写 `EPOCH-20`，云端是 `EPOCH-20 rev1（克隆自 buff_x）`，
  这部分像素差是**预期内**的，可用 `--name` 对齐。
  → 对齐后 5/5 页逐像素完全一致。

---

## 2026-12-07 · `.epru` → `.eprj3` 重建工具（不退出登录的自动化路径）

### 起因

云端工程是 `online` 模式，`mode` 只能在 offline / half-offline 之间切，**online 不能切**，
所以「本地 `.eprj3`」这条路原本被当成必须退出登录才能走。

绕开登录的唯一自动化路径是：客户端**可以只读云端记录流**，把 `.epru` 手工还原成 `.eprj3`。
代价是要自己处理 Y 轴翻转——错一个字段不会报错，只会**画错**。

这一条被做成了工具 `tools/epru2eprj3.py`，并且把「画错」变成可判定的断言。

### 做了什么

1. **取证**，不靠记忆：
   - `lceda-pro doc format --search originY` 取到 `TYAxisDirection` 全文（翻转表是
     「文档类型 × 图元类型」双键，只有原理图族参与）；
   - 客户端自带 `docs/easyeda-format.md`、`easyeda-cli.md`；
   - 官方 `easyeda/eprj3-format` 仓库的 README **与真实样例工程** `example/eprj3-example/`
     （含索引文件本体）。
   - 结论沉淀到 `docs/FORMAT-NOTES.md`，每条带复现命令。
2. **写工具** `tools/epru2eprj3.py`：
   - 按 `(docType, uuid)` 归并，修掉重复 `DOCHEAD` 造成的 `COMPANION_MISSING`；
   - 去掉内容完全相同的重复原子行；
   - 按双键表做 Y 翻转并打 `up`；
   - 库文档按**引用闭包内嵌**进 `.esch2` / `.epcb2`（含 `blob:` 记录级引用）；
   - 拼 `.eprj3` 索引（结构对齐官方样例）；
   - `--selftest` 逐行断言、`--validate` 调 `lceda-pro format validate`。
3. **验收**（同一份真实工程 `STM32F407机器人主控板`，6.4 MB / 19,022 行）：

   ```
   文档 201 份 / 记录 19022 条
   文件 6 份；内嵌库文档 {'DEVICE': 158, 'SYMBOL': 169, 'FOOTPRINT': 99, 'BLOB': 5}
   翻转 6141 行，透传 12540 行，合并重复 DOCHEAD 325 条，去重原子 16 条
   自检：PASS
   外部校验：3/6 通过
   ```
   - **自检 PASS** = 逐行比对「输出 == 输入，只有表内字段被取反、只有表内行多了 `up`」。
     漏翻、多翻、误改（比如把 `radius` 也取反）都会在这里失败，而不是等到画错。
   - 3 份未通过的 error **全部是源数据缺口** `SCHEMA_REQUIRED / preferenceConfig × 4`。
   - 客户端 `open --path <EPOCH-20.eprj3> --headless` 后会话标题变为
     `EPOCH-20 | 嘉立创EDA(专业版) - V4.1.126`，即**工程被真实加载**。

### 明确的取舍

- `PREFERENCE.preferenceConfig` **不补**。补一个空默认等于替用户改设计规则，
  会静默改变 DRC 结果——这是"看起来能跑了，其实结论变了"，比缺字段更糟。
- `.ecfg` / `.evar` **不生成**：云端记录流里没有对应文档，编不出来。
- 引用的图片 BLOB 缺失时**不拿 `IMAGE/*.webp` 硬凑**：sha256 对不上就不是同一张图。

### 还没证明的（截至当时；像素级对图已由后续条目补齐）

- **像素级对图没做**。目前"翻对了"的依据是：格式参考的方向定义 + 官方样例 +
  逐字段取反断言 + 客户端能加载并校验。要彻底闭环，需要导出同一图页的 PNG，
  和云端原图做叠图比较。`eda.sch_ManufactureData.getPngFile` 存在但签名未取到，
  这次没继续挖。
- 3/6 文件带 `preferenceConfig` 缺口时，客户端是否在某些操作上仍会拒绝，未测。
