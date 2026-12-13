# 模型预测台账

由 ```python tools/predict_ledger.py``` 生成，不要手改。

模型只看输入（约束、板级事实、固件抽取结果、器件常数、ELF 是否存在）与判据规则，
看不到门禁输出；预测不进 verdict，只与门禁逐项比对。

比对 52 项：总判决相符 19、不符 4、未作答 3、过度自信 0；决定环节相符 19、不符 4、未作答 3。

## 按厂商

| 厂商 | 模型 | 案例 | 总判决相符 | 总判决不符 | 过度自信 | 未作答 | 决定环节相符 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| architect | deepseek-flash | 13 | 9 | 4 | 0 | 0 | 9 |
| runner | MiniMax-M4 | 13 | 10 | 0 | 0 | 3 | 10 |

## 逐案例

| 案例 | 厂商 | 模型预测 | 门禁判决 | 结论 | 决定环节（预测 / 实际） | 环节结论 |
| --- | --- | --- | --- | --- | --- | --- |
| case_a | architect | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_a | runner | FAIL | FAIL | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_b_clock | architect | PENDING | PASS | 不符 | 时钟与 CAN 位时序 / NONE | 不符 |
| case_b_clock | runner | （未作答） | PASS | 未作答 | — / NONE | — |
| case_c_size | architect | PENDING | FAIL | 不符 | 型号一致性 / 固件体积 | 不符 |
| case_c_size | runner | FAIL | FAIL | 相符 | 固件体积 / 固件体积 | 相符 |
| case_d_fit | architect | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | runner | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | architect | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_e_real_project | runner | （未作答） | PENDING | 未作答 | — / 型号一致性 | — |
| case_f_pin_conflict | architect | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_f_pin_conflict | runner | FAIL | FAIL | 相符 | 引脚占用与复用 / 引脚占用与复用 | 相符 |
| case_g_real_hold | architect | PENDING | PASS | 不符 | 固件体积 / NONE | 不符 |
| case_g_real_hold | runner | （未作答） | PASS | 未作答 | — / NONE | — |
| case_h_fw_can_mismatch | architect | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_h_fw_can_mismatch | runner | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_i_board_change | architect | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_i_board_change | runner | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | architect | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_j_real_rev2 | runner | FAIL | FAIL | 相符 | 旧板→新板变化 / 旧板→新板变化 | 相符 |
| case_k_real_rev2_declared | architect | PENDING | PASS | 不符 | 时钟与 CAN 位时序 / NONE | 不符 |
| case_k_real_rev2_declared | runner | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_l_sample_point | architect | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | runner | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_m_crystal_mismatch | architect | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |
| case_m_crystal_mismatch | runner | FAIL | FAIL | 相符 | 板载晶振 / 板载晶振 | 相符 |

## 未作答的原因

- case_b_clock · runner：ValueError: 空响应
- case_e_real_project · runner：ValueError: 空响应
- case_g_real_hold · runner：ValueError: 空响应

## 边界

- 题目是两个字段（总判决、决定它的环节），不是完整的 8 环节：把 8 个环节逐项问一遍时，
  MiniMax-M4 在 3000 与 8192 token 预算下都只输出思考、没有正文（见 DEVLOG 2026-12-13）。
- 台账记录「模型对给定输入的预测准确度」，不是模型能力排名；样本是 13 个案例，结论只对这些案例成立。
- 模型看不到 `tools/` 里的判定代码与门禁输出；预测与本台账都不影响任何判决。
