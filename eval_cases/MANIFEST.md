# 评测集 MANIFEST（40 = 20 门禁 + 20 受控变体）

> 本文件由 `python tools/eval_cases.py` 生成，**不要手改**；`python tools/eval_cases.py --check` 会重跑真实门禁并逐文件核对。
>
> 口径：A–T 固定 20 个门禁案例（U–AD 不进本轮评测集）+ 20 个受控变体；`expect` 的 ground truth 全部由真实 `gate.run` 计算，不手写。
>
> 契约：`eval_cases/` 下 40 个目录可直接作为 `python tools/predict_ledger.py --cases-dir eval_cases ...` 的输入；目录名 = case id；`case.json` 含 title/description/constraints/old/new/elf/device/expect，并带 `eval` 元数据（门禁 kind=gate；变体 kind=variant，含 source_case/change/notes）。

## 1. 40 个案例

| id | 来源 | 类别 | 改动（受控变量） | 预期判决 | 关键环节（非 PASS） |
| --- | --- | --- | --- | --- | --- |
| `case_a` | case_a | gate | —（薄封装：直接引用 cases/case_a 的原始输入） | **FAIL** | 型号一致性=FAIL；跳过 6 项 |
| `case_b_clock` | case_b_clock | gate | —（薄封装：直接引用 cases/case_b_clock 的原始输入） | **PASS** | 全 PASS |
| `case_c_size` | case_c_size | gate | —（薄封装：直接引用 cases/case_c_size 的原始输入） | **FAIL** | 型号一致性=PENDING；板载晶振=PENDING；引脚占用与复用=PENDING；固件适配性=PENDING；时钟与 CAN 位时序=PENDING；固件体积=FAIL |
| `case_d_fit` | case_d_fit | gate | —（薄封装：直接引用 cases/case_d_fit 的原始输入） | **PENDING** | 型号一致性=PENDING；板载晶振=PENDING；引脚占用与复用=PENDING；固件适配性=PENDING；时钟与 CAN 位时序=PENDING |
| `case_e_real_project` | case_e_real_project | gate | —（薄封装：直接引用 cases/case_e_real_project 的原始输入） | **PENDING** | 型号一致性=PENDING；引脚占用与复用=PENDING；固件适配性=PENDING；固件体积=PENDING |
| `case_f_pin_conflict` | case_f_pin_conflict | gate | —（薄封装：直接引用 cases/case_f_pin_conflict 的原始输入） | **FAIL** | 型号一致性=PENDING；引脚占用与复用=FAIL；固件适配性=FAIL；固件体积=PENDING |
| `case_g_real_hold` | case_g_real_hold | gate | —（薄封装：直接引用 cases/case_g_real_hold 的原始输入） | **PASS** | 全 PASS |
| `case_h_fw_can_mismatch` | case_h_fw_can_mismatch | gate | —（薄封装：直接引用 cases/case_h_fw_can_mismatch 的原始输入） | **FAIL** | 固件适配性=FAIL |
| `case_i_board_change` | case_i_board_change | gate | —（薄封装：直接引用 cases/case_i_board_change 的原始输入） | **FAIL** | 旧板→新板变化=FAIL |
| `case_j_real_rev2` | case_j_real_rev2 | gate | —（薄封装：直接引用 cases/case_j_real_rev2 的原始输入） | **FAIL** | 旧板→新板变化=FAIL；引脚占用与复用=FAIL |
| `case_k_real_rev2_declared` | case_k_real_rev2_declared | gate | —（薄封装：直接引用 cases/case_k_real_rev2_declared 的原始输入） | **PASS** | 全 PASS |
| `case_l_sample_point` | case_l_sample_point | gate | —（薄封装：直接引用 cases/case_l_sample_point 的原始输入） | **FAIL** | 固件适配性=FAIL |
| `case_m_crystal_mismatch` | case_m_crystal_mismatch | gate | —（薄封装：直接引用 cases/case_m_crystal_mismatch 的原始输入） | **FAIL** | 板载晶振=FAIL |
| `case_n_crystal_two` | case_n_crystal_two | gate | —（薄封装：直接引用 cases/case_n_crystal_two 的原始输入） | **PENDING** | 板载晶振=PENDING |
| `case_o_no_old_board` | case_o_no_old_board | gate | —（薄封装：直接引用 cases/case_o_no_old_board 的原始输入） | **PENDING** | 型号一致性=PENDING；旧板事实来源=PENDING；板载晶振=PENDING |
| `case_p_clock_overclock` | case_p_clock_overclock | gate | —（薄封装：直接引用 cases/case_p_clock_overclock 的原始输入） | **FAIL** | 固件适配性=FAIL；时钟与 CAN 位时序=FAIL |
| `case_q_sample_point_ok` | case_q_sample_point_ok | gate | —（薄封装：直接引用 cases/case_q_sample_point_ok 的原始输入） | **PASS** | 全 PASS |
| `case_r_pin_capability` | case_r_pin_capability | gate | —（薄封装：直接引用 cases/case_r_pin_capability 的原始输入） | **FAIL** | 引脚占用与复用=FAIL；固件适配性=FAIL |
| `case_s_size_exact` | case_s_size_exact | gate | —（薄封装：直接引用 cases/case_s_size_exact 的原始输入） | **PASS** | 全 PASS |
| `case_t_stale_source` | case_t_stale_source | gate | —（薄封装：直接引用 cases/case_t_stale_source 的原始输入） | **FAIL** | 旧板事实来源=FAIL |
| `var_b_ram_capacity_exact` | case_b_clock | variant | memory_budget.ram_bytes.capacity: null → 3072（= ELF 实占 RAM 3072 B） | **PASS** | 全 PASS |
| `var_b_flash_capacity_plus_one` | case_b_clock | variant | memory_budget.flash_bytes.capacity: 1048576 → 449（= 已用 448 + 1） | **PASS** | 全 PASS |
| `var_q_sample_target_88` | case_q_sample_point_ok | variant | clock_requirements.can_bit_timing.sample_point_pct: 87.5 → 88.0 | **PASS** | 全 PASS |
| `var_g_sample_target_57_5` | case_g_real_hold | variant | clock_requirements.can_bit_timing.sample_point_pct: null → 57.5（G 固件 1.ioc 实际 57.14%） | **PASS** | 全 PASS |
| `var_k_previous_pin` | case_k_real_rev2_declared | variant | pins_mapping 4 条声明各补 previous_pin=target_pin（PD1/PD0/PB12/PB6） | **PASS** | 全 PASS |
| `var_b_model_unverified` | case_b_clock | variant | target_mcu_model.verified: true → false | **PENDING** | 型号一致性=PENDING |
| `var_b_no_hse` | case_b_clock | variant | clock_requirements.hse_hz: 8000000 → null | **PENDING** | 板载晶振=PENDING；时钟与 CAN 位时序=PENDING |
| `var_b_no_pins_mapping` | case_b_clock | variant | pins_mapping: 4 条 → [] | **PENDING** | 引脚占用与复用=PENDING；固件适配性=PENDING |
| `var_g_no_elf` | case_g_real_hold | variant | case.json 的 elf: ../../hardware/epoch20/firmware/epoch_main.elf → null | **PENDING** | 固件体积=PENDING |
| `var_g_no_crystal_record` | case_g_real_hold | variant | old_device.crystals: [X1=25MHz] → []（且无 mcu.hse_hz） | **PENDING** | 板载晶振=PENDING |
| `var_g_new_board_old_pins_missing` | case_g_real_hold | variant | 新增 new_board（synthetic，引脚表取自 G 约束 board_pins）与 constraints.new_source；旧板 old_device 无 board_pins | **PENDING** | 旧板→新板变化=PENDING |
| `var_b_flash_over_one` | case_b_clock | variant | memory_budget.flash_bytes.capacity: 1048576 → 447（= 已用 448 − 1，超 1 字节） | **FAIL** | 固件体积=FAIL |
| `var_b_ram_over` | case_b_clock | variant | memory_budget.ram_bytes.capacity: null → 2048（实占 RAM 3072 B） | **FAIL** | 固件体积=FAIL |
| `var_b_apb1_div2` | case_b_clock | variant | clock_requirements.apb1_prescaler: 4 → 2 | **FAIL** | 固件适配性=FAIL；时钟与 CAN 位时序=FAIL |
| `var_b_pll_source_hsi` | case_b_clock | variant | clock_requirements.pll.source: HSE → HSI（其余 PLL/分频参数不变） | **FAIL** | 时钟与 CAN 位时序=FAIL |
| `var_q_sample_target_75` | case_q_sample_point_ok | variant | clock_requirements.can_bit_timing.sample_point_pct: 87.5 → 75.0 | **FAIL** | 固件适配性=FAIL |
| `var_f_pin_duplicate` | case_f_pin_conflict | variant | pins_mapping 中 CAN1_RX.target_pin: PB8 → PD1（与 CAN1_TX 同脚） | **FAIL** | 型号一致性=PENDING；引脚占用与复用=FAIL；固件适配性=FAIL；固件体积=PENDING |
| `var_k_only_one_declared` | case_k_real_rev2_declared | variant | pins_mapping: 4 条 → 仅保留 CAN1_TX（PD1）1 条 | **FAIL** | 旧板→新板变化=FAIL |
| `var_k_wrong_board_net` | case_k_real_rev2_declared | variant | pins_mapping 中 CAN1_TX.board_net: CAN_2_TX → CAN_1_TX（旧网络名） | **FAIL** | 旧板→新板变化=FAIL；引脚占用与复用=FAIL |
| `var_g_hse_8mhz` | case_g_real_hold | variant | clock_requirements.hse_hz: 25000000 → 8000000；clock_requirements.pll.m: 25 → 8 | **FAIL** | 板载晶振=FAIL；固件适配性=FAIL |

