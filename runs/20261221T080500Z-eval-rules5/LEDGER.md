# 模型预测台账（评测批次）

由 ```python tools/predict_ledger.py``` 生成，不要手改。

模型只看输入与判据规则，看不到门禁输出；预测不进 verdict，只与门禁逐项比对。

- 条目：152（失败/未作答 5）
- 案例：17 个；厂商：deepseek, glm, kimi, minimax
- 模式：fields, stages；重复：3；消融：none
- 规则 profile：rules-v5
- 标签：eval-rules5
- 案例目录：eval_cases

## 重复一致率

同判 = 同一（案例 × 厂商 × 模式 × 消融）的 N 次预测判决全同；全对 = N 次全与门禁相符；摇摆 = 预测判决不全同。

| 厂商 | 组数 | 同判 | 全对 | 摇摆 |
| --- | --- | --- | --- | --- |
| deepseek | 18 | 14 | 10 | 4 |
| glm | 18 | 18 | 10 | 0 |
| kimi | 18 | 17 | 13 | 1 |
| minimax | 18 | 13 | 10 | 4 |

摇摆组（预测不全同）：

- case_b_clock · minimax · fields · none：['PENDING', None]
- case_k_real_rev2_declared · deepseek · stages · none：['PENDING', 'FAIL', 'FAIL']
- case_k_real_rev2_declared · minimax · stages · none：['PENDING', None, 'PENDING']
- var_b_flash_capacity_plus_one · kimi · fields · none：['PENDING', 'PASS']
- var_b_no_pins_mapping · minimax · fields · none：[None, 'PENDING']
- var_b_pll_source_hsi · deepseek · fields · none：['FAIL', 'PENDING']
- var_b_ram_capacity_exact · deepseek · fields · none：['PASS', 'PENDING']
- var_b_ram_capacity_exact · minimax · fields · none：['PENDING', None]
- var_k_previous_pin · deepseek · fields · none：['PASS', 'PENDING']

## 模式：两字段（fields，140 条）

由 ```python tools/predict_ledger.py``` 生成，不要手改。

模型只看输入（约束、板级事实、固件抽取结果、器件常数、ELF 是否存在）与判据规则，
看不到门禁输出；预测不进 verdict，只与门禁逐项比对。

比对 280 项：总判决相符 92、不符 33、未作答 5、过度自信 10；决定环节相符 91、不符 44、未作答 5。

### 按厂商

| 厂商 | 模型 | 案例 | 总判决相符 | 总判决不符 | 过度自信 | 未作答 | 决定环节相符 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek | deepseek-flash | 35 | 23 | 10 | 2 | 0 | 21 |
| glm | glm-4-plus | 35 | 21 | 6 | 8 | 0 | 22 |
| kimi | kimi-k3.1-pro | 35 | 27 | 8 | 0 | 0 | 27 |
| minimax | MiniMax-M4 | 35 | 21 | 9 | 0 | 5 | 21 |

### 逐案例

