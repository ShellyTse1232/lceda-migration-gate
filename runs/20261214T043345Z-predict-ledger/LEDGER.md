# 模型预测台账

由 ```python tools/predict_ledger.py``` 生成，不要手改。

模型只看输入（约束、板级事实、固件抽取结果、器件常数、ELF 是否存在）与判据规则，
看不到门禁输出；预测不进 verdict，只与门禁逐项比对。

比对 104 项：总判决相符 41、不符 5、未作答 5、过度自信 1；决定环节相符 40、不符 7、未作答 5。

## 按厂商

| 厂商 | 模型 | 案例 | 总判决相符 | 总判决不符 | 过度自信 | 未作答 | 决定环节相符 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek | deepseek-flash | 13 | 9 | 4 | 0 | 0 | 9 |
| glm | glm-4-plus | 13 | 12 | 0 | 1 | 0 | 11 |
| kimi | kimi-k3.1-pro | 13 | 11 | 1 | 0 | 1 | 11 |
| minimax | MiniMax-M4 | 13 | 9 | 0 | 0 | 4 | 9 |

## 逐案例

| 案例 | 厂商 | 模型预测 | 门禁判决 | 结论 | 决定环节（预测 / 实际） | 环节结论 |
| --- | --- | --- | --- | --- | --- | --- |
| case_a | deepseek | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | minimax | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | glm | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | kimi | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 时钟与 CAN 位时序 / NONE | 不符 |
| case_b_clock | minimax | （未作答） | PASS | 未作答 | — / NONE | — |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_c_size | deepseek | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | minimax | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_c_size | glm | FAIL | FAIL | 相符 | 8 / 固件体积 | 不符 |
| case_c_size | kimi | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | glm | PASS | PENDING | 过度自信 | NONE / 型号一致性 | 不符 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | minimax | （未作答） | PENDING | 未作答 | — / 型号一致性 | — |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | minimax | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 固件体积 / NONE | 不符 |
| case_g_real_hold | minimax | （未作答） | PASS | 未作答 | — / NONE | — |
| case_g_real_hold | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | minimax | （未作答） | FAIL | 未作答 | — / 固件适配性 | — |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | glm | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | minimax | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_k_real_rev2_declared | deepseek | PENDING | PASS | 不符 | 时钟与 CAN 位时序 / NONE | 不符 |
| case_k_real_rev2_declared | minimax | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_k_real_rev2_declared | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_k_real_rev2_declared | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_l_sample_point | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | minimax | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |

## 过度自信（模型说 PASS，门禁说 FAIL 或 PENDING）

- case_d_fit · glm（门禁 PENDING）

## 未作答的原因

- case_b_clock · minimax：ValueError: 空响应
- case_e_real_project · minimax：ValueError: 空响应
- case_g_real_hold · minimax：ValueError: 空响应
- case_g_real_hold · kimi：TimeoutError: The read operation timed out
- case_h_fw_can_mismatch · minimax：ValueError: 空响应

## 边界

- 题目是两个字段（总判决、决定它的环节），不是完整的 8 环节：把 8 个环节逐项问一遍时，
  MiniMax-M4 在 3000 与 8192 token 预算下都只输出思考、没有正文（见 DEVLOG 2026-12-13）。
- 台账记录「模型对给定输入的预测准确度」，不是模型能力排名；样本是 13 个案例，结论只对这些案例成立。
- 模型看不到 `tools/` 里的判定代码与门禁输出；预测与本台账都不影响任何判决。
