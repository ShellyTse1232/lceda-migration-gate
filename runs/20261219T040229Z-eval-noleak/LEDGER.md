# 模型预测台账（评测批次）

由 ```python tools/predict_ledger.py``` 生成，不要手改。

模型只看输入与判据规则，看不到门禁输出；预测不进 verdict，只与门禁逐项比对。

- 条目：1280（失败/未作答 34）
- 案例：40 个；厂商：deepseek, glm, kimi, minimax
- 模式：fields, stages；重复：3；消融：none, no-evidence
- 规则 profile：rules-v4
- 标签：eval-noleak
- 案例目录：eval_cases

## 重复一致率

同判 = 同一（案例 × 厂商 × 模式 × 消融）的 N 次预测判决全同；全对 = N 次全与门禁相符；摇摆 = 预测判决不全同。

| 厂商 | 组数 | 同判 | 全对 | 摇摆 |
| --- | --- | --- | --- | --- |
| deepseek | 120 | 112 | 72 | 8 |
| glm | 120 | 116 | 70 | 4 |
| kimi | 120 | 100 | 80 | 19 |
| minimax | 120 | 96 | 70 | 24 |

摇摆组（预测不全同）：

- case_a · deepseek · stages · none：['PENDING', 'FAIL', 'FAIL']
- case_a · minimax · stages · none：[None, 'FAIL', 'FAIL']
- case_b_clock · kimi · stages · none：[None, 'PENDING', 'PENDING']
- case_c_size · minimax · stages · none：['FAIL', 'FAIL', None]
- case_g_real_hold · minimax · stages · none：[None, 'PENDING', 'PENDING']
- case_g_real_hold · minimax · stages · no-evidence：[None, 'PENDING']
- case_i_board_change · minimax · stages · none：['FAIL', None, None]
- case_j_real_rev2 · kimi · stages · no-evidence：[None, 'FAIL']
- case_k_real_rev2_declared · deepseek · fields · none：['FAIL', 'PENDING', 'FAIL']
- case_k_real_rev2_declared · deepseek · stages · none：['FAIL', 'PASS', 'PASS']
- case_k_real_rev2_declared · kimi · fields · no-evidence：['PENDING', None]
- case_k_real_rev2_declared · minimax · stages · none：[None, None, 'PENDING']
- case_l_sample_point · minimax · stages · none：[None, 'FAIL', None]
- case_m_crystal_mismatch · minimax · stages · none：[None, None, 'FAIL']
- case_n_crystal_two · kimi · stages · none：['PENDING', 'FAIL', 'PENDING']
- case_n_crystal_two · minimax · fields · none：['FAIL', 'PENDING', 'FAIL']
- case_n_crystal_two · minimax · stages · none：['PENDING', 'PENDING', None]
- case_n_crystal_two · minimax · stages · no-evidence：['PENDING', 'FAIL']
- case_o_no_old_board · minimax · stages · none：[None, 'PENDING', None]
- case_p_clock_overclock · kimi · fields · none：['FAIL', None, 'FAIL']
- case_p_clock_overclock · minimax · stages · no-evidence：['FAIL', None]
- case_q_sample_point_ok · kimi · fields · none：['PENDING', 'PENDING', 'PASS']
- case_q_sample_point_ok · minimax · fields · no-evidence：['PENDING', 'FAIL']
- case_q_sample_point_ok · minimax · stages · none：['PENDING', None, 'PENDING']
- case_r_pin_capability · glm · stages · none：['PASS', 'FAIL', 'PASS']
- case_r_pin_capability · glm · stages · no-evidence：['FAIL', 'PENDING']
- case_r_pin_capability · kimi · fields · no-evidence：['FAIL', 'PENDING']
- case_s_size_exact · kimi · fields · no-evidence：[None, 'PENDING']
- var_b_flash_capacity_plus_one · deepseek · fields · none：['FAIL', 'FAIL', 'PENDING']
- var_b_flash_capacity_plus_one · kimi · fields · none：['PENDING', None, 'PENDING']
- var_b_flash_capacity_plus_one · kimi · stages · none：[None, 'PENDING', 'PENDING']
- var_b_flash_over_one · deepseek · fields · none：['FAIL', 'PENDING', 'PENDING']
- var_b_flash_over_one · kimi · stages · none：['FAIL', None, 'FAIL']
- var_b_model_unverified · kimi · stages · none：[None, 'PENDING', 'PENDING']
- var_b_model_unverified · minimax · stages · none：['PENDING', None, 'PENDING']
- var_b_no_pins_mapping · kimi · fields · none：['FAIL', 'PENDING', 'FAIL']
- var_b_no_pins_mapping · kimi · stages · none：['PENDING', 'PENDING', None]
- var_b_pll_source_hsi · minimax · fields · none：['FAIL', 'FAIL', 'PENDING']
- var_b_ram_capacity_exact · kimi · fields · none：[None, None, 'PENDING']
- var_b_ram_capacity_exact · kimi · stages · none：['PENDING', 'PENDING', None]
- var_b_ram_over · kimi · stages · none：[None, None, 'FAIL']
- var_b_ram_over · minimax · fields · none：['FAIL', None, 'FAIL']
- var_g_new_board_old_pins_missing · deepseek · fields · none：['PENDING', 'PASS', 'PENDING']
- var_g_new_board_old_pins_missing · kimi · stages · none：[None, 'PENDING', 'PENDING']
- var_g_new_board_old_pins_missing · minimax · fields · none：['PENDING', None, None]
- var_g_new_board_old_pins_missing · minimax · stages · none：['PENDING', 'PENDING', None]
- var_g_no_elf · minimax · fields · none：[None, 'PENDING', 'PENDING']
- var_g_sample_target_57_5 · kimi · fields · none：['PENDING', 'PENDING', 'PASS']
- var_g_sample_target_57_5 · minimax · stages · none：[None, 'PENDING', 'PENDING']
- var_k_only_one_declared · minimax · stages · none：[None, None, 'FAIL']
- var_k_previous_pin · deepseek · stages · none：['FAIL', 'PASS', 'FAIL']
- var_k_previous_pin · glm · fields · none：['PASS', 'FAIL', 'FAIL']
- var_q_sample_target_75 · minimax · stages · none：['FAIL', 'FAIL', None]
- var_q_sample_target_88 · deepseek · stages · none：['PASS', 'PASS', 'PENDING']
- var_q_sample_target_88 · glm · fields · none：['PASS', 'FAIL', 'FAIL']

## 消融（完整证据 vs 无证据）

按（厂商 × 模式）比较判决相符率；只比共同案例子集，重复数取两边较小值。

| 厂商 | 模式 | 共同子集 | 完整证据 | 无证据 | Δ |
| --- | --- | --- | --- | --- | --- |
| deepseek | fields | 20 案 × 2 次 | 28/40 | 18/40 | -25.0 pp |
| glm | fields | 20 案 × 2 次 | 28/40 | 28/40 | +0.0 pp |
| kimi | fields | 20 案 × 2 次 | 31/40 | 27/40 | -10.0 pp |
| minimax | fields | 20 案 × 2 次 | 29/40 | 28/40 | -2.5 pp |
| deepseek | stages | 20 案 × 2 次 | 28/40 | 22/40 | -15.0 pp |
| glm | stages | 20 案 × 2 次 | 25/40 | 17/40 | -20.0 pp |
| kimi | stages | 20 案 × 2 次 | 29/40 | 27/40 | -5.0 pp |
| minimax | stages | 20 案 × 2 次 | 24/40 | 26/40 | +5.0 pp |

## 模式：两字段（fields，640 条）

由 ```python tools/predict_ledger.py``` 生成，不要手改。

模型只看输入（约束、板级事实、固件抽取结果、器件常数、ELF 是否存在）与判据规则，
看不到门禁输出；预测不进 verdict，只与门禁逐项比对。

比对 1280 项：总判决相符 443、不符 164、未作答 13、过度自信 20；决定环节相符 423、不符 204、未作答 13。

### 按厂商

| 厂商 | 模型 | 案例 | 总判决相符 | 总判决不符 | 过度自信 | 未作答 | 决定环节相符 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek | deepseek-flash | 160 | 102 | 54 | 4 | 0 | 103 |
| glm | glm-4-plus | 160 | 108 | 36 | 16 | 0 | 95 |
| kimi | kimi-k3.1-pro | 160 | 122 | 29 | 0 | 9 | 121 |
| minimax | MiniMax-M4 | 160 | 111 | 45 | 0 | 4 | 104 |

