# 模型预测台账（评测批次）

由 ```python tools/predict_ledger.py``` 生成，不要手改。

模型只看输入与判据规则，看不到门禁输出；预测不进 verdict，只与门禁逐项比对。

- 条目：320（失败/未作答 19）
- 案例：40 个；厂商：deepseek, glm, kimi, minimax
- 模式：fields, stages；重复：1；消融：none
- 规则 profile：rules-v3
- 标签：eval-noleak
- 案例目录：eval_cases

## 模式：两字段（fields，160 条）

由 ```python tools/predict_ledger.py``` 生成，不要手改。

模型只看输入（约束、板级事实、固件抽取结果、器件常数、ELF 是否存在）与判据规则，
看不到门禁输出；预测不进 verdict，只与门禁逐项比对。

比对 320 项：总判决相符 109、不符 38、未作答 6、过度自信 7；决定环节相符 106、不符 48、未作答 6。

### 按厂商

| 厂商 | 模型 | 案例 | 总判决相符 | 总判决不符 | 过度自信 | 未作答 | 决定环节相符 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek | deepseek-flash | 40 | 27 | 12 | 1 | 0 | 27 |
| glm | glm-4-plus | 40 | 25 | 9 | 6 | 0 | 26 |
| kimi | kimi-k3.1-pro | 40 | 29 | 6 | 0 | 5 | 28 |
| minimax | MiniMax-M4 | 40 | 28 | 11 | 0 | 1 | 25 |

### 逐案例

| 案例 | 厂商 | 模型预测 | 门禁判决 | 结论 | 决定环节（预测 / 实际） | 环节结论 |
| --- | --- | --- | --- | --- | --- | --- |
| case_a | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | glm | PENDING | FAIL | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | kimi | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | minimax | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| case_b_clock | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_c_size | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | glm | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_c_size | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_c_size | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | glm | FAIL | PENDING | 不符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_g_real_hold | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_g_real_hold | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 6 / 固件适配性 | 不符 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | glm | PASS | FAIL | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | glm | PASS | FAIL | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_l_sample_point | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 不符 |
| case_l_sample_point | glm | FAIL | FAIL | 相符 | 7 / 固件适配性 | 不符 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | minimax | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_n_crystal_two | minimax | FAIL | PENDING | 不符 | 旧板事实来源 / 板载晶振 | 不符 |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 旧板事实来源 / 型号一致性 | 相符 |
| case_o_no_old_board | glm | PASS | PENDING | 过度自信 | NONE / 型号一致性 | 不符 |
| case_o_no_old_board | kimi | PENDING | PENDING | 相符 | 旧板事实来源 / 型号一致性 | 相符 |
| case_o_no_old_board | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 固件适配性 | 相符 |
| case_p_clock_overclock | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_p_clock_overclock | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_q_sample_point_ok | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_q_sample_point_ok | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_q_sample_point_ok | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_q_sample_point_ok | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_r_pin_capability | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | glm | PASS | FAIL | 过度自信 | NONE / 引脚占用与复用 | 不符 |
| case_r_pin_capability | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| case_t_stale_source | minimax | FAIL | FAIL | 相符 | 旧板事实来源 / 旧板事实来源 | 相符 |
| var_b_apb1_div2 | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_flash_capacity_plus_one | deepseek | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_flash_capacity_plus_one | glm | FAIL | PASS | 不符 | 8 / NONE | 不符 |
| var_b_flash_capacity_plus_one | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| var_b_flash_capacity_plus_one | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_flash_over_one | deepseek | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | glm | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_model_unverified | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | glm | FAIL | PENDING | 不符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_no_hse | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_hse | glm | PASS | PENDING | 过度自信 | NONE / 板载晶振 | 不符 |
| var_b_no_hse | kimi | PENDING | PENDING | 相符 | 型号一致性 / 板载晶振 | 不符 |
| var_b_no_hse | minimax | PENDING | PENDING | 相符 | 型号一致性 / 板载晶振 | 不符 |
| var_b_no_pins_mapping | deepseek | FAIL | PENDING | 不符 | 型号一致性 / 引脚占用与复用 | 不符 |
| var_b_no_pins_mapping | glm | FAIL | PENDING | 不符 | 旧板→新板变化 / 引脚占用与复用 | 不符 |
| var_b_no_pins_mapping | kimi | （未作答） | PENDING | 未作答 | — / 引脚占用与复用 | — |
| var_b_no_pins_mapping | minimax | PENDING | PENDING | 相符 | 型号一致性 / 引脚占用与复用 | 不符 |
| var_b_pll_source_hsi | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | glm | PASS | FAIL | 过度自信 | NONE / 时钟与 CAN 位时序 | 不符 |
| var_b_pll_source_hsi | kimi | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | minimax | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_ram_capacity_exact | deepseek | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_ram_capacity_exact | glm | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_ram_capacity_exact | kimi | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_ram_capacity_exact | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_b_ram_over | deepseek | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | glm | FAIL | FAIL | 相符 | 8 / 固件体积 | 不符 |
| var_b_ram_over | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_f_pin_duplicate | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 引脚占用与复用 | 不符 |
| var_f_pin_duplicate | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_f_pin_duplicate | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_g_hse_8mhz | deepseek | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | glm | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | kimi | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_hse_8mhz | minimax | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_new_board_old_pins_missing | deepseek | PENDING | PENDING | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_g_new_board_old_pins_missing | glm | FAIL | PENDING | 不符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_g_new_board_old_pins_missing | kimi | （未作答） | PENDING | 未作答 | — / 旧板→新板变化 | — |
| var_g_new_board_old_pins_missing | minimax | （未作答） | PENDING | 未作答 | — / 旧板→新板变化 | — |
| var_g_no_crystal_record | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_crystal_record | glm | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_crystal_record | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_crystal_record | minimax | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_g_no_elf | deepseek | PENDING | PENDING | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_no_elf | glm | PENDING | PENDING | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_no_elf | kimi | PENDING | PENDING | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_no_elf | minimax | PENDING | PENDING | 相符 | 固件适配性 / 固件体积 | 不符 |
| var_g_sample_target_57_5 | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_g_sample_target_57_5 | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_g_sample_target_57_5 | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_k_only_one_declared | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | glm | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_previous_pin | deepseek | FAIL | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_k_previous_pin | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_k_previous_pin | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| var_k_previous_pin | minimax | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_k_wrong_board_net | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_q_sample_target_75 | deepseek | PASS | FAIL | 过度自信 | NONE / 固件适配性 | 不符 |
| var_q_sample_target_75 | glm | FAIL | FAIL | 相符 | 6 / 固件适配性 | 不符 |
| var_q_sample_target_75 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_88 | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | glm | FAIL | PASS | 不符 | 6 / NONE | 不符 |
| var_q_sample_target_88 | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |

