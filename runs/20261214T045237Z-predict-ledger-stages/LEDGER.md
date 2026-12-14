# 模型逐环节台账

由 ```python tools/predict_ledger.py --mode stages``` 生成，不要手改。

模型只给 8 个环节的判决，**总判决由工具按 gate 的规则合成**——这样「聚合错误」不会被算成「判据错误」。

环节比对 275 项：相符 248、不符 27、未作答 0、过度自信 0；合成总判决：相符 35、不符 3、未作答 1、过度自信 0。

## 按厂商

| 厂商 | 模型 | 案例 | 环节相符 | 环节不符 | 未作答 | 过度自信 | 合成总判决相符 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek | deepseek-flash | 13 | 90 | 4 | 0 | 0 | 12 |
| glm | glm-4-plus | 13 | 71 | 23 | 0 | 0 | 11 |
| kimi | kimi-k3.1-pro | 13 | 87 | 0 | 0 | 0 | 12 |

## 逐案例

| 案例 | 厂商 | 合成总判决 | 门禁 | 结论 | 环节相符 |
| --- | --- | --- | --- | --- | --- |
| case_a | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_a | glm | FAIL | FAIL | 相符 | 1/7 |
| case_a | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_b_clock | deepseek | PASS | PASS | 相符 | 7/7 |
| case_b_clock | glm | PENDING | PASS | 不符 | 6/7 |
| case_b_clock | kimi | （未作答） | PASS | 未作答 | — |
| case_c_size | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_c_size | glm | FAIL | FAIL | 相符 | 6/7 |
| case_c_size | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 7/7 |
| case_d_fit | glm | PENDING | PENDING | 相符 | 5/7 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 7/7 |
| case_e_real_project | deepseek | PENDING | PENDING | 相符 | 6/7 |
| case_e_real_project | glm | PENDING | PENDING | 相符 | 5/7 |
| case_e_real_project | kimi | PENDING | PENDING | 相符 | 7/7 |
| case_f_pin_conflict | deepseek | FAIL | FAIL | 相符 | 6/7 |
| case_f_pin_conflict | glm | FAIL | FAIL | 相符 | 6/7 |
| case_f_pin_conflict | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_g_real_hold | deepseek | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | glm | PENDING | PASS | 不符 | 6/7 |
| case_g_real_hold | kimi | PASS | PASS | 相符 | 7/7 |
| case_h_fw_can_mismatch | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_h_fw_can_mismatch | glm | FAIL | FAIL | 相符 | 5/7 |
| case_h_fw_can_mismatch | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_i_board_change | deepseek | FAIL | FAIL | 相符 | 8/8 |
| case_i_board_change | glm | FAIL | FAIL | 相符 | 7/8 |
| case_i_board_change | kimi | FAIL | FAIL | 相符 | 8/8 |
| case_j_real_rev2 | deepseek | FAIL | FAIL | 相符 | 7/8 |
| case_j_real_rev2 | glm | FAIL | FAIL | 相符 | 5/8 |
| case_j_real_rev2 | kimi | FAIL | FAIL | 相符 | 8/8 |
| case_k_real_rev2_declared | deepseek | PASS | PASS | 相符 | 8/8 |
| case_k_real_rev2_declared | glm | PASS | PASS | 相符 | 8/8 |
| case_k_real_rev2_declared | kimi | PASS | PASS | 相符 | 8/8 |
| case_l_sample_point | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_l_sample_point | glm | FAIL | FAIL | 相符 | 5/7 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 7/7 |
| case_m_crystal_mismatch | deepseek | FAIL | FAIL | 相符 | 7/7 |
| case_m_crystal_mismatch | glm | FAIL | FAIL | 相符 | 6/7 |
| case_m_crystal_mismatch | kimi | FAIL | FAIL | 相符 | 7/7 |

## 未作答的原因

- case_b_clock · kimi：ValueError: 空响应

## 边界

- 逐环节模式比两字段模式严：模型要给出每一道判据，而不是一个结论。
- 总判决由工具合成；模型即使写了总判决也不采信。
- 样本是 13 个案例；结论只对这些案例成立。