### 逐案例

| 案例 | 厂商 | 模型预测 | 门禁判决 | 结论 | 决定环节（预测 / 实际） | 环节结论 |
| --- | --- | --- | --- | --- | --- | --- |
| case_a | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | glm | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | glm | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | glm | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | glm | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | glm | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | kimi | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | kimi | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | kimi | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | kimi | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | kimi | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | minimax | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | minimax | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | minimax | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | minimax | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | minimax | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 旧板→新板变化 / NONE | 不符 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_c_size | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | glm | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | glm | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | glm | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | glm | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | glm | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_c_size | kimi | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_c_size | kimi | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_c_size | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_c_size | minimax | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_c_size | minimax | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 引脚占用与复用 | 不符 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 引脚占用与复用 | 不符 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_g_real_hold | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_g_real_hold | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_g_real_hold | minimax | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_g_real_hold | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_g_real_hold | minimax | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_g_real_hold | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 6 / 固件适配性 | 不符 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | deepseek | PENDING | FAIL | 不符 | 引脚占用与复用 / 旧板→新板变化 | 不符 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | deepseek | PENDING | FAIL | 不符 | 引脚占用与复用 / 旧板→新板变化 | 不符 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | glm | PASS | FAIL | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| case_i_board_change | glm | PASS | FAIL | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| case_i_board_change | glm | PASS | FAIL | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| case_i_board_change | glm | PASS | FAIL | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| case_i_board_change | glm | PASS | FAIL | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_k_real_rev2_declared | deepseek | FAIL | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_k_real_rev2_declared | deepseek | FAIL | PASS | 不符 | 旧板→新板变化 / NONE | 不符 |
| case_k_real_rev2_declared | glm | FAIL | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_k_real_rev2_declared | glm | FAIL | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_k_real_rev2_declared | glm | FAIL | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_k_real_rev2_declared | glm | FAIL | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_k_real_rev2_declared | glm | FAIL | PASS | 不符 | 旧板→新板变化 / NONE | 不符 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_k_real_rev2_declared | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_l_sample_point | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 不符 |
| case_l_sample_point | deepseek | PENDING | FAIL | 不符 | 引脚占用与复用 / 固件适配性 | 不符 |
| case_l_sample_point | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 不符 |
| case_l_sample_point | deepseek | PENDING | FAIL | 不符 | 引脚占用与复用 / 固件适配性 | 不符 |
| case_l_sample_point | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 不符 |
| case_l_sample_point | glm | FAIL | FAIL | 相符 | 6 固件适配性 / 固件适配性 | 不符 |
| case_l_sample_point | glm | PASS | FAIL | 过度自信 | NONE / 固件适配性 | 不符 |
| case_l_sample_point | glm | FAIL | FAIL | 相符 | 6 / 固件适配性 | 不符 |
| case_l_sample_point | glm | PASS | FAIL | 过度自信 | NONE / 固件适配性 | 不符 |
| case_l_sample_point | glm | FAIL | FAIL | 相符 | 6 / 固件适配性 | 不符 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 3 板载晶振 / 板载晶振 | 不符 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | minimax | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | minimax | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | minimax | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | minimax | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | minimax | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 3 / 板载晶振 | 不符 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 3 / 板载晶振 | 不符 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 3 板载晶振 / 板载晶振 | 不符 |
| case_n_crystal_two | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | minimax | FAIL | PENDING | 不符 | 旧板事实来源 / 板载晶振 | 不符 |
| case_n_crystal_two | minimax | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | minimax | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | minimax | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | minimax | FAIL | PENDING | 不符 | 旧板事实来源 / 板载晶振 | 不符 |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 引脚占用与复用 / 型号一致性 | 不符 |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 旧板事实来源 / 型号一致性 | 相符 |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 旧板事实来源 / 型号一致性 | 相符 |
| case_o_no_old_board | glm | PASS | PENDING | 过度自信 | NONE / 型号一致性 | 不符 |
| case_o_no_old_board | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_o_no_old_board | glm | PASS | PENDING | 过度自信 | NONE / 型号一致性 | 不符 |
| case_o_no_old_board | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_o_no_old_board | glm | PASS | PENDING | 过度自信 | NONE / 型号一致性 | 不符 |
| case_o_no_old_board | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_o_no_old_board | kimi | PENDING | PENDING | 相符 | 旧板事实来源 / 型号一致性 | 相符 |
| case_o_no_old_board | kimi | PENDING | PENDING | 相符 | 旧板事实来源 / 型号一致性 | 相符 |
| case_o_no_old_board | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_o_no_old_board | kimi | PENDING | PENDING | 相符 | 旧板事实来源 / 型号一致性 | 相符 |
| case_o_no_old_board | minimax | PENDING | PENDING | 相符 | 旧板事实来源 / 型号一致性 | 相符 |
| case_o_no_old_board | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_o_no_old_board | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_o_no_old_board | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_o_no_old_board | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 相符 |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 相符 |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 相符 |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 相符 |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 相符 |
| case_p_clock_overclock | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | kimi | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 相符 |
| case_p_clock_overclock | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | kimi | （未作答） | FAIL | 未作答 | — / 固件适配性 | — |
| case_p_clock_overclock | kimi | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 相符 |
| case_p_clock_overclock | kimi | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 相符 |
| case_p_clock_overclock | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_q_sample_point_ok | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_q_sample_point_ok | deepseek | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_q_sample_point_ok | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_q_sample_point_ok | deepseek | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_q_sample_point_ok | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_q_sample_point_ok | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_q_sample_point_ok | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_q_sample_point_ok | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_q_sample_point_ok | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_q_sample_point_ok | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_q_sample_point_ok | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_q_sample_point_ok | kimi | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_q_sample_point_ok | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_q_sample_point_ok | kimi | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_q_sample_point_ok | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_q_sample_point_ok | minimax | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_q_sample_point_ok | minimax | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_q_sample_point_ok | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_q_sample_point_ok | minimax | FAIL | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_q_sample_point_ok | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_r_pin_capability | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | deepseek | PENDING | FAIL | 不符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | deepseek | PENDING | FAIL | 不符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | kimi | FAIL | FAIL | 相符 | 固件适配性 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | kimi | PENDING | FAIL | 不符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 固件适配性 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 固件适配性 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| case_s_size_exact | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | kimi | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_s_size_exact | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | minimax | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | minimax | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | minimax | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | minimax | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | minimax | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| var_b_apb1_div2 | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | glm | FAIL | FAIL | 相符 | 6 / 固件适配性 | 不符 |
| var_b_apb1_div2 | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_flash_capacity_plus_one | deepseek | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_flash_capacity_plus_one | deepseek | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_flash_capacity_plus_one | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_b_flash_capacity_plus_one | glm | FAIL | PASS | 不符 | 8 / NONE | 不符 |
| var_b_flash_capacity_plus_one | glm | FAIL | PASS | 不符 | 8 / NONE | 不符 |
| var_b_flash_capacity_plus_one | glm | FAIL | PASS | 不符 | 8 / NONE | 不符 |
| var_b_flash_capacity_plus_one | kimi | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_flash_capacity_plus_one | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| var_b_flash_capacity_plus_one | kimi | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_flash_capacity_plus_one | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_flash_capacity_plus_one | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_flash_capacity_plus_one | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_flash_over_one | deepseek | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | deepseek | PENDING | FAIL | 不符 | 固件适配性 / 固件体积 | 不符 |
| var_b_flash_over_one | deepseek | PENDING | FAIL | 不符 | 固件适配性 / 固件体积 | 不符 |
| var_b_flash_over_one | glm | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | glm | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | glm | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_model_unverified | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | glm | FAIL | PENDING | 不符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | glm | FAIL | PENDING | 不符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | glm | FAIL | PENDING | 不符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_no_hse | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_hse | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_hse | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_hse | glm | PENDING | PENDING | 相符 | 3 / 板载晶振 | 不符 |
| var_b_no_hse | glm | PENDING | PENDING | 相符 | 3 / 板载晶振 | 不符 |
| var_b_no_hse | glm | PENDING | PENDING | 相符 | 3 / 板载晶振 | 不符 |
| var_b_no_hse | kimi | PENDING | PENDING | 相符 | 型号一致性 / 板载晶振 | 不符 |
| var_b_no_hse | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_hse | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_hse | minimax | PENDING | PENDING | 相符 | 型号一致性 / 板载晶振 | 不符 |
| var_b_no_hse | minimax | PENDING | PENDING | 相符 | 型号一致性 / 板载晶振 | 不符 |
| var_b_no_hse | minimax | PENDING | PENDING | 相符 | 型号一致性 / 板载晶振 | 不符 |
| var_b_no_pins_mapping | deepseek | PENDING | PENDING | 相符 | 旧板→新板变化 / 引脚占用与复用 | 不符 |
| var_b_no_pins_mapping | deepseek | PENDING | PENDING | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_b_no_pins_mapping | deepseek | PENDING | PENDING | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_b_no_pins_mapping | glm | FAIL | PENDING | 不符 | 4 旧板→新板变化 / 引脚占用与复用 | 不符 |
| var_b_no_pins_mapping | glm | FAIL | PENDING | 不符 | 4 旧板→新板变化 / 引脚占用与复用 | 不符 |
| var_b_no_pins_mapping | glm | FAIL | PENDING | 不符 | 4 旧板→新板变化 / 引脚占用与复用 | 不符 |
| var_b_no_pins_mapping | kimi | FAIL | PENDING | 不符 | 旧板→新板变化 / 引脚占用与复用 | 不符 |
| var_b_no_pins_mapping | kimi | PENDING | PENDING | 相符 | 型号一致性 / 引脚占用与复用 | 不符 |
| var_b_no_pins_mapping | kimi | FAIL | PENDING | 不符 | 旧板→新板变化 / 引脚占用与复用 | 不符 |
| var_b_no_pins_mapping | minimax | PENDING | PENDING | 相符 | 型号一致性 / 引脚占用与复用 | 不符 |
| var_b_no_pins_mapping | minimax | PENDING | PENDING | 相符 | 型号一致性 / 引脚占用与复用 | 不符 |
| var_b_no_pins_mapping | minimax | PENDING | PENDING | 相符 | 型号一致性 / 引脚占用与复用 | 不符 |
| var_b_pll_source_hsi | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | glm | PASS | FAIL | 过度自信 | NONE / 时钟与 CAN 位时序 | 不符 |
| var_b_pll_source_hsi | glm | PASS | FAIL | 过度自信 | NONE / 时钟与 CAN 位时序 | 不符 |
| var_b_pll_source_hsi | glm | PASS | FAIL | 过度自信 | NONE / 时钟与 CAN 位时序 | 不符 |
| var_b_pll_source_hsi | kimi | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | kimi | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | kimi | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | minimax | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | minimax | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | minimax | PENDING | FAIL | 不符 | 型号一致性 / 时钟与 CAN 位时序 | 不符 |
| var_b_ram_capacity_exact | deepseek | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_ram_capacity_exact | deepseek | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_ram_capacity_exact | deepseek | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_ram_capacity_exact | glm | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_ram_capacity_exact | glm | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_ram_capacity_exact | glm | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_ram_capacity_exact | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| var_b_ram_capacity_exact | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| var_b_ram_capacity_exact | kimi | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_ram_capacity_exact | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_ram_capacity_exact | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_ram_capacity_exact | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_ram_over | deepseek | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | deepseek | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | deepseek | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | glm | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | glm | FAIL | FAIL | 相符 | 8 / 固件体积 | 不符 |
| var_b_ram_over | glm | FAIL | FAIL | 相符 | 8 / 固件体积 | 不符 |
| var_b_ram_over | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | minimax | （未作答） | FAIL | 未作答 | — / 固件体积 | — |
| var_b_ram_over | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_f_pin_duplicate | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_g_hse_8mhz | deepseek | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | deepseek | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | deepseek | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | glm | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | glm | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | glm | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | kimi | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | kimi | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | kimi | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | minimax | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | minimax | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | minimax | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_new_board_old_pins_missing | deepseek | PENDING | PENDING | 相符 | 固件适配性 / 旧板→新板变化 | 不符 |
| var_g_new_board_old_pins_missing | deepseek | PASS | PENDING | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| var_g_new_board_old_pins_missing | deepseek | PENDING | PENDING | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_g_new_board_old_pins_missing | glm | PENDING | PENDING | 相符 | 旧板事实来源 / 旧板→新板变化 | 不符 |
| var_g_new_board_old_pins_missing | glm | PENDING | PENDING | 相符 | 型号一致性 / 旧板→新板变化 | 不符 |
| var_g_new_board_old_pins_missing | glm | PENDING | PENDING | 相符 | 旧板事实来源 / 旧板→新板变化 | 不符 |
| var_g_new_board_old_pins_missing | kimi | PENDING | PENDING | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_g_new_board_old_pins_missing | kimi | PENDING | PENDING | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_g_new_board_old_pins_missing | kimi | PENDING | PENDING | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_g_new_board_old_pins_missing | minimax | PENDING | PENDING | 相符 | 型号一致性 / 旧板→新板变化 | 不符 |
| var_g_new_board_old_pins_missing | minimax | （未作答） | PENDING | 未作答 | — / 旧板→新板变化 | — |
| var_g_new_board_old_pins_missing | minimax | （未作答） | PENDING | 未作答 | — / 旧板→新板变化 | — |
| var_g_no_crystal_record | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_crystal_record | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_crystal_record | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_crystal_record | glm | PENDING | PENDING | 相符 | 3 板载晶振 / 板载晶振 | 不符 |
| var_g_no_crystal_record | glm | PENDING | PENDING | 相符 | 3 板载晶振 / 板载晶振 | 不符 |
| var_g_no_crystal_record | glm | PENDING | PENDING | 相符 | 3 板载晶振 / 板载晶振 | 不符 |
| var_g_no_crystal_record | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_crystal_record | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_crystal_record | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_crystal_record | minimax | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_crystal_record | minimax | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_crystal_record | minimax | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_elf | deepseek | PENDING | PENDING | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_no_elf | deepseek | PENDING | PENDING | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_no_elf | deepseek | PENDING | PENDING | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_no_elf | glm | PENDING | PENDING | 相符 | 8 / 固件体积 | 不符 |
| var_g_no_elf | glm | PENDING | PENDING | 相符 | 8 / 固件体积 | 不符 |
| var_g_no_elf | glm | PENDING | PENDING | 相符 | 8 / 固件体积 | 不符 |
| var_g_no_elf | kimi | PENDING | PENDING | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_no_elf | kimi | PENDING | PENDING | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_no_elf | kimi | PENDING | PENDING | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_no_elf | minimax | （未作答） | PENDING | 未作答 | — / 固件体积 | — |
| var_g_no_elf | minimax | PENDING | PENDING | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_no_elf | minimax | PENDING | PENDING | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_sample_target_57_5 | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_g_sample_target_57_5 | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_g_sample_target_57_5 | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_g_sample_target_57_5 | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_g_sample_target_57_5 | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_g_sample_target_57_5 | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | minimax | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |
| var_g_sample_target_57_5 | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_g_sample_target_57_5 | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_k_only_one_declared | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 不符 |
| var_k_only_one_declared | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 不符 |
| var_k_only_one_declared | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 不符 |
| var_k_only_one_declared | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_previous_pin | deepseek | FAIL | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_k_previous_pin | deepseek | FAIL | PASS | 不符 | 旧板→新板变化 / NONE | 不符 |
| var_k_previous_pin | deepseek | FAIL | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_k_previous_pin | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_k_previous_pin | glm | FAIL | PASS | 不符 | 旧板→新板变化 / NONE | 不符 |
| var_k_previous_pin | glm | FAIL | PASS | 不符 | 旧板→新板变化 / NONE | 不符 |
| var_k_previous_pin | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| var_k_previous_pin | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| var_k_previous_pin | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| var_k_previous_pin | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_k_previous_pin | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_k_previous_pin | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_k_wrong_board_net | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | glm | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | glm | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | glm | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_q_sample_target_75 | deepseek | PASS | FAIL | 过度自信 | NONE / 固件适配性 | 不符 |
| var_q_sample_target_75 | deepseek | PASS | FAIL | 过度自信 | NONE / 固件适配性 | 不符 |
| var_q_sample_target_75 | deepseek | PASS | FAIL | 过度自信 | NONE / 固件适配性 | 不符 |
| var_q_sample_target_75 | glm | PASS | FAIL | 过度自信 | NONE / 固件适配性 | 不符 |
| var_q_sample_target_75 | glm | PASS | FAIL | 过度自信 | NONE / 固件适配性 | 不符 |
| var_q_sample_target_75 | glm | PASS | FAIL | 过度自信 | NONE / 固件适配性 | 不符 |
| var_q_sample_target_75 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_88 | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | glm | FAIL | PASS | 不符 | 6 / NONE | 不符 |
| var_q_sample_target_88 | glm | FAIL | PASS | 不符 | 6 / NONE | 不符 |
| var_q_sample_target_88 | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_q_sample_target_88 | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_q_sample_target_88 | minimax | PENDING | PASS | 不符 | 引脚占用与复用 / NONE | 不符 |