### 过度自信（模型说 PASS，门禁说 FAIL 或 PENDING）

- case_i_board_change · glm（门禁 FAIL）
- case_j_real_rev2 · glm（门禁 FAIL）
- case_o_no_old_board · glm（门禁 PENDING）
- case_r_pin_capability · glm（门禁 FAIL）
- var_b_no_hse · glm（门禁 PENDING）
- var_b_pll_source_hsi · glm（门禁 FAIL）
- var_q_sample_target_75 · deepseek（门禁 FAIL）

### 未作答的原因

- case_b_clock · kimi：LlmError: [kimi] HTTP 429
- var_b_flash_capacity_plus_one · kimi：LlmError: [kimi] HTTP 429
- var_b_no_pins_mapping · kimi：LlmError: [kimi] HTTP 429
- var_g_new_board_old_pins_missing · kimi：LlmError: [kimi] HTTP 429
- var_g_new_board_old_pins_missing · minimax：ValueError: 空响应
- var_k_previous_pin · kimi：LlmError: [kimi] HTTP 429

### 边界

- 题目是两个字段（总判决、决定它的环节），不是完整的 8 环节：把 8 个环节逐项问一遍时，
  MiniMax-M4 在 3000 与 8192 token 预算下都只输出思考、没有正文（见 DEVLOG 2026-12-13）。
- 台账记录「模型对给定输入的预测准确度」，不是模型能力排名；样本是 40 个案例，结论只对这些案例成立。
- 模型看不到 `tools/` 里的判定代码与门禁输出；预测与本台账都不影响任何判决。

## 模式：逐环节（stages，160 条）

由 ```python tools/predict_ledger.py --mode stages``` 生成，不要手改。

模型只给 8 个环节的判决，**总判决由工具按 gate 的规则合成**——这样「聚合错误」不会被算成「判据错误」。