## 2. 分布统计

### 2.1 总判决分布

| 类别 | PASS | FAIL | PENDING | 合计 |
| --- | ---: | ---: | ---: | ---: |
| 门禁 A–T | 5 | 11 | 4 | 20 |
| 变体 | 5 | 9 | 6 | 20 |
| **合计** | **10** | **20** | **10** | **40** |
| 目标（PLAN §19.3 / §20.5） | 10 | 20 | 10 | 40 |

分布校验：**通过**（总 40 = 门禁 20 + 变体 20；PASS/FAIL/PENDING 各 ≥10 且达到固定目标 10/20/10；变体固定 5/9/6；不达标时 `eval_cases.py` 非零退出）。

### 2.2 按来源（变体派生自哪个门禁案例）

| 源案例 | 门禁 | 变体数 | 变体 PASS | 变体 FAIL | 变体 PENDING | 变体 id |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| case_a | 1 | 0 | 0 | 0 | 0 | — |
| case_b_clock | 1 | 9 | 2 | 4 | 3 | `var_b_ram_capacity_exact`、`var_b_flash_capacity_plus_one`、`var_b_model_unverified`、`var_b_no_hse`、`var_b_no_pins_mapping`、`var_b_flash_over_one`、`var_b_ram_over`、`var_b_apb1_div2`、`var_b_pll_source_hsi` |
| case_c_size | 1 | 0 | 0 | 0 | 0 | — |
| case_d_fit | 1 | 0 | 0 | 0 | 0 | — |
| case_e_real_project | 1 | 0 | 0 | 0 | 0 | — |
| case_f_pin_conflict | 1 | 1 | 0 | 1 | 0 | `var_f_pin_duplicate` |
| case_g_real_hold | 1 | 5 | 1 | 1 | 3 | `var_g_sample_target_57_5`、`var_g_no_elf`、`var_g_no_crystal_record`、`var_g_new_board_old_pins_missing`、`var_g_hse_8mhz` |
| case_h_fw_can_mismatch | 1 | 0 | 0 | 0 | 0 | — |
| case_i_board_change | 1 | 0 | 0 | 0 | 0 | — |
| case_j_real_rev2 | 1 | 0 | 0 | 0 | 0 | — |
| case_k_real_rev2_declared | 1 | 3 | 1 | 2 | 0 | `var_k_previous_pin`、`var_k_only_one_declared`、`var_k_wrong_board_net` |
| case_l_sample_point | 1 | 0 | 0 | 0 | 0 | — |
| case_m_crystal_mismatch | 1 | 0 | 0 | 0 | 0 | — |
| case_n_crystal_two | 1 | 0 | 0 | 0 | 0 | — |
| case_o_no_old_board | 1 | 0 | 0 | 0 | 0 | — |
| case_p_clock_overclock | 1 | 0 | 0 | 0 | 0 | — |
| case_q_sample_point_ok | 1 | 2 | 1 | 1 | 0 | `var_q_sample_target_88`、`var_q_sample_target_75` |
| case_r_pin_capability | 1 | 0 | 0 | 0 | 0 | — |
| case_s_size_exact | 1 | 0 | 0 | 0 | 0 | — |
| case_t_stale_source | 1 | 0 | 0 | 0 | 0 | — |