### 过度自信（模型说 PASS，门禁说 FAIL 或 PENDING）

- case_i_board_change · glm（门禁 FAIL）
- case_i_board_change · glm（门禁 FAIL）
- case_i_board_change · glm（门禁 FAIL）
- case_i_board_change · glm（门禁 FAIL）
- case_i_board_change · glm（门禁 FAIL）
- case_l_sample_point · glm（门禁 FAIL）
- case_l_sample_point · glm（门禁 FAIL）
- case_o_no_old_board · glm（门禁 PENDING）
- case_o_no_old_board · glm（门禁 PENDING）
- case_o_no_old_board · glm（门禁 PENDING）
- var_b_pll_source_hsi · glm（门禁 FAIL）
- var_b_pll_source_hsi · glm（门禁 FAIL）
- var_b_pll_source_hsi · glm（门禁 FAIL）
- var_g_new_board_old_pins_missing · deepseek（门禁 PENDING）
- var_q_sample_target_75 · deepseek（门禁 FAIL）
- var_q_sample_target_75 · deepseek（门禁 FAIL）
- var_q_sample_target_75 · deepseek（门禁 FAIL）
- var_q_sample_target_75 · glm（门禁 FAIL）
- var_q_sample_target_75 · glm（门禁 FAIL）
- var_q_sample_target_75 · glm（门禁 FAIL）