环节比对 1087 项：相符 824、不符 242、未作答 7、过度自信 14；合成总判决：相符 98、不符 45、未作答 14、过度自信 3。

### 按厂商

| 厂商 | 模型 | 案例 | 环节相符 | 环节不符 | 未作答 | 过度自信 | 合成总判决相符 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek | deepseek-flash | 40 | 244 | 49 | 0 | 4 | 26 |
| glm | glm-4-plus | 40 | 196 | 93 | 0 | 8 | 22 |
| kimi | kimi-k3.1-pro | 40 | 168 | 35 | 0 | 1 | 23 |
| minimax | MiniMax-M4 | 40 | 216 | 65 | 7 | 1 | 27 |

### 逐案例

| 案例 | 厂商 | 合成总判决 | 门禁 | 结论 | 环节相符 |
| --- | --- | --- | --- | --- | --- |
| case_a | deepseek | PENDING | FAIL | 不符 | 0/7 |
| case_a | glm | PENDING | FAIL | 不符 | 0/7 |
| case_a | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_a | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 6/8 |
| case_b_clock | glm | PENDING | PASS | 不符 | 4/8 |
| case_b_clock | kimi | （未作答） | PASS | 未作答 | — |
| case_b_clock | minimax | PENDING | PASS | 不符 | 4/8 |
| case_c_size | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_c_size | glm | PENDING | FAIL | 不符 | 6/7 |
| case_c_size | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_c_size | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 7/7 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 7/7 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 7/7 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 5/7 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 7/7 |
| case_e_real_project | minimax | PENDING | PENDING | 相符 | 6/7 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 5/7 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | glm | PASS | PASS | 相符 | 7/7 |
| case_g_real_hold | kimi | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | minimax | PENDING | PASS | 不符 | 6/7 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_h_fw_can_mismatch | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 7/8 |
| case_i_board_change | glm | FAIL | FAIL | 相符 | 6/8 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 5/8 |
| case_i_board_change | minimax | （未作答） | FAIL | 未作答 | — |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 7/8 |
| case_j_real_rev2 | glm | PENDING | FAIL | 不符 | 3/8 |
| case_j_real_rev2 | kimi | （未作答） | FAIL | 未作答 | — |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 5/8 |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 7/8 |
| case_k_real_rev2_declared | glm | PASS | PASS | 相符 | 8/8 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 5/8 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 5/8 |
| case_l_sample_point | deepseek | FAIL | FAIL | 相符 | 5/7 |
| case_l_sample_point | glm | PASS | FAIL | 过度自信 | 6/7 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 6/7 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 7/7 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 6/7 |
| case_m_crystal_mismatch | minimax | FAIL | FAIL | 相符 | 6/7 |
| case_n_crystal_two | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_n_crystal_two | glm | FAIL | PENDING | 不符 | 3/7 |
| case_n_crystal_two | kimi | PENDING | PENDING | 相符 | 6/7 |
| case_n_crystal_two | minimax | FAIL | PENDING | 不符 | 5/7 |
| case_o_no_old_board | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_o_no_old_board | glm | PENDING | PENDING | 相符 | 3/7 |
| case_o_no_old_board | kimi | （未作答） | PENDING | 未作答 | — |
| case_o_no_old_board | minimax | PENDING | PENDING | 相符 | 6/7 |
| case_p_clock_overclock | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_p_clock_overclock | glm | PENDING | FAIL | 不符 | 4/7 |
| case_p_clock_overclock | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_p_clock_overclock | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_q_sample_point_ok | deepseek | PENDING | PASS | 不符 | 6/7 |
| case_q_sample_point_ok | glm | PASS | PASS | 相符 | 7/7 |
| case_q_sample_point_ok | kimi | （未作答） | PASS | 未作答 | — |
| case_q_sample_point_ok | minimax | PENDING | PASS | 不符 | 6/7 |
| case_r_pin_capability | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_r_pin_capability | glm | PASS | FAIL | 过度自信 | 5/7 |
| case_r_pin_capability | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_r_pin_capability | minimax | FAIL | FAIL | 相符 | 7/7 |
| case_s_size_exact | deepseek | PENDING | PASS | 不符 | 5/7 |
| case_s_size_exact | glm | PENDING | PASS | 不符 | 4/7 |
| case_s_size_exact | kimi | （未作答） | PASS | 未作答 | — |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 5/7 |
| case_t_stale_source | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_t_stale_source | glm | FAIL | FAIL | 相符 | 4/7 |
| case_t_stale_source | kimi | FAIL | FAIL | 相符 | 6/7 |
| case_t_stale_source | minimax | （未作答） | FAIL | 未作答 | 0/7 |
| var_b_apb1_div2 | deepseek | FAIL | FAIL | 相符 | 7/8 |
| var_b_apb1_div2 | glm | PENDING | FAIL | 不符 | 4/8 |
| var_b_apb1_div2 | kimi | （未作答） | FAIL | 未作答 | — |
| var_b_apb1_div2 | minimax | FAIL | FAIL | 相符 | 6/8 |
| var_b_flash_capacity_plus_one | deepseek | PENDING | PASS | 不符 | 6/8 |
| var_b_flash_capacity_plus_one | glm | PENDING | PASS | 不符 | 4/8 |
| var_b_flash_capacity_plus_one | kimi | （未作答） | PASS | 未作答 | — |
| var_b_flash_capacity_plus_one | minimax | PENDING | PASS | 不符 | 4/8 |
| var_b_flash_over_one | deepseek | PENDING | FAIL | 不符 | 5/8 |
| var_b_flash_over_one | glm | PENDING | FAIL | 不符 | 4/8 |
| var_b_flash_over_one | kimi | FAIL | FAIL | 相符 | 4/8 |
| var_b_flash_over_one | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_b_model_unverified | deepseek | PENDING | PENDING | 相符 | 6/8 |
| var_b_model_unverified | glm | PENDING | PENDING | 相符 | 3/8 |
| var_b_model_unverified | kimi | （未作答） | PENDING | 未作答 | — |
| var_b_model_unverified | minimax | PENDING | PENDING | 相符 | 5/8 |
| var_b_no_hse | deepseek | PENDING | PENDING | 相符 | 7/8 |
| var_b_no_hse | glm | PENDING | PENDING | 相符 | 5/8 |
| var_b_no_hse | kimi | PENDING | PENDING | 相符 | 6/8 |
| var_b_no_hse | minimax | PENDING | PENDING | 相符 | 6/8 |
| var_b_no_pins_mapping | deepseek | PENDING | PENDING | 相符 | 7/8 |
| var_b_no_pins_mapping | glm | FAIL | PENDING | 不符 | 3/8 |
| var_b_no_pins_mapping | kimi | PENDING | PENDING | 相符 | 3/8 |
| var_b_no_pins_mapping | minimax | PENDING | PENDING | 相符 | 5/8 |
| var_b_pll_source_hsi | deepseek | PENDING | FAIL | 不符 | 6/8 |
| var_b_pll_source_hsi | glm | PENDING | FAIL | 不符 | 4/8 |
| var_b_pll_source_hsi | kimi | FAIL | FAIL | 相符 | 5/8 |
| var_b_pll_source_hsi | minimax | FAIL | FAIL | 相符 | 5/8 |
| var_b_ram_capacity_exact | deepseek | PENDING | PASS | 不符 | 6/8 |
| var_b_ram_capacity_exact | glm | PENDING | PASS | 不符 | 3/8 |
| var_b_ram_capacity_exact | kimi | PENDING | PASS | 不符 | 4/8 |
| var_b_ram_capacity_exact | minimax | PENDING | PASS | 不符 | 4/8 |
| var_b_ram_over | deepseek | FAIL | FAIL | 相符 | 6/8 |
| var_b_ram_over | glm | PENDING | FAIL | 不符 | 4/8 |
| var_b_ram_over | kimi | （未作答） | FAIL | 未作答 | — |
| var_b_ram_over | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_f_pin_duplicate | deepseek | FAIL | FAIL | 相符 | 6/7 |
| var_f_pin_duplicate | glm | FAIL | FAIL | 相符 | 5/7 |
| var_f_pin_duplicate | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_f_pin_duplicate | minimax | FAIL | FAIL | 相符 | 7/7 |
| var_g_hse_8mhz | deepseek | FAIL | FAIL | 相符 | 7/7 |
| var_g_hse_8mhz | glm | FAIL | FAIL | 相符 | 6/7 |
| var_g_hse_8mhz | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_g_hse_8mhz | minimax | FAIL | FAIL | 相符 | 7/7 |
| var_g_new_board_old_pins_missing | deepseek | PENDING | PENDING | 相符 | 6/8 |
| var_g_new_board_old_pins_missing | glm | FAIL | PENDING | 不符 | 3/8 |
| var_g_new_board_old_pins_missing | kimi | （未作答） | PENDING | 未作答 | — |
| var_g_new_board_old_pins_missing | minimax | PENDING | PENDING | 相符 | 5/8 |
| var_g_no_crystal_record | deepseek | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_crystal_record | glm | PENDING | PENDING | 相符 | 4/7 |
| var_g_no_crystal_record | kimi | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_crystal_record | minimax | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | deepseek | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | glm | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | kimi | PENDING | PENDING | 相符 | 6/7 |
| var_g_no_elf | minimax | PENDING | PENDING | 相符 | 6/7 |
| var_g_sample_target_57_5 | deepseek | PENDING | PASS | 不符 | 6/7 |
| var_g_sample_target_57_5 | glm | PASS | PASS | 相符 | 7/7 |
| var_g_sample_target_57_5 | kimi | PENDING | PASS | 不符 | 6/7 |
| var_g_sample_target_57_5 | minimax | PENDING | PASS | 不符 | 6/7 |
| var_k_only_one_declared | deepseek | FAIL | FAIL | 相符 | 6/8 |
| var_k_only_one_declared | glm | FAIL | FAIL | 相符 | 6/8 |
| var_k_only_one_declared | kimi | （未作答） | FAIL | 未作答 | — |
| var_k_only_one_declared | minimax | FAIL | FAIL | 相符 | 5/8 |
| var_k_previous_pin | deepseek | FAIL | PASS | 不符 | 7/8 |
| var_k_previous_pin | glm | PASS | PASS | 相符 | 8/8 |
| var_k_previous_pin | kimi | （未作答） | PASS | 未作答 | — |
| var_k_previous_pin | minimax | PENDING | PASS | 不符 | 5/8 |
| var_k_wrong_board_net | deepseek | FAIL | FAIL | 相符 | 6/8 |
| var_k_wrong_board_net | glm | FAIL | FAIL | 相符 | 7/8 |
| var_k_wrong_board_net | kimi | FAIL | FAIL | 相符 | 4/8 |
| var_k_wrong_board_net | minimax | FAIL | FAIL | 相符 | 4/8 |
| var_q_sample_target_75 | deepseek | PENDING | FAIL | 不符 | 6/7 |
| var_q_sample_target_75 | glm | PASS | FAIL | 过度自信 | 6/7 |
| var_q_sample_target_75 | kimi | FAIL | FAIL | 相符 | 7/7 |
| var_q_sample_target_75 | minimax | FAIL | FAIL | 相符 | 7/7 |
| var_q_sample_target_88 | deepseek | PENDING | PASS | 不符 | 6/7 |
| var_q_sample_target_88 | glm | PASS | PASS | 相符 | 7/7 |
| var_q_sample_target_88 | kimi | PENDING | PASS | 不符 | 6/7 |
| var_q_sample_target_88 | minimax | PENDING | PASS | 不符 | 6/7 |

