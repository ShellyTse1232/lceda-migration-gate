---
name: lceda-migration-gate
description: 立创 EDA 软硬件约束迁移门禁的入口说明。硬件改版（换主控、挪引脚、换晶振）之后，想知道固件还成不成立、怎么跑、边界在哪时使用。读立创 EDA 专业版工程（.eprj3）的板级事实，核对固件的引脚/时钟/CAN/IRQ/DMA/TIM-ADC 重映射/AF/构建绑定、板载晶振与旧板→新板变化，用确定性工具出 PASS / FAIL / PENDING；三十二个案例可复现。
---

# 立创 EDA 软硬件约束迁移门禁

## 这一段在做什么

读真实立创 EDA 工程里的板级事实（引脚↔网络、主控型号、晶振），用确定性工具核对
型号、来源新鲜度、板载晶振、旧板→新板变化、引脚占用与复用、固件适配（引脚 + 时钟 + CAN +
IRQ/DMA + 构建绑定）、时钟树与 CAN 位时序、固件体积，输出 PASS / FAIL / PENDING。

三态语义是本项目的纪律：`PENDING` 与 `FAIL` 在放行上等价，**缺证据不得降级为 PASS**。
**检查 PASS 也不等于可签核或可放行**：PASS / FAIL / PENDING 只汇总已执行的检查结论；
独立签核资格层另判是否带新板、范围/变更类型、批准合同、原始网表链、源码闭包和证据包是否齐全。
最终放行由有名字、有授权的人签；默认无真实授权人、无真实签核记录。模型不参与任何一条计算，只能读工具输出。

## 怎么跑

```powershell
python tools/run_cases.py              # 跑全部案例，结果写进 cases/ACCEPTANCE.md
python tools/verify.py --skip-models   # 单元测试 + 案例验收（不需要任何密钥）
python tools/mutate.py                 # 变异自证：往输入里注入已知缺陷，有漏判时非零退出
python tools/recheck.py --all          # 复验对账：只有 constraints.json 变了吗，判决怎么变
python tools/repair.py --all           # 修复复验：在副本上改固件/约束/ELF 清单，再跑门禁，给出差异
python tools/eval_cases.py --check     # 评测集 40 案（A–T + 20 变体）与真实门禁一致
python tools/predict_ledger.py --dry-run   # 预测台账题面规模，不调模型；跑评测见 README §7.3
python tools/eval_report.py --run runs/<ts>-eval   # 生成 EVAL.md（六张表）
# 完整无泄漏评测：去题面答案线索，用当前门禁（rules-v4）
python tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 1 `
    --vendors deepseek,minimax,glm,kimi --redact-input --rules-profile rules-v4 `
    --run-dir runs/<ts>-eval-noleak
python tools/gate.py --constraints cases/case_b_clock/constraints.json `
                     --old cases/case_b_clock/old_device.json `
                     --device devices/stm32f407vgt6.json
# 带新板事实时才会执行「旧板→新板变化」；没有 --new 时迁移结论恒为 PENDING
python tools/gate.py --constraints cases/case_i_board_change/constraints.json `
                     --old cases/case_i_board_change/old_device.json `
                     --new cases/case_i_board_change/new_board.json `
                     --elf hardware/epoch20/firmware/epoch_main.elf `
                     --device devices/stm32f407vet6.json

# 独立签核资格（夹具；检查 PASS 但不可签核时 --signoff 非零退出）
python tools/signoff.py --constraints signoff/fixtures/epoch20_rev2/constraints.json `
    --old cases/case_j_real_rev2/old_device.json --new cases/case_j_real_rev2/new_board.json `
    --elf hardware/epoch20/firmware/epoch_main.elf --device devices/stm32f407vet6.json --brief
python tools/evidence_pack.py inspect signoff/evidence_packs/epoch20-rev2-fixture.zip
python tools/evidence_pack.py verify signoff/evidence_packs/epoch20-rev2-fixture.zip --replay
python tools/redteam.py    # 作者影子对抗；不是外部盲测
python tools/blind_kit.py verify signoff/blind_kit/external-blind-v1.zip   # 外部盲测包自检
python tools/blind_kit.py verify-submission <回传.zip>  # 收到外部审阅人回传后独立重跑
python tools/signoff_ledger.py verify   # 默认空台账，无真实签核记录
```