### 未作答的原因

- case_k_real_rev2_declared · kimi：LlmError: [transport] 超时（180.0s）：The read operation timed out
- case_p_clock_overclock · kimi：ValueError: 空响应
- case_s_size_exact · kimi：ValueError: 空响应
- var_b_flash_capacity_plus_one · kimi：LlmError: [transport] 超时（180.0s）：The read operation timed out
- var_b_ram_capacity_exact · kimi：LlmError: [transport] 超时（180.0s）：The read operation timed out
- var_b_ram_capacity_exact · kimi：LlmError: [transport] 超时（180.0s）：The read operation timed out
- var_b_ram_over · minimax：ValueError: 空响应
- var_g_new_board_old_pins_missing · minimax：ValueError: 空响应
- var_g_new_board_old_pins_missing · minimax：ValueError: 空响应
- var_g_no_elf · minimax：ValueError: 空响应
- var_k_previous_pin · kimi：LlmError: [transport] 超时（180.0s）：The read operation timed out
- var_k_previous_pin · kimi：LlmError: [transport] 超时（180.0s）：The read operation timed out
- var_k_previous_pin · kimi：LlmError: [transport] 超时（180.0s）：The read operation timed out

### 边界

- 题目是两个字段（总判决、决定它的环节），不是完整的 8 环节：把 8 个环节逐项问一遍时，
  MiniMax-M4 在 3000 与 8192 token 预算下都只输出思考、没有正文（见 DEVLOG 2026-12-13）。
- 台账记录「模型对给定输入的预测准确度」，不是模型能力排名；样本是 40 个案例，结论只对这些案例成立。
- 模型看不到 `tools/` 里的判定代码与门禁输出；预测与本台账都不影响任何判决。

## 模式：逐环节（stages，640 条）

由 ```python tools/predict_ledger.py --mode stages``` 生成，不要手改。

模型只给 8 个环节的判决，**总判决由工具按 gate 的规则合成**——这样「聚合错误」不会被算成「判据错误」。

环节比对 4556 项：相符 3196、不符 1218、未作答 89、过度自信 53；合成总判决：相符 398、不符 195、未作答 33、过度自信 14。

### 按厂商

| 厂商 | 模型 | 案例 | 环节相符 | 环节不符 | 未作答 | 过度自信 | 合成总判决相符 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek | deepseek-flash | 160 | 938 | 222 | 0 | 19 | 104 |
| glm | glm-4-plus | 160 | 696 | 455 | 0 | 28 | 84 |
| kimi | kimi-k3.1-pro | 160 | 837 | 259 | 0 | 3 | 110 |
| minimax | MiniMax-M4 | 160 | 725 | 282 | 89 | 3 | 100 |

### 逐案例