变体源里，真实工程/实导旧板（_provenance.kind=project，源案例 G/K/Q/F 等）11 个；合成夹具旧板（kind=synthetic，源案例 B）9 个。

### 2.3 按环节 FAIL / PENDING 覆盖（40 个案例；只统计实际执行的环节）

PLAN §19.3 目标：八个环节每个至少 5 次 FAIL 与 5 次 PENDING。下表列出实测覆盖、案例清单与缺口；达不到的项见 §2.4，不做凑数变体。

| 环节 | FAIL 数 | FAIL 案例 | PENDING 数 | PENDING 案例 | FAIL 缺口 | PENDING 缺口 |
| --- | ---: | --- | ---: | --- | ---: | ---: |
| 型号一致性 | 1 | case_a | 7 | case_c_size、case_d_fit、case_e_real_project、case_f_pin_conflict、case_o_no_old_board、var_b_model_unverified、var_f_pin_duplicate | 4 | — |
| 旧板事实来源 | 1 | case_t_stale_source | 1 | case_o_no_old_board | 4 | 4 |
| 板载晶振 | 2 | case_m_crystal_mismatch、var_g_hse_8mhz | 6 | case_c_size、case_d_fit、case_n_crystal_two、case_o_no_old_board、var_b_no_hse、var_g_no_crystal_record | 3 | — |
| 旧板→新板变化 | 4 | case_i_board_change、case_j_real_rev2、var_k_only_one_declared、var_k_wrong_board_net | 1 | var_g_new_board_old_pins_missing | 1 | 4 |
| 引脚占用与复用 | 5 | case_f_pin_conflict、case_j_real_rev2、case_r_pin_capability、var_f_pin_duplicate、var_k_wrong_board_net | 4 | case_c_size、case_d_fit、case_e_real_project、var_b_no_pins_mapping | — | 1 |
| 固件适配性 | 9 | case_f_pin_conflict、case_h_fw_can_mismatch、case_l_sample_point、case_p_clock_overclock、case_r_pin_capability、var_b_apb1_div2、var_q_sample_target_75、var_f_pin_duplicate、var_g_hse_8mhz | 4 | case_c_size、case_d_fit、case_e_real_project、var_b_no_pins_mapping | — | 1 |
| 时钟与 CAN 位时序 | 3 | case_p_clock_overclock、var_b_apb1_div2、var_b_pll_source_hsi | 3 | case_c_size、case_d_fit、var_b_no_hse | 2 | 2 |
| 固件体积 | 3 | case_c_size、var_b_flash_over_one、var_b_ram_over | 4 | case_e_real_project、case_f_pin_conflict、var_g_no_elf、var_f_pin_duplicate | 2 | 1 |