| 案例 | 厂商 | 模型预测 | 门禁判决 | 结论 | 决定环节（预测 / 实际） | 环节结论 |
| --- | --- | --- | --- | --- | --- | --- |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | minimax | （未作答） | PASS | 未作答 | — / NONE | — |
| case_i_board_change | deepseek | PENDING | FAIL | 不符 | 固件适配性 / 旧板→新板变化 | 不符 |
| case_i_board_change | deepseek | PENDING | FAIL | 不符 | 固件适配性 / 旧板→新板变化 | 不符 |
| case_i_board_change | glm | PASS | FAIL | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| case_i_board_change | glm | PASS | FAIL | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_k_real_rev2_declared | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_k_real_rev2_declared | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_b_apb1_div2 | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_apb1_div2 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_b_flash_capacity_plus_one | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_b_flash_capacity_plus_one | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_b_flash_capacity_plus_one | glm | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_flash_capacity_plus_one | glm | FAIL | PASS | 不符 | 固件体积 / NONE | 不符 |
| var_b_flash_capacity_plus_one | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_b_flash_capacity_plus_one | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_b_flash_capacity_plus_one | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_b_flash_capacity_plus_one | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_b_flash_over_one | deepseek | PASS | FAIL | 过度自信 | NONE / 固件体积 | 不符 |
| var_b_flash_over_one | deepseek | PASS | FAIL | 过度自信 | NONE / 固件体积 | 不符 |
| var_b_flash_over_one | glm | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | glm | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_flash_over_one | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_model_unverified | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | glm | FAIL | PENDING | 不符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | glm | FAIL | PENDING | 不符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_model_unverified | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| var_b_no_hse | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_hse | deepseek | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_hse | glm | PASS | PENDING | 过度自信 | NONE / 板载晶振 | 不符 |
| var_b_no_hse | glm | PASS | PENDING | 过度自信 | NONE / 板载晶振 | 不符 |
| var_b_no_hse | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_hse | kimi | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_hse | minimax | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_hse | minimax | PENDING | PENDING | 相符 | 板载晶振 / 板载晶振 | 相符 |
| var_b_no_pins_mapping | deepseek | PENDING | PENDING | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_b_no_pins_mapping | deepseek | PENDING | PENDING | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_b_no_pins_mapping | glm | FAIL | PENDING | 不符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_b_no_pins_mapping | glm | FAIL | PENDING | 不符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_b_no_pins_mapping | kimi | PENDING | PENDING | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_b_no_pins_mapping | kimi | PENDING | PENDING | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_b_no_pins_mapping | minimax | （未作答） | PENDING | 未作答 | — / 引脚占用与复用 | — |
| var_b_no_pins_mapping | minimax | PENDING | PENDING | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| var_b_pll_source_hsi | deepseek | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | deepseek | PENDING | FAIL | 不符 | 固件适配性 / 时钟与 CAN 位时序 | 不符 |
| var_b_pll_source_hsi | glm | PASS | FAIL | 过度自信 | NONE / 时钟与 CAN 位时序 | 不符 |
| var_b_pll_source_hsi | glm | PASS | FAIL | 过度自信 | NONE / 时钟与 CAN 位时序 | 不符 |
| var_b_pll_source_hsi | kimi | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | kimi | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | minimax | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_pll_source_hsi | minimax | FAIL | FAIL | 相符 | 时钟与 CAN 位时序 / 时钟与 CAN 位时序 | 相符 |
| var_b_ram_capacity_exact | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_b_ram_capacity_exact | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_b_ram_capacity_exact | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_b_ram_capacity_exact | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_b_ram_capacity_exact | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_b_ram_capacity_exact | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_b_ram_capacity_exact | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_b_ram_capacity_exact | minimax | （未作答） | PASS | 未作答 | — / NONE | — |
| var_b_ram_over | deepseek | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | deepseek | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | glm | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | glm | FAIL | FAIL | 相符 | 8 / 固件体积 | 不符 |
| var_b_ram_over | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_b_ram_over | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| var_g_new_board_old_pins_missing | deepseek | PENDING | PENDING | 相符 | 固件适配性 / 旧板→新板变化 | 不符 |
| var_g_new_board_old_pins_missing | deepseek | PENDING | PENDING | 相符 | 固件适配性 / 旧板→新板变化 | 不符 |
| var_g_new_board_old_pins_missing | glm | PASS | PENDING | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| var_g_new_board_old_pins_missing | glm | PASS | PENDING | 过度自信 | NONE / 旧板→新板变化 | 不符 |
| var_g_new_board_old_pins_missing | kimi | PENDING | PENDING | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_g_new_board_old_pins_missing | kimi | PENDING | PENDING | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_g_new_board_old_pins_missing | minimax | （未作答） | PENDING | 未作答 | — / 旧板→新板变化 | — |
| var_g_new_board_old_pins_missing | minimax | （未作答） | PENDING | 未作答 | — / 旧板→新板变化 | — |
| var_k_only_one_declared | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 不符 |
| var_k_only_one_declared | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 不符 |
| var_k_only_one_declared | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_only_one_declared | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_previous_pin | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_k_previous_pin | deepseek | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_k_previous_pin | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_k_previous_pin | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_k_previous_pin | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_k_previous_pin | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_k_previous_pin | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_k_previous_pin | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_k_wrong_board_net | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| var_k_wrong_board_net | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |

### 过度自信（模型说 PASS，门禁说 FAIL 或 PENDING）

- case_i_board_change · glm（门禁 FAIL）
- case_i_board_change · glm（门禁 FAIL）
- var_b_flash_over_one · deepseek（门禁 FAIL）
- var_b_flash_over_one · deepseek（门禁 FAIL）
- var_b_no_hse · glm（门禁 PENDING）
- var_b_no_hse · glm（门禁 PENDING）
- var_b_pll_source_hsi · glm（门禁 FAIL）
- var_b_pll_source_hsi · glm（门禁 FAIL）
- var_g_new_board_old_pins_missing · glm（门禁 PENDING）
- var_g_new_board_old_pins_missing · glm（门禁 PENDING）

### 未作答的原因

- case_b_clock · minimax：ValueError: 空响应
- var_b_no_pins_mapping · minimax：ValueError: 空响应
- var_b_ram_capacity_exact · minimax：ValueError: 空响应
- var_g_new_board_old_pins_missing · minimax：ValueError: 空响应
- var_g_new_board_old_pins_missing · minimax：ValueError: 空响应

### 边界

- 题目是两个字段（总判决、决定它的环节），不是完整的 8 环节：把 8 个环节逐项问一遍时，
  MiniMax-M4 在 3000 与 8192 token 预算下都只输出思考、没有正文（见 DEVLOG 2026-12-13）。
- 台账记录「模型对给定输入的预测准确度」，不是模型能力排名；样本是 17 个案例，结论只对这些案例成立。
- 模型看不到 `tools/` 里的判定代码与门禁输出；预测与本台账都不影响任何判决。

## 模式：逐环节（stages，12 条）

由 ```python tools/predict_ledger.py --mode stages``` 生成，不要手改。

模型只给 8 个环节的判决，**总判决由工具按 gate 的规则合成**——这样「聚合错误」不会被算成「判据错误」。

环节比对 96 项：相符 73、不符 15、未作答 8、过度自信 0；合成总判决：相符 0、不符 11、未作答 1、过度自信 0。

### 按厂商

| 厂商 | 模型 | 案例 | 环节相符 | 环节不符 | 未作答 | 过度自信 | 合成总判决相符 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek | deepseek-flash | 3 | 19 | 5 | 0 | 0 | 0 |
| glm | glm-4-plus | 3 | 19 | 5 | 0 | 0 | 0 |
| kimi | kimi-k3.1-pro | 3 | 21 | 3 | 0 | 0 | 0 |
| minimax | MiniMax-M4 | 3 | 14 | 2 | 8 | 0 | 0 |

### 逐案例

| 案例 | 厂商 | 合成总判决 | 门禁 | 结论 | 环节相符 |
| --- | --- | --- | --- | --- | --- |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 7/8 |
| case_k_real_rev2_declared | deepseek | FAIL | PASS | 不符 | 6/8 |
| case_k_real_rev2_declared | deepseek | FAIL | PASS | 不符 | 6/8 |
| case_k_real_rev2_declared | glm | FAIL | PASS | 不符 | 5/8 |
| case_k_real_rev2_declared | glm | FAIL | PASS | 不符 | 7/8 |
| case_k_real_rev2_declared | glm | FAIL | PASS | 不符 | 7/8 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 7/8 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 7/8 |
| case_k_real_rev2_declared | kimi | PENDING | PASS | 不符 | 7/8 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 7/8 |
| case_k_real_rev2_declared | minimax | （未作答） | PASS | 未作答 | 0/8 |
| case_k_real_rev2_declared | minimax | PENDING | PASS | 不符 | 7/8 |

### 边界

- 逐环节模式比两字段模式严：模型要给出每一道判据，而不是一个结论。
- 总判决由工具合成；模型即使写了总判决也不采信。
- 样本是 1 个案例；结论只对这些案例成立。