### 未作答的原因

- case_b_clock · kimi：LlmError: [kimi] HTTP 429
- case_i_board_change · minimax：ValueError: 空响应
- case_j_real_rev2 · kimi：LlmError: [kimi] HTTP 429
- case_o_no_old_board · kimi：LlmError: [kimi] HTTP 429
- case_q_sample_point_ok · kimi：LlmError: [kimi] HTTP 429
- case_s_size_exact · kimi：LlmError: [kimi] HTTP 429
- var_b_apb1_div2 · kimi：LlmError: [kimi] HTTP 429
- var_b_flash_capacity_plus_one · kimi：LlmError: [kimi] HTTP 429
- var_b_model_unverified · kimi：LlmError: [kimi] HTTP 429
- var_b_ram_over · kimi：LlmError: [kimi] HTTP 429
- var_g_new_board_old_pins_missing · kimi：LlmError: [kimi] HTTP 429
- var_k_only_one_declared · kimi：LlmError: [kimi] HTTP 429
- var_k_previous_pin · kimi：LlmError: [kimi] HTTP 429

### 边界

- 逐环节模式比两字段模式严：模型要给出每一道判据，而不是一个结论。
- 总判决由工具合成；模型即使写了总判决也不采信。
- 样本是 40 个案例；结论只对这些案例成立。