### 2.4 覆盖缺口（未达「8 环节各 ≥5 FAIL 与 ≥5 PENDING」的项）

**FAIL 缺口**：型号一致性 1/5；旧板事实来源 1/5；板载晶振 2/5；旧板→新板变化 4/5；时钟与 CAN 位时序 3/5；固件体积 3/5。达到 5 的：引脚占用与复用 5/5、固件适配性 9/5

**PENDING 缺口**：旧板事实来源 1/5；旧板→新板变化 1/5；引脚占用与复用 4/5；固件适配性 4/5；时钟与 CAN 位时序 3/5；固件体积 4/5。达到 5 的：型号一致性 7/5、板载晶振 6/5

结构性原因（不是漏写，是 40 例口径的上限）：

1. **型号一致性 FAIL** 在 A–T 里只有门禁 A（型号错配会跳过后续全部环节）；**旧板事实来源 FAIL** 只有门禁 T。再各加 4 个同类变体只会重复同一形状（A 连 6 个环节都跳过），挤掉引脚/晶振/时钟/体积/变化等不同分支，因此未凑数。
2. **旧板→新板变化** 只在给了新板事实时执行；A–T 里只有 I/J/K 带 `new_board`。变体坚持「1 个主要变量」：K 的两个 FAIL 变体 + 门禁 I/J 共 4 例；再派生「K 的 rev2 新板多改一处」与门禁 I 形状重复，未加。
3. **PENDING 侧**：A–T 已有 4 例；6 个 PENDING 变体各只改 1 个主要变量，通常只让 1–2 个环节 PENDING。本集共 30 个「环节-PENDING」命中，要让 8 个环节各 ≥5 次需要 ≥40 个命中——40 例上限下不现实；优先保证每类 PENDING 的精确归属（型号/来源/晶振/引脚/固件/时钟/体积/变化）都至少有一例。
4. **本轮口径外**（U–AD 门禁案例有、但不进评测集）：旧板来源类型不一致（V）、新板快照过期（W）、新板来源类型不一致（AA）、RTC-only 晶振（Z）、`mcu.hse_hz` 退路（AD）、采样点刚出容差 88.5（Y）、只声明 2/4（AC）、声明网络写错（U）。其中 U 的同类由 `var_k_wrong_board_net` 覆盖，X 由 `var_b_ram_over` 覆盖，AB 由 `var_b_flash_over_one` 覆盖；其余留在门禁验收表，不混入本轮评测集。