立创 EDA 工程链路（需要本机客户端 `lceda-pro`；一条命令）：

```powershell
# 打开 .eprj3 → 导出网表 → 板级事实 → （可选）直接判决；自己的工程也可这样跑
python tools/lceda_workflow.py --project <X.eprj3> [--new-project <rev2.eprj3>] `
    [--constraints <case>/constraints.json --elf <fw.elf>] --out runs/work/x
```

内部就是 `客户端 open → netlist_check.py export → enet_facts.py → gate.py`（`.epru` 要先经
`tools/epru2eprj3.py` 变成 `.eprj3`）；
只导出事实时去掉 `--constraints`，会多给一份 `constraints.template.json`（`board_pins` 与
`old_source` 已填；给了新板时 `target_mcu_model` / `clock_requirements.hse_hz` / `board_pins` /
`new_source` 取新板事实）。已导出过 `.enet` 时可用 `--from-enet/--new-enet` 离线跑。
注意：工程路径由工具解析成绝对路径（相对路径客户端会按自己的 cwd 解析、拿不到页面）；
导出要等工程异步加载（约 17–20 s），工具带重试。

快照哈希是**网表内容哈希**（`enet_facts.content_sha256`，剔除 `projectId`）：同一份网表
换路径重导，id 不变；案例 T 的「旧快照」是故意保留的过期摘要。

字段级细节与实测结论见 `docs/FORMAT-NOTES.md`；做成了什么、还差什么见 `docs/DEVLOG.md`。

## 现在的边界（别当成已完成）

- 两个器件的芯片常数都已按手册逐条核对（F407 16 条、F103 26 条，每条带文档名、表号、页码与原文引文）；但 **F103 的 PLL 结构靠约定映射**（PLLXTPRE/PLLMUL），边界见 README §10 第 2 条。
- 32 个案例里：23 个的板级事实来自立创 EDA 导出（A/E/F/G/H/L/M/Q/Y/AF 纯导出；J/K 含 rev2 实导；I/AA 新板派生；N/R/T/U/V/W/Z/AC/AD 加合成改动）+ 2 个 KiCad 真实板（C/D，真实 Blue Pill）+ 1 个无旧板（O）+ 6 个纯合成夹具（B/P/S/X/AB/AE）。AE 是 N4 的 F103 中断名/DMA 映射夹具；AF 是第二块真实立创 EDA 工程（F103C8T6 最小系统/扩展板）。
- 固件侧只认**能抽到的声明**：`.ioc` 的引脚 / `SH.*` 共享实例（`S_TIMx_CHy`、`ADCx_INn`） / `RCC.*` / `CAN1.*` / `NVIC.*_IRQn` / `Dma.<request>.<n>.Instance`+`Channel`，C 固件的引脚表（第三列 AF）/ `RCC_PLLCFGR` / `cfgr` 位段 / `NVIC_EnableIRQ` / `hdma_*.Instance` + `Init.Channel` / `__HAL_AFIO_REMAP_TIMx_*`，以及 STM32F10x SPL 的 `GPIO_Init`（抽成 `GPIO_<Ppin>` 占位信号）与显式 `firmware.clock_source` 指向的 `system_stm32f10x.c`（`SetSysClockTo72` 的 M/N/总线分频）。抽不到时钟而约束声明了时钟 → PENDING；固件没声明 CAN → 只作提示。案例 AF 已能抽出 GPIOC13=GPIO_PC13 和 72MHz，但六个迁移目标未声明 → 固件适配性 FAIL。
- 固件适配性还会核对：目标器件中断向量表、DMA 请求映射、F407 `alt_function` / C 引脚表 AF 编号对 DS8626 Table 9、F103 TIM1–4 的 AFIO_MAPR 选择器与 HAL 宏是否一致。`.ioc`/C 的 DMA 缺实例或通道 → PENDING，映射不符 → FAIL；F103 的 ADC 外部触发重映射不适用（medium-density），ADC1/2 共享脚用 `ADC12_INx` 别名。有 ELF 时必须有 `constraints.build.manifest`，清单校验 ELF、固件、源码（及可选 `linker`）的 SHA-256；缺清单/空源码表/缺字段 → PENDING，摘要不符 → FAIL。
- 板载晶振只认 `crystals` 里 MHz 级的值（`mcu.hse_hz` 只作手写夹具的退路）；给了 `--new` 时以**新板**晶振为准，新板没有记录 → PENDING，不退回旧板；多于一颗 MHz 级晶振或没有记录 → PENDING，不猜哪颗接在 OSC_IN 上。
- 修复在临时副本上改 `.ioc`/约束，并把改固件的 3 份计划切到仓库里已重建并带构建清单的 ELF；不现场调用编译器。体积超限、引脚冲突、错误输入、复合来源错误、刻意边界、F103 遗留中断/DMA、AF 的真实 LED 固件只配 GPIOC13 而六迁移目标未声明，进 `human_eco`，不要硬凑「修好了」。当前 FAIL 覆盖 21/21（自动计划 13 + human_eco 8）；N4 新判据另有 4 条变异，`mutate.py` 30/30。
- 「旧板→新板变化」需要 `old_device.board_pins`（`enet_facts.py` 生成的完整表）与 `--new`；给了 `--new` 就必须写 `new_source`（缺 → PENDING），`--new` 读不出来 / 不是合法 JSON → 总判决 PENDING；没有新板就恒为 PENDING。**案例 I 的 rev2 是合成件**。
- 旧板来源支持 `project` / `project_modified` / `kicad` / `synthetic`；N/Z/AD 是真改过旧板的解析件，不再冒充满快照，但未改过的 project 案例的摘要仍和旧板事实一起存在文件里，不是独立签名。
- 型号与板载晶振在给了 `--new` 时都读新板；型号错配仍会前置阻断。`new_source` 缺失/类型不符/摘要不符分别是 PENDING / FAIL / FAIL。
- 模型评测固定为 40 案（A–T 20 门禁 + 20 受控变体），每案每家 3 次、两模式、消融 320 次。当前 `EVAL.md` 主表是 `runs/20261219T040229Z-eval-noleak/` 的 **rules-v4 + `--redact-input` 完整 1,280 条**（四家，0 缺/0 多；34 条模型侧 error 照实进未作答）。历史 rules-v1 1,280 条与 rules-v3 320 条只作历史保留，不能混表。模型只预测，ground truth 来自门禁，**预测不进判决**；评测不证明门禁本身正确（同源偏差），详见 `EVAL.md` 与 README §7.3。
- rules-v5 只是 17 个带新板案例 fields 的小样本归因（补 `new_mcu`/`new_crystals` 与口径；同键 v4 86/136 → v5 91/136，K fields 0/12→3/12，stage 67/96→73/96）；**不转正**，当前主表仍是 rules-v4 的 1,280 条。见 `docs/RULES-V5-PILOT.md`。
- 中断 / DMA 已进固件适配性；F407/F103C8 的向量表与 DMA 请求映射有逐条页码证据。TIM/ADC 实例解析、F407 AF 编号、F103 TIM1–4 AFIO 重映射也已接入（`rules-v4`）；F103 的其它 AFIO 外设重映射仍不解析。
- 立创 EDA 读取端**不识别 `up`**（实测：打开本地工程会把客户端切到 half-offline），重建 `.eprj3` 必须用 `--flip-mode off`；online 不能作为 `mode switch` 目标，回到 online 需要重新登录。
- KiCad 导入链路不是比赛主路径；C/D 是真实 Blue Pill（KiCad 导入）。第二块真实立创 EDA 工程见 AF（F103C8T6 最小系统/扩展板，GPL 3.0）：板级/晶振/引脚/约束侧时钟/体积 PASS；SPL 引脚+时钟与完整 Keil 源集/ELF 绑定已可读，但 LED 示例只配置 GPIOC13，六迁移目标缺固件声明 → 固件适配性 FAIL、总判决 FAIL。

## 动手前先读

1. 仓库根目录 `AGENTS.md`
2. `docs/FORMAT-NOTES.md`（格式实测与复现命令）
3. `docs/DEVLOG.md`（做成了什么、拿什么证明、还差什么）

## 不要做的事

- 不要重写已有的 `fw_size` / `clock_tree` / `can_timing`
- 不要在没有来源的情况下补器件常数：`verified=false` 就只能出 PENDING
- 不要把讨论、方案、与开发无关的内容写进 git
- 不要把 `PASS` 说成「可放行」；不要把 `fixture_only` 说成真实签核；不要用作者自测冒充外部盲测
- 不要自行往授权名单里填人/替人签发；`docs/SIGNOFF-CHARTER.md` 是边界依据