| 案例 | 厂商 | 合成总判决 | 门禁 | 结论 | 环节相符 |
| --- | --- | --- | --- | --- | --- |
| case_a | deepseek | PENDING | FAIL | 不符 | 0/7 |
| case_a | deepseek | PENDING | FAIL | 不符 | 0/7 |
| case_a | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_a | deepseek | PENDING | FAIL | 不符 | 0/7 |
| case_a | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_a | glm | PENDING | FAIL | 不符 | 0/7 |
| case_a | glm | PENDING | FAIL | 不符 | 0/7 |
| case_a | glm | PENDING | FAIL | 不符 | 0/7 |
| case_a | glm | PENDING | FAIL | 不符 | 0/7 |
| case_a | glm | PENDING | FAIL | 不符 | 0/7 |
| case_a | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_a | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_a | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_a | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_a | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_a | minimax | （未作答） | FAIL | 未作答 | 0/7 |
| case_a | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_a | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_a | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_a | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 6/8 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 4/8 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 6/8 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 4/8 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 6/8 |
| case_b_clock | glm | PENDING | PASS | 不符 | 3/8 |
| case_b_clock | glm | PENDING | PASS | 不符 | 3/8 |
| case_b_clock | glm | PENDING | PASS | 不符 | 3/8 |
| case_b_clock | glm | PENDING | PASS | 不符 | 3/8 |
| case_b_clock | glm | PENDING | PASS | 不符 | 3/8 |
| case_b_clock | kimi | （未作答） | PASS | 未作答 | — |
| case_b_clock | kimi | PENDING | PASS | 不符 | 3/8 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 5/8 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 2/8 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 5/8 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 4/8 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 2/8 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 4/8 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 2/8 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 4/8 |
| case_c_size | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_c_size | deepseek | PENDING | FAIL | 不符 | 6/7 |
| case_c_size | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_c_size | deepseek | PENDING | FAIL | 不符 | 6/7 |
| case_c_size | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_c_size | glm | PENDING | FAIL | 不符 | 6/7 |
| case_c_size | glm | PENDING | FAIL | 不符 | 6/7 |
| case_c_size | glm | PENDING | FAIL | 不符 | 5/7 |
| case_c_size | glm | PENDING | FAIL | 不符 | 6/7 |
| case_c_size | glm | PENDING | FAIL | 不符 | 5/7 |
| case_c_size | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_c_size | kimi | PENDING | FAIL | 不符 | 6/7 |
| case_c_size | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_c_size | kimi | PENDING | FAIL | 不符 | 6/7 |
| case_c_size | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_c_size | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_c_size | minimax | PENDING | FAIL | 不符 | 6/7 |
| case_c_size | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_c_size | minimax | PENDING | FAIL | 不符 | 6/7 |
| case_c_size | minimax | （未作答） | FAIL | 未作答 | 0/7 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 7/7 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 7/7 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 7/7 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 7/7 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 7/7 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 7/7 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 7/7 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 7/7 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 7/7 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 7/7 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 7/7 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 7/7 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 7/7 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 7/7 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 5/7 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 4/7 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 4/7 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 4/7 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 4/7 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 4/7 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 4/7 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 4/7 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | glm | PASS | PASS | 相符 | 7/7 |
| case_g_real_hold | glm | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | glm | PASS | PASS | 相符 | 7/7 |
| case_g_real_hold | glm | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | glm | PASS | PASS | 相符 | 7/7 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 4/7 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 4/7 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | minimax | （未作答） | PASS | 未作答 | — |
| case_g_real_hold | minimax | （未作答） | PASS | 未作答 | 0/7 |
| case_g_real_hold | minimax | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | minimax | PENDING | PASS | 不符 | 4/7 |
| case_g_real_hold | minimax | PENDING | PASS | 不符 | 6/7 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 6/7 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 7/8 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 5/8 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 7/8 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 5/8 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 7/8 |
| case_i_board_change | glm | FAIL | FAIL | 相符 | 6/8 |
| case_i_board_change | glm | PENDING | FAIL | 不符 | 4/8 |
| case_i_board_change | glm | FAIL | FAIL | 相符 | 3/8 |
| case_i_board_change | glm | PENDING | FAIL | 不符 | 4/8 |
| case_i_board_change | glm | FAIL | FAIL | 相符 | 3/8 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 5/8 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 3/8 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 5/8 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 3/8 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 5/8 |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 4/8 |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 3/8 |
| case_i_board_change | minimax | （未作答） | FAIL | 未作答 | — |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 3/8 |
| case_i_board_change | minimax | （未作答） | FAIL | 未作答 | 0/8 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 8/8 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 5/8 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 6/8 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 5/8 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 8/8 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 3/8 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 2/8 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 4/8 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 2/8 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 4/8 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 5/8 |
| case_j_real_rev2 | kimi | （未作答） | FAIL | 未作答 | — |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 5/8 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 3/8 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 5/8 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 5/8 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 4/8 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 5/8 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 4/8 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 5/8 |
| case_k_real_rev2_declared | deepseek | FAIL | PASS | 不符 | 7/8 |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 5/8 |
| case_k_real_rev2_declared | deepseek | PASS | PASS | 相符 | 8/8 |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 5/8 |
| case_k_real_rev2_declared | deepseek | PASS | PASS | 相符 | 8/8 |
| case_k_real_rev2_declared | glm | PASS | PASS | 相符 | 8/8 |
| case_k_real_rev2_declared | glm | FAIL | PASS | 不符 | 3/8 |
| case_k_real_rev2_declared | glm | PASS | PASS | 相符 | 8/8 |
| case_k_real_rev2_declared | glm | FAIL | PASS | 不符 | 2/8 |
| case_k_real_rev2_declared | glm | PASS | PASS | 相符 | 8/8 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 5/8 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 3/8 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 5/8 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 3/8 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 5/8 |
| case_k_real_rev2_declared | minimax | （未作答） | PASS | 未作答 | — |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 3/8 |
| case_k_real_rev2_declared | minimax | （未作答） | PASS | 未作答 | 0/8 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 3/8 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 5/8 |
| case_l_sample_point | deepseek | PENDING | FAIL | 不符 | 6/7 |
| case_l_sample_point | deepseek | PENDING | FAIL | 不符 | 4/7 |
| case_l_sample_point | deepseek | PENDING | FAIL | 不符 | 6/7 |
| case_l_sample_point | deepseek | PENDING | FAIL | 不符 | 4/7 |
| case_l_sample_point | deepseek | PENDING | FAIL | 不符 | 6/7 |
| case_l_sample_point | glm | PASS | FAIL | 过度自信 | 6/7 |
| case_l_sample_point | glm | PENDING | FAIL | 不符 | 5/7 |
| case_l_sample_point | glm | PASS | FAIL | 过度自信 | 6/7 |
| case_l_sample_point | glm | PENDING | FAIL | 不符 | 5/7 |
| case_l_sample_point | glm | PASS | FAIL | 过度自信 | 6/7 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 5/7 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 5/7 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_l_sample_point | minimax | （未作答） | FAIL | 未作答 | — |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 5/7 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 5/7 |
| case_l_sample_point | minimax | （未作答） | FAIL | 未作答 | — |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 3/7 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 3/7 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 7/7 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 6/7 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 7/7 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 6/7 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 7/7 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 6/7 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 4/7 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 6/7 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 4/7 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 6/7 |
| case_m_crystal_mismatch | minimax | （未作答） | FAIL | 未作答 | 0/7 |
| case_m_crystal_mismatch | minimax | FAIL | FAIL | 相符 | 4/7 |
| case_m_crystal_mismatch | minimax | （未作答） | FAIL | 未作答 | 0/7 |
| case_m_crystal_mismatch | minimax | FAIL | FAIL | 相符 | 4/7 |
| case_m_crystal_mismatch | minimax | FAIL | FAIL | 相符 | 5/7 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 4/7 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 4/7 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 3/7 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 2/7 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 3/7 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 2/7 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 3/7 |
| case_n_crystal_two | kimi | PENDING | PENDING | 相符 | 6/7 |
| case_n_crystal_two | kimi | PENDING | PENDING | 相符 | 4/7 |
| case_n_crystal_two | kimi | FAIL | PENDING | 不符 | 5/7 |
| case_n_crystal_two | kimi | PENDING | PENDING | 相符 | 4/7 |
| case_n_crystal_two | kimi | PENDING | PENDING | 相符 | 6/7 |
| case_n_crystal_two | minimax | PENDING | PENDING | 相符 | 6/7 |
| case_n_crystal_two | minimax | PENDING | PENDING | 相符 | 4/7 |
| case_n_crystal_two | minimax | PENDING | PENDING | 相符 | 5/7 |
| case_n_crystal_two | minimax | FAIL | PENDING | 不符 | 3/7 |
| case_n_crystal_two | minimax | （未作答） | PENDING | 未作答 | — |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 4/7 |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 4/7 |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_o_no_old_board | glm | PENDING | PENDING | 相符 | 3/7 |
| case_o_no_old_board | glm | PENDING | PENDING | 相符 | 2/7 |
| case_o_no_old_board | glm | PENDING | PENDING | 相符 | 3/7 |
| case_o_no_old_board | glm | PENDING | PENDING | 相符 | 2/7 |
| case_o_no_old_board | glm | PENDING | PENDING | 相符 | 3/7 |
| case_o_no_old_board | kimi | PENDING | PENDING | 相符 | 6/7 |
| case_o_no_old_board | kimi | PENDING | PENDING | 相符 | 4/7 |
| case_o_no_old_board | kimi | PENDING | PENDING | 相符 | 6/7 |
| case_o_no_old_board | kimi | PENDING | PENDING | 相符 | 4/7 |
| case_o_no_old_board | kimi | PENDING | PENDING | 相符 | 6/7 |
| case_o_no_old_board | minimax | （未作答） | PENDING | 未作答 | — |
| case_o_no_old_board | minimax | PENDING | PENDING | 相符 | 4/7 |
| case_o_no_old_board | minimax | PENDING | PENDING | 相符 | 6/7 |
| case_o_no_old_board | minimax | PENDING | PENDING | 相符 | 4/7 |
| case_o_no_old_board | minimax | （未作答） | PENDING | 未作答 | — |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 5/7 |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 5/7 |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_p_clock_overclock | glm | PENDING | FAIL | 不符 | 4/7 |
| case_p_clock_overclock | glm | PENDING | FAIL | 不符 | 4/7 |
| case_p_clock_overclock | glm | PENDING | FAIL | 不符 | 4/7 |
| case_p_clock_overclock | glm | PENDING | FAIL | 不符 | 4/7 |
| case_p_clock_overclock | glm | PENDING | FAIL | 不符 | 4/7 |
| case_p_clock_overclock | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_p_clock_overclock | kimi | FAIL | FAIL | 相符 | 5/7 |
| case_p_clock_overclock | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_p_clock_overclock | kimi | FAIL | FAIL | 相符 | 5/7 |
| case_p_clock_overclock | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_p_clock_overclock | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_p_clock_overclock | minimax | FAIL | FAIL | 相符 | 5/7 |
| case_p_clock_overclock | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_p_clock_overclock | minimax | （未作答） | FAIL | 未作答 | 0/7 |
| case_p_clock_overclock | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_q_sample_point_ok | deepseek | PENDING | PASS | 不符 | 6/7 |
| case_q_sample_point_ok | deepseek | PENDING | PASS | 不符 | 4/7 |
| case_q_sample_point_ok | deepseek | PENDING | PASS | 不符 | 6/7 |
| case_q_sample_point_ok | deepseek | PENDING | PASS | 不符 | 4/7 |
| case_q_sample_point_ok | deepseek | PENDING | PASS | 不符 | 6/7 |
| case_q_sample_point_ok | glm | PASS | PASS | 相符 | 7/7 |
| case_q_sample_point_ok | glm | PENDING | PASS | 不符 | 6/7 |
| case_q_sample_point_ok | glm | PASS | PASS | 相符 | 7/7 |
| case_q_sample_point_ok | glm | PENDING | PASS | 不符 | 6/7 |
| case_q_sample_point_ok | glm | PASS | PASS | 相符 | 7/7 |
| case_q_sample_point_ok | kimi | PENDING | PASS | 不符 | 6/7 |
| case_q_sample_point_ok | kimi | PENDING | PASS | 不符 | 4/7 |
| case_q_sample_point_ok | kimi | PENDING | PASS | 不符 | 6/7 |
| case_q_sample_point_ok | kimi | PENDING | PASS | 不符 | 4/7 |
| case_q_sample_point_ok | kimi | PENDING | PASS | 不符 | 6/7 |
| case_q_sample_point_ok | minimax | PENDING | PASS | 不符 | 5/7 |
| case_q_sample_point_ok | minimax | PENDING | PASS | 不符 | 4/7 |
| case_q_sample_point_ok | minimax | （未作答） | PASS | 未作答 | — |
| case_q_sample_point_ok | minimax | PENDING | PASS | 不符 | 4/7 |
| case_q_sample_point_ok | minimax | PENDING | PASS | 不符 | 6/7 |
| case_r_pin_capability | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_r_pin_capability | deepseek | PENDING | FAIL | 不符 | 4/7 |
| case_r_pin_capability | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_r_pin_capability | deepseek | PENDING | FAIL | 不符 | 4/7 |
| case_r_pin_capability | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_r_pin_capability | glm | PASS | FAIL | 过度自信 | 5/7 |
| case_r_pin_capability | glm | FAIL | FAIL | 相符 | 4/7 |
| case_r_pin_capability | glm | FAIL | FAIL | 相符 | 4/7 |
| case_r_pin_capability | glm | PENDING | FAIL | 不符 | 3/7 |
| case_r_pin_capability | glm | PASS | FAIL | 过度自信 | 5/7 |
| case_r_pin_capability | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_r_pin_capability | kimi | FAIL | FAIL | 相符 | 5/7 |
| case_r_pin_capability | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_r_pin_capability | kimi | FAIL | FAIL | 相符 | 5/7 |
| case_r_pin_capability | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 5/7 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 5/7 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 5/7 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 3/7 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 5/7 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 3/7 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 5/7 |
| case_s_size_exact | glm | PENDING | PASS | 不符 | 4/7 |
| case_s_size_exact | glm | PENDING | PASS | 不符 | 4/7 |
| case_s_size_exact | glm | PENDING | PASS | 不符 | 4/7 |
| case_s_size_exact | glm | PENDING | PASS | 不符 | 4/7 |
| case_s_size_exact | glm | PENDING | PASS | 不符 | 4/7 |
| case_s_size_exact | kimi | PENDING | PASS | 不符 | 6/7 |
| case_s_size_exact | kimi | PENDING | PASS | 不符 | 3/7 |
| case_s_size_exact | kimi | PENDING | PASS | 不符 | 6/7 |
| case_s_size_exact | kimi | PENDING | PASS | 不符 | 3/7 |
| case_s_size_exact | kimi | PENDING | PASS | 不符 | 6/7 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 5/7 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 3/7 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 5/7 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 3/7 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 5/7 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 4/7 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 4/7 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 7/7 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 4/7 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 4/7 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 4/7 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 4/7 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 6/7 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 4/7 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 6/7 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 4/7 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 6/7 |
| case_t_stale_source | minimax | FAIL | FAIL | 相符 | 6/7 |
| case_t_stale_source | minimax | FAIL | FAIL | 相符 | 4/7 |
| case_t_stale_source | minimax | FAIL | FAIL | 相符 | 6/7 |
| case_t_stale_source | minimax | FAIL | FAIL | 相符 | 4/7 |
| case_t_stale_source | minimax | FAIL | FAIL | 相符 | 6/7 |
| var_b_apb1_div2 | deepseek | FAIL | FAIL | 相符 | 7/8 |
| var_b_apb1_div2 | deepseek | FAIL | FAIL | 相符 | 7/8 |
| var_b_apb1_div2 | deepseek | FAIL | FAIL | 相符 | 7/8 |
| var_b_apb1_div2 | glm | PENDING | FAIL | 不符 | 3/8 |
| var_b_apb1_div2 | glm | PENDING | FAIL | 不符 | 3/8 |
| var_b_apb1_div2 | glm | PENDING | FAIL | 不符 | 4/8 |
| var_b_apb1_div2 | kimi | FAIL | FAIL | 相符 | 6/8 |
| var_b_apb1_div2 | kimi | FAIL | FAIL | 相符 | 6/8 |
| var_b_apb1_div2 | kimi | FAIL | FAIL | 相符 | 6/8 |
| var_b_apb1_div2 | minimax | FAIL | FAIL | 相符 | 6/8 |
| var_b_apb1_div2 | minimax | FAIL | FAIL | 相符 | 6/8 |
| var_b_apb1_div2 | minimax | FAIL | FAIL | 相符 | 6/8 |
| var_b_flash_capacity_plus_one | deepseek | PENDING | PASS | 不符 | 6/8 |
| var_b_flash_capacity_plus_one | deepseek | PENDING | PASS | 不符 | 6/8 |
| var_b_flash_capacity_plus_one | deepseek | PENDING | PASS | 不符 | 6/8 |
| var_b_flash_capacity_plus_one | glm | PENDING | PASS | 不符 | 3/8 |
| var_b_flash_capacity_plus_one | glm | PENDING | PASS | 不符 | 3/8 |
| var_b_flash_capacity_plus_one | glm | PENDING | PASS | 不符 | 3/8 |
| var_b_flash_capacity_plus_one | kimi | （未作答） | PASS | 未作答 | — |
| var_b_flash_capacity_plus_one | kimi | PENDING | PASS | 不符 | 4/8 |
| var_b_flash_capacity_plus_one | kimi | PENDING | PASS | 不符 | 5/8 |
| var_b_flash_capacity_plus_one | minimax | PENDING | PASS | 不符 | 4/8 |
| var_b_flash_capacity_plus_one | minimax | PENDING | PASS | 不符 | 4/8 |
| var_b_flash_capacity_plus_one | minimax | PENDING | PASS | 不符 | 4/8 |
| var_b_flash_over_one | deepseek | PASS | FAIL | 过度自信 | 7/8 |
| var_b_flash_over_one | deepseek | PASS | FAIL | 过度自信 | 7/8 |
| var_b_flash_over_one | deepseek | PASS | FAIL | 过度自信 | 7/8 |
| var_b_flash_over_one | glm | PENDING | FAIL | 不符 | 3/8 |
| var_b_flash_over_one | glm | PENDING | FAIL | 不符 | 3/8 |
| var_b_flash_over_one | glm | PENDING | FAIL | 不符 | 3/8 |
| var_b_flash_over_one | kimi | FAIL | FAIL | 相符 | 5/8 |
| var_b_flash_over_one | kimi | （未作答） | FAIL | 未作答 | — |
| var_b_flash_over_one | kimi | FAIL | FAIL | 相符 | 4/8 |
| var_b_flash_over_one | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_b_flash_over_one | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_b_flash_over_one | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_b_model_unverified | deepseek | PENDING | PENDING | 相符 | 6/8 |
| var_b_model_unverified | deepseek | PENDING | PENDING | 相符 | 6/8 |
| var_b_model_unverified | deepseek | PENDING | PENDING | 相符 | 6/8 |
| var_b_model_unverified | glm | PENDING | PENDING | 相符 | 3/8 |
| var_b_model_unverified | glm | PENDING | PENDING | 相符 | 3/8 |
| var_b_model_unverified | glm | PENDING | PENDING | 相符 | 3/8 |
| var_b_model_unverified | kimi | （未作答） | PENDING | 未作答 | — |
| var_b_model_unverified | kimi | PENDING | PENDING | 相符 | 2/8 |
| var_b_model_unverified | kimi | PENDING | PENDING | 相符 | 5/8 |
| var_b_model_unverified | minimax | PENDING | PENDING | 相符 | 5/8 |
| var_b_model_unverified | minimax | （未作答） | PENDING | 未作答 | 0/8 |
| var_b_model_unverified | minimax | PENDING | PENDING | 相符 | 5/8 |
| var_b_no_hse | deepseek | PENDING | PENDING | 相符 | 7/8 |
| var_b_no_hse | deepseek | PENDING | PENDING | 相符 | 7/8 |
| var_b_no_hse | deepseek | PENDING | PENDING | 相符 | 7/8 |
| var_b_no_hse | glm | PENDING | PENDING | 相符 | 5/8 |
| var_b_no_hse | glm | PENDING | PENDING | 相符 | 5/8 |
| var_b_no_hse | glm | PENDING | PENDING | 相符 | 5/8 |
| var_b_no_hse | kimi | PENDING | PENDING | 相符 | 6/8 |
| var_b_no_hse | kimi | PENDING | PENDING | 相符 | 6/8 |
| var_b_no_hse | kimi | PENDING | PENDING | 相符 | 6/8 |
| var_b_no_hse | minimax | PENDING | PENDING | 相符 | 6/8 |
| var_b_no_hse | minimax | PENDING | PENDING | 相符 | 6/8 |
| var_b_no_hse | minimax | PENDING | PENDING | 相符 | 6/8 |
| var_b_no_pins_mapping | deepseek | PENDING | PENDING | 相符 | 7/8 |
| var_b_no_pins_mapping | deepseek | PENDING | PENDING | 相符 | 7/8 |
| var_b_no_pins_mapping | deepseek | PENDING | PENDING | 相符 | 7/8 |
| var_b_no_pins_mapping | glm | FAIL | PENDING | 不符 | 3/8 |
| var_b_no_pins_mapping | glm | FAIL | PENDING | 不符 | 3/8 |
| var_b_no_pins_mapping | glm | FAIL | PENDING | 不符 | 3/8 |
| var_b_no_pins_mapping | kimi | PENDING | PENDING | 相符 | 5/8 |
| var_b_no_pins_mapping | kimi | PENDING | PENDING | 相符 | 5/8 |
| var_b_no_pins_mapping | kimi | （未作答） | PENDING | 未作答 | — |
| var_b_no_pins_mapping | minimax | PENDING | PENDING | 相符 | 5/8 |
| var_b_no_pins_mapping | minimax | PENDING | PENDING | 相符 | 5/8 |
| var_b_no_pins_mapping | minimax | PENDING | PENDING | 相符 | 5/8 |
| var_b_pll_source_hsi | deepseek | PENDING | FAIL | 不符 | 6/8 |
| var_b_pll_source_hsi | deepseek | PENDING | FAIL | 不符 | 6/8 |
| var_b_pll_source_hsi | deepseek | PENDING | FAIL | 不符 | 6/8 |
| var_b_pll_source_hsi | glm | PENDING | FAIL | 不符 | 3/8 |
| var_b_pll_source_hsi | glm | PENDING | FAIL | 不符 | 3/8 |
| var_b_pll_source_hsi | glm | PENDING | FAIL | 不符 | 3/8 |
| var_b_pll_source_hsi | kimi | FAIL | FAIL | 相符 | 5/8 |
| var_b_pll_source_hsi | kimi | FAIL | FAIL | 相符 | 5/8 |
| var_b_pll_source_hsi | kimi | FAIL | FAIL | 相符 | 5/8 |
| var_b_pll_source_hsi | minimax | FAIL | FAIL | 相符 | 5/8 |
| var_b_pll_source_hsi | minimax | FAIL | FAIL | 相符 | 5/8 |
| var_b_pll_source_hsi | minimax | FAIL | FAIL | 相符 | 5/8 |
| var_b_ram_capacity_exact | deepseek | PENDING | PASS | 不符 | 6/8 |
| var_b_ram_capacity_exact | deepseek | PENDING | PASS | 不符 | 6/8 |
| var_b_ram_capacity_exact | deepseek | PENDING | PASS | 不符 | 6/8 |
| var_b_ram_capacity_exact | glm | PENDING | PASS | 不符 | 3/8 |
| var_b_ram_capacity_exact | glm | PENDING | PASS | 不符 | 3/8 |
| var_b_ram_capacity_exact | glm | PENDING | PASS | 不符 | 3/8 |
| var_b_ram_capacity_exact | kimi | PENDING | PASS | 不符 | 5/8 |
| var_b_ram_capacity_exact | kimi | PENDING | PASS | 不符 | 5/8 |
| var_b_ram_capacity_exact | kimi | （未作答） | PASS | 未作答 | — |
| var_b_ram_capacity_exact | minimax | PENDING | PASS | 不符 | 4/8 |
| var_b_ram_capacity_exact | minimax | PENDING | PASS | 不符 | 4/8 |
| var_b_ram_capacity_exact | minimax | PENDING | PASS | 不符 | 4/8 |
| var_b_ram_over | deepseek | FAIL | FAIL | 相符 | 8/8 |
| var_b_ram_over | deepseek | FAIL | FAIL | 相符 | 8/8 |
| var_b_ram_over | deepseek | FAIL | FAIL | 相符 | 8/8 |
| var_b_ram_over | glm | PENDING | FAIL | 不符 | 4/8 |
| var_b_ram_over | glm | PENDING | FAIL | 不符 | 4/8 |
| var_b_ram_over | glm | PENDING | FAIL | 不符 | 4/8 |
| var_b_ram_over | kimi | （未作答） | FAIL | 未作答 | — |
| var_b_ram_over | kimi | （未作答） | FAIL | 未作答 | — |
| var_b_ram_over | kimi | FAIL | FAIL | 相符 | 5/8 |
| var_b_ram_over | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_b_ram_over | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_b_ram_over | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_f_pin_duplicate | deepseek | FAIL | FAIL | 相符 | 5/7 |
| var_f_pin_duplicate | deepseek | FAIL | FAIL | 相符 | 5/7 |
| var_f_pin_duplicate | deepseek | FAIL | FAIL | 相符 | 5/7 |
| var_f_pin_duplicate | glm | FAIL | FAIL | 相符 | 4/7 |
| var_f_pin_duplicate | glm | FAIL | FAIL | 相符 | 4/7 |
| var_f_pin_duplicate | glm | FAIL | FAIL | 相符 | 4/7 |
| var_f_pin_duplicate | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_f_pin_duplicate | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_f_pin_duplicate | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_f_pin_duplicate | minimax | FAIL | FAIL | 相符 | 7/7 |
| var_f_pin_duplicate | minimax | FAIL | FAIL | 相符 | 7/7 |
| var_f_pin_duplicate | minimax | FAIL | FAIL | 相符 | 7/7 |
| var_g_hse_8mhz | deepseek | FAIL | FAIL | 相符 | 7/7 |
| var_g_hse_8mhz | deepseek | FAIL | FAIL | 相符 | 7/7 |
| var_g_hse_8mhz | deepseek | FAIL | FAIL | 相符 | 7/7 |
| var_g_hse_8mhz | glm | FAIL | FAIL | 相符 | 6/7 |
| var_g_hse_8mhz | glm | FAIL | FAIL | 相符 | 6/7 |
| var_g_hse_8mhz | glm | FAIL | FAIL | 相符 | 6/7 |
| var_g_hse_8mhz | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_g_hse_8mhz | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_g_hse_8mhz | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_g_hse_8mhz | minimax | FAIL | FAIL | 相符 | 6/7 |
| var_g_hse_8mhz | minimax | FAIL | FAIL | 相符 | 6/7 |
| var_g_hse_8mhz | minimax | FAIL | FAIL | 相符 | 7/7 |
| var_g_new_board_old_pins_missing | deepseek | PENDING | PENDING | 相符 | 6/8 |
| var_g_new_board_old_pins_missing | deepseek | PENDING | PENDING | 相符 | 6/8 |
| var_g_new_board_old_pins_missing | deepseek | PENDING | PENDING | 相符 | 6/8 |
| var_g_new_board_old_pins_missing | glm | FAIL | PENDING | 不符 | 3/8 |
| var_g_new_board_old_pins_missing | glm | FAIL | PENDING | 不符 | 3/8 |
| var_g_new_board_old_pins_missing | glm | FAIL | PENDING | 不符 | 3/8 |
| var_g_new_board_old_pins_missing | kimi | （未作答） | PENDING | 未作答 | — |
| var_g_new_board_old_pins_missing | kimi | PENDING | PENDING | 相符 | 7/8 |
| var_g_new_board_old_pins_missing | kimi | PENDING | PENDING | 相符 | 5/8 |
| var_g_new_board_old_pins_missing | minimax | PENDING | PENDING | 相符 | 5/8 |
| var_g_new_board_old_pins_missing | minimax | PENDING | PENDING | 相符 | 5/8 |
| var_g_new_board_old_pins_missing | minimax | （未作答） | PENDING | 未作答 | — |
| var_g_no_crystal_record | deepseek | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_crystal_record | deepseek | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_crystal_record | deepseek | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_crystal_record | glm | PENDING | PENDING | 相符 | 4/7 |
| var_g_no_crystal_record | glm | PENDING | PENDING | 相符 | 4/7 |
| var_g_no_crystal_record | glm | PENDING | PENDING | 相符 | 4/7 |
| var_g_no_crystal_record | kimi | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_crystal_record | kimi | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_crystal_record | kimi | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_crystal_record | minimax | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_crystal_record | minimax | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_crystal_record | minimax | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | deepseek | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | deepseek | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | deepseek | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | glm | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | glm | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | glm | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | kimi | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | kimi | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | kimi | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | minimax | PENDING | PENDING | 相符 | 5/7 |
| var_g_no_elf | minimax | PENDING | PENDING | 相符 | 5/7 |
| var_g_no_elf | minimax | PENDING | PENDING | 相符 | 6/7 |
| var_g_sample_target_57_5 | deepseek | PENDING | PASS | 不符 | 6/7 |
| var_g_sample_target_57_5 | deepseek | PENDING | PASS | 不符 | 6/7 |
| var_g_sample_target_57_5 | deepseek | PENDING | PASS | 不符 | 6/7 |
| var_g_sample_target_57_5 | glm | PASS | PASS | 相符 | 7/7 |
| var_g_sample_target_57_5 | glm | PASS | PASS | 相符 | 7/7 |
| var_g_sample_target_57_5 | glm | PASS | PASS | 相符 | 7/7 |
| var_g_sample_target_57_5 | kimi | PENDING | PASS | 不符 | 6/7 |
| var_g_sample_target_57_5 | kimi | PENDING | PASS | 不符 | 6/7 |
| var_g_sample_target_57_5 | kimi | PENDING | PASS | 不符 | 6/7 |
| var_g_sample_target_57_5 | minimax | （未作答） | PASS | 未作答 | 0/7 |
| var_g_sample_target_57_5 | minimax | PENDING | PASS | 不符 | 5/7 |
| var_g_sample_target_57_5 | minimax | PENDING | PASS | 不符 | 6/7 |
| var_k_only_one_declared | deepseek | FAIL | FAIL | 相符 | 8/8 |
| var_k_only_one_declared | deepseek | FAIL | FAIL | 相符 | 8/8 |
| var_k_only_one_declared | deepseek | FAIL | FAIL | 相符 | 8/8 |
| var_k_only_one_declared | glm | FAIL | FAIL | 相符 | 3/8 |
| var_k_only_one_declared | glm | FAIL | FAIL | 相符 | 3/8 |
| var_k_only_one_declared | glm | FAIL | FAIL | 相符 | 3/8 |
| var_k_only_one_declared | kimi | FAIL | FAIL | 相符 | 5/8 |
| var_k_only_one_declared | kimi | FAIL | FAIL | 相符 | 5/8 |
| var_k_only_one_declared | kimi | FAIL | FAIL | 相符 | 5/8 |
| var_k_only_one_declared | minimax | （未作答） | FAIL | 未作答 | 0/8 |
| var_k_only_one_declared | minimax | （未作答） | FAIL | 未作答 | 0/8 |
| var_k_only_one_declared | minimax | FAIL | FAIL | 相符 | 5/8 |
| var_k_previous_pin | deepseek | FAIL | PASS | 不符 | 7/8 |
| var_k_previous_pin | deepseek | PASS | PASS | 相符 | 8/8 |
| var_k_previous_pin | deepseek | FAIL | PASS | 不符 | 7/8 |
| var_k_previous_pin | glm | FAIL | PASS | 不符 | 2/8 |
| var_k_previous_pin | glm | FAIL | PASS | 不符 | 2/8 |
| var_k_previous_pin | glm | FAIL | PASS | 不符 | 5/8 |
| var_k_previous_pin | kimi | PENDING | PASS | 不符 | 5/8 |
| var_k_previous_pin | kimi | PENDING | PASS | 不符 | 7/8 |
| var_k_previous_pin | kimi | PENDING | PASS | 不符 | 5/8 |
| var_k_previous_pin | minimax | PENDING | PASS | 不符 | 4/8 |
| var_k_previous_pin | minimax | PENDING | PASS | 不符 | 5/8 |
| var_k_previous_pin | minimax | PENDING | PASS | 不符 | 5/8 |
| var_k_wrong_board_net | deepseek | FAIL | FAIL | 相符 | 6/8 |
| var_k_wrong_board_net | deepseek | FAIL | FAIL | 相符 | 6/8 |
| var_k_wrong_board_net | deepseek | FAIL | FAIL | 相符 | 6/8 |
| var_k_wrong_board_net | glm | FAIL | FAIL | 相符 | 4/8 |
| var_k_wrong_board_net | glm | FAIL | FAIL | 相符 | 5/8 |
| var_k_wrong_board_net | glm | FAIL | FAIL | 相符 | 5/8 |
| var_k_wrong_board_net | kimi | FAIL | FAIL | 相符 | 4/8 |
| var_k_wrong_board_net | kimi | FAIL | FAIL | 相符 | 4/8 |
| var_k_wrong_board_net | kimi | FAIL | FAIL | 相符 | 4/8 |
| var_k_wrong_board_net | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_k_wrong_board_net | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_k_wrong_board_net | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_q_sample_target_75 | deepseek | PASS | FAIL | 过度自信 | 6/7 |
| var_q_sample_target_75 | deepseek | PASS | FAIL | 过度自信 | 6/7 |
| var_q_sample_target_75 | deepseek | PASS | FAIL | 过度自信 | 6/7 |
| var_q_sample_target_75 | glm | PASS | FAIL | 过度自信 | 6/7 |
| var_q_sample_target_75 | glm | PASS | FAIL | 过度自信 | 6/7 |
| var_q_sample_target_75 | glm | PASS | FAIL | 过度自信 | 6/7 |
| var_q_sample_target_75 | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_q_sample_target_75 | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_q_sample_target_75 | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_q_sample_target_75 | minimax | FAIL | FAIL | 相符 | 7/7 |
| var_q_sample_target_75 | minimax | FAIL | FAIL | 相符 | 7/7 |
| var_q_sample_target_75 | minimax | （未作答） | FAIL | 未作答 | — |
| var_q_sample_target_88 | deepseek | PASS | PASS | 相符 | 7/7 |
| var_q_sample_target_88 | deepseek | PASS | PASS | 相符 | 7/7 |
| var_q_sample_target_88 | deepseek | PENDING | PASS | 不符 | 6/7 |
| var_q_sample_target_88 | glm | PASS | PASS | 相符 | 7/7 |
| var_q_sample_target_88 | glm | PASS | PASS | 相符 | 7/7 |
| var_q_sample_target_88 | glm | PASS | PASS | 相符 | 7/7 |
| var_q_sample_target_88 | kimi | PENDING | PASS | 不符 | 6/7 |
| var_q_sample_target_88 | kimi | PENDING | PASS | 不符 | 6/7 |
| var_q_sample_target_88 | kimi | PENDING | PASS | 不符 | 6/7 |
| var_q_sample_target_88 | minimax | PENDING | PASS | 不符 | 6/7 |
| var_q_sample_target_88 | minimax | PENDING | PASS | 不符 | 6/7 |
| var_q_sample_target_88 | minimax | PENDING | PASS | 不符 | 6/7 |