## 3. 相对建议清单的偏差与构造说明（均已用真实 gate.run 实跑确认）

| 建议项 | 实际处理 | 实测依据 |
| --- | --- | --- |
| B 采样点目标=75（建议 固件 FAIL） | 改用 Q 的 fw.ioc（85.71%）+ 目标 75 → `var_q_sample_target_75`（固件 FAIL、时钟 PASS） | B 的固件 examples/f407_minimal/main.c 不声明 CAN 配置，`_compare_can` 只提示不比对；实测 B + 目标 75 → PASS（六项全 PASS） |
| B CAN 波特率目标=250000（建议 固件 FAIL） | 不单设变体；该形状由门禁 H（1.ioc 1Mbps vs 目标 500k，固件 FAIL / 时钟 PASS）覆盖 | 实测 B + 250000 → PASS（同上，固件无 CAN 配置） |
| E 或 F 派生新板未声明变化（建议 变化 FAIL） | 归入 PENDING 组：`var_g_new_board_old_pins_missing`（G + 合成新板，旧板无 board_pins） | E/F/G 的 `old_device.board_pins` 为空（实测 0 条）；给 F 加新板实测为「旧板→新板变化 PENDING + 引脚/固件 FAIL」，不是「变化 FAIL」 |
| D 型号未核实+Flash 超限（建议 FAIL 优先于 PENDING） | 不单设；改用 `var_b_ram_over` 补 RAM 超限分支 | 门禁 C 已是「型号 PENDING + 体积 FAIL → 总 FAIL」；D 组合实测形状与 C 完全相同（5 项 PENDING + 体积 FAIL），重复；RAM 分支此前 0 覆盖 |
| G 加 sample_point 目标 85.0（固件 85.71） | 改为 G + 目标 57.5（G 固件 57.14%）→ PASS（`var_g_sample_target_57_5`） | G 的真实固件是 hardware/epoch20/firmware/1.ioc（57.14%）；85.71% 是 Q 的 fw.ioc（BS1=5TQ/BS2=1TQ）。85.71% 的容差内/外由 Q、`var_q_sample_target_88`、`var_q_sample_target_75` 覆盖 |
| G hse_hz 改成 8MHz（建议 晶振+固件 FAIL） | 同时把 PLLM 25→8（`var_g_hse_8mhz`：晶振+固件 FAIL、时钟 PASS） | 只改 hse_hz 实测为 晶振+固件+时钟 三 FAIL（8MHz/25 使 VCO 输入 0.32MHz 越界、PLL48 也偏）；配套 PLLM=8 才是「设计按 8MHz 晶振」的自洽构造，并与门禁 M 互补 |
| B 去掉 firmware（建议 固件 PENDING） | 不单设；改用 `var_g_new_board_old_pins_missing` 覆盖变化 PENDING（原为 0 例） | 无固件的「固件 PENDING」已由门禁 E/F 覆盖；变化 PENDING 在 A–T 中为 0 |
| F 引脚冲突/能力（建议 引脚 FAIL） | 门禁 F 已覆盖占用网络、R 已覆盖能力不支持；变体改用「CAN1_RX 也指到 PD1」覆盖 check_pins 的重复引脚分支（`var_f_pin_duplicate`） | 实测引脚 FAIL（PD1 同时分配给 CAN1_TX 与 CAN1_RX）+ 固件 FAIL；碰撞类型与 F/R 不同 |
| 其余按建议 | PASS：B RAM=实占 3072、B Flash=已用+1、Q 采样点目标 88.0、K 补 previous_pin；PENDING：B 只缺型号核实 / 只缺 HSE / 去掉 pins_mapping、G 删 ELF / 删晶振记录；FAIL：B Flash=447、B RAM=2048、B APB1=/2、Q 采样点目标 75、K 只声明 1/4、K 错 board_net | 新增 `var_b_pll_source_hsi`（仅时钟 FAIL、固件/晶振 PASS），补「时钟 FAIL 而固件 PASS」的隔离形状 |

