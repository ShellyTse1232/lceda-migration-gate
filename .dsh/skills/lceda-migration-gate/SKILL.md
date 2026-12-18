---
name: lceda-migration-gate
description: 立创 EDA 软硬件约束迁移门禁的入口说明。硬件改版（换主控、挪引脚、换晶振）之后，想知道固件还成不成立、怎么跑、边界在哪时使用。读立创 EDA 专业版工程（.eprj3）的板级事实，核对固件的引脚/时钟/CAN 声明、板载晶振与旧板→新板变化，用确定性工具出 PASS / FAIL / PENDING；三十个案例可复现。
---

# 立创 EDA 软硬件约束迁移门禁

## 这一段在做什么

读真实立创 EDA 工程里的板级事实（引脚↔网络、主控型号、晶振），用确定性工具核对
型号、来源新鲜度、板载晶振、旧板→新板变化、引脚占用与复用、固件适配（引脚 + 时钟 + CAN）、
时钟树与 CAN 位时序、固件体积，输出 PASS / FAIL / PENDING。

三态语义是本项目的纪律：`PENDING` 与 `FAIL` 在放行上等价，**缺证据不得降级为 PASS**。
模型不参与任何一条计算，只能读工具输出。

## 怎么跑

```powershell
python tools/run_cases.py              # 跑全部案例，结果写进 cases/ACCEPTANCE.md
python tools/verify.py --skip-models   # 单元测试 + 案例验收（不需要任何密钥）
python tools/mutate.py                 # 变异自证：往输入里注入已知缺陷，有漏判时非零退出
python tools/recheck.py --all          # 复验对账：只有 constraints.json 变了吗，判决怎么变
python tools/repair.py --all           # 修复复验：在副本上改固件/约束，再跑门禁，给出差异
python tools/eval_cases.py --check     # 评测集 40 案（A–T + 20 变体）与真实门禁一致
python tools/predict_ledger.py --dry-run   # 预测台账题面规模，不调模型；跑评测见 README §7.3
python tools/eval_report.py --run runs/<ts>-eval   # 生成 EVAL.md（六张表）
python tools/gate.py --constraints cases/case_b_clock/constraints.json `
                     --old cases/case_b_clock/old_device.json `
                     --device devices/stm32f407vgt6.json
# 带新板事实时才会执行「旧板→新板变化」；没有 --new 时迁移结论恒为 PENDING
python tools/gate.py --constraints cases/case_i_board_change/constraints.json `
                     --old cases/case_i_board_change/old_device.json `
                     --new cases/case_i_board_change/new_board.json `
                     --elf hardware/epoch20/firmware/epoch_main.elf `
                     --device devices/stm32f407vet6.json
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
- 30 个案例里：22 个的板级事实来自立创 EDA 导出（A/E/F/G/H/L/M/Q/Y 纯导出；J/K 含 rev2 实导；I/AA 新板派生；N/R/T/U/V/W/Z/AC/AD 加合成改动）+ 1 个无旧板（O）+ 7 个纯合成夹具（B/C/D/P/S/X/AB，`_provenance.kind=synthetic`，只用来隔离判据逻辑）。
- 固件侧只认**能抽到的声明**：`.ioc` 的引脚 / `RCC.*` / `CAN1.*`，C 固件的引脚表 / `RCC_PLLCFGR` / `cfgr` 位段。抽不到时钟而约束声明了时钟 → PENDING；固件没声明 CAN → 只作提示。
- 板载晶振只认 `crystals` 里 MHz 级的值（`mcu.hse_hz` 只作手写夹具的退路）；给了 `--new` 时以**新板**晶振为准，新板没有记录 → PENDING，不退回旧板；多于一颗 MHz 级晶振或没有记录 → PENDING，不猜哪颗接在 OSC_IN 上。
- 修复只改临时副本，不改仓库里的案例与真实工程；体积超限、引脚冲突这类进 `human_eco`，不要硬凑「修好了」。
- 「旧板→新板变化」需要 `old_device.board_pins`（`enet_facts.py` 生成的完整表）与 `--new`；给了 `--new` 就必须写 `new_source`（缺 → PENDING），`--new` 读不出来 / 不是合法 JSON → 总判决 PENDING；没有新板就恒为 PENDING。**案例 I 的 rev2 是合成件**。
- 型号与板载晶振在给了 `--new` 时都读新板；型号错配仍会前置阻断。`new_source` 缺失/类型不符/摘要不符分别是 PENDING / FAIL / FAIL。
- 模型评测固定为 40 案（A–T 20 门禁 + 20 受控变体），每案每家 3 次、两模式、消融 320 次；四家完整（Kimi 2026-12-17 补跑后，1,280 条里失败只剩 MiniMax 37 + Kimi 2 条模型侧空响应）；模型只预测，ground truth 来自门禁，**预测不进判决**；评测不证明门禁本身正确（同源偏差），详见 `EVAL.md` 与 README §7.3。另有 `--rules-profile rules-v2` 小样本复核（独立 run，不并入主 1,280，见 `EVAL.md` §8）。**题面带答案线索，不是盲题**：`visible_input` 原样带 title/description 与 constraints 的 note/provenance；主表把未作答计入分母，已作答子集见 `EVAL.md` §1.4。
- 中断 / DMA / 外设实例映射**不在判据内**（缺带页码的数据源，见 PLAN §十五 N4-1）；跨主控时型号/晶振读新板，但引脚复用/外设实例映射仍只按 `pins_mapping` 与 ST 引脚能力表核对。
- 立创 EDA 读取端**不识别 `up`**（实测：打开本地工程会把客户端切到 half-offline），重建 `.eprj3` 必须用 `--flip-mode off`；online 不能作为 `mode switch` 目标，回到 online 需要重新登录。
- KiCad 导入链路保留作样例，不是主路径。

## 动手前先读

1. 仓库根目录 `AGENTS.md`
2. `docs/FORMAT-NOTES.md`（格式实测与复现命令）
3. `docs/DEVLOG.md`（做成了什么、拿什么证明、还差什么）

## 不要做的事

- 不要重写已有的 `fw_size` / `clock_tree` / `can_timing`
- 不要在没有来源的情况下补器件常数：`verified=false` 就只能出 PENDING
- 不要把讨论、方案、与开发无关的内容写进 git