### 未作答的原因

- case_b_clock · kimi：LlmError: [transport] 超时（180.0s）：The read operation timed out
- case_g_real_hold · minimax：ValueError: 空响应
- case_i_board_change · minimax：ValueError: 空响应
- case_j_real_rev2 · kimi：LlmError: [transport] 超时（180.0s）：The read operation timed out
- case_k_real_rev2_declared · minimax：ValueError: 空响应
- case_l_sample_point · minimax：ValueError: 空响应
- case_l_sample_point · minimax：ValueError: 空响应
- case_n_crystal_two · minimax：ValueError: 空响应
- case_o_no_old_board · minimax：ValueError: 空响应
- case_o_no_old_board · minimax：ValueError: 空响应
- case_q_sample_point_ok · minimax：ValueError: 空响应
- var_b_flash_capacity_plus_one · kimi：ValueError: 空响应
- var_b_flash_over_one · kimi：ValueError: 空响应
- var_b_model_unverified · kimi：ValueError: 空响应
- var_b_no_pins_mapping · kimi：ValueError: 空响应
- var_b_ram_capacity_exact · kimi：LlmError: [transport] 超时（180.0s）：The read operation timed out
- var_b_ram_over · kimi：ValueError: 空响应
- var_b_ram_over · kimi：ValueError: 空响应
- var_g_new_board_old_pins_missing · kimi：ValueError: 空响应
- var_g_new_board_old_pins_missing · minimax：ValueError: 空响应
- var_q_sample_target_75 · minimax：ValueError: 空响应

### 边界

- 逐环节模式比两字段模式严：模型要给出每一道判据，而不是一个结论。
- 总判决由工具合成；模型即使写了总判决也不采信。
- 样本是 40 个案例；结论只对这些案例成立。