## 4. 复现与契约

- 生成（幂等，只写有变化的文件）：`python tools/eval_cases.py`
- 校验（重跑真实 gate.run 并逐文件比对，不写文件；不通过非零退出）：`python tools/eval_cases.py --check`
- 强制重建（清空 eval_cases/ 后重来）：`python tools/eval_cases.py --force`
- 单元测试：`python -m pytest tests/test_eval_cases.py -q`
- 作为模型评测输入：`python tools/predict_ledger.py --cases-dir eval_cases ...`；目录名 = case id，可直接按同一 id 断点续跑。
- 门禁封装目录名与 `cases/` 下 id 完全一致（20 个 A–T）；变体 id 均为 `var_*`，不与 A–T 冲突。
- 变体目录：`constraints.json` 是受控改动后的副本；只有确实改动旧板/新板事实时才在本目录放 `old_device.json` / `new_board.json`（当前：`var_g_no_crystal_record` 带 old_device.json；`var_g_new_board_old_pins_missing` 带 new_board.json）；未改动的 old/new/elf/firmware 一律用相对路径指回 `cases/`、`hardware/` 或 `examples/`。
- `expect` 结构：`verdict` + `stages`（**所有非 skipped 环节**）+ `skipped`（被跳过的环节名，仅当有）。ground truth 由 `gate.run` 计算；`eval_cases.py` 另用内置的变体设计意图（verdict + 非 PASS 环节）做断言，gate 行为漂移时非零退出。
- 门禁封装的 `expect` 与 `cases/<id>/case.json` 的 expect 交叉核对；A–T 若改判，脚本会报错提醒同步。
- 题面口径：门禁封装 `title`/`description` 原样保留自 `cases/`（其中部分原描述本身写了预期判决/行为，与现有门禁案例基线一致）；变体的 `title`/`description` 只描述受控改动、**不写预期判决**，`eval.notes`（含设计意图与理由）不进入模型可见输入（`predict_ledger.visible_input` 只带 id/title/description）。
- 本轮口径：固定 A–T 20 个门禁案例；U–AD 不进评测集（虽然它们已在 cases/ 里）。
