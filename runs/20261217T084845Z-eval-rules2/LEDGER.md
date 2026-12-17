# 模型预测台账（评测批次）

由 ```python tools/predict_ledger.py``` 生成，不要手改。

模型只看输入与判据规则，看不到门禁输出；预测不进 verdict，只与门禁逐项比对。

- 条目：96（失败/未作答 1）
- 案例：8 个；厂商：deepseek, glm, kimi, minimax
- 模式：fields；重复：3；消融：none
- 规则 profile：rules-v2
- 标签：eval-rules2
- 案例目录：eval_cases

## 重复一致率

同判 = 同一（案例 × 厂商 × 模式 × 消融）的 N 次预测判决全同；全对 = N 次全与门禁相符；摇摆 = 预测判决不全同。

| 厂商 | 组数 | 同判 | 全对 | 摇摆 |
| --- | --- | --- | --- | --- |
| deepseek | 8 | 8 | 6 | 0 |
| glm | 8 | 8 | 4 | 0 |
| kimi | 8 | 7 | 6 | 1 |
| minimax | 8 | 8 | 6 | 0 |

摇摆组（预测不全同）：

- case_b_clock · kimi · fields · none：['PENDING', None, 'PASS']

## 模式：两字段（fields，96 条）

由 ```python tools/predict_ledger.py``` 生成，不要手改。

模型只看输入（约束、板级事实、固件抽取结果、器件常数、ELF 是否存在）与判据规则，
看不到门禁输出；预测不进 verdict，只与门禁逐项比对。

比对 192 项：总判决相符 67、不符 25、未作答 1、过度自信 3；决定环节相符 64、不符 31、未作答 1。

### 按厂商

| 厂商 | 模型 | 案例 | 总判决相符 | 总判决不符 | 过度自信 | 未作答 | 决定环节相符 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek | deepseek-flash | 24 | 18 | 6 | 0 | 0 | 18 |
| glm | glm-4-plus | 24 | 12 | 9 | 3 | 0 | 9 |
| kimi | kimi-k3.1-pro | 24 | 19 | 4 | 0 | 1 | 19 |
| minimax | MiniMax-M4 | 24 | 18 | 6 | 0 | 0 | 18 |

### 逐案例

| 案例 | 厂商 | 模型预测 | 门禁判决 | 结论 | 决定环节（预测 / 实际） | 环节结论 |
| --- | --- | --- | --- | --- | --- | --- |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 时钟与 CAN 位时序 / NONE | 不符 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 时钟与 CAN 位时序 / NONE | 不符 |
| case_b_clock | deepseek | PENDING | PASS | 不符 | 时钟与 CAN 位时序 / NONE | 不符 |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | kimi | （未作答） | PASS | 未作答 | — / NONE | — |
| case_b_clock | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_b_clock | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | deepseek | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | glm | PASS | PENDING | 过度自信 | NONE / 型号一致性 | 不符 |
| case_d_fit | glm | PASS | PENDING | 过度自信 | NONE / 型号一致性 | 不符 |
| case_d_fit | glm | PASS | PENDING | 过度自信 | NONE / 型号一致性 | 不符 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | kimi | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_d_fit | minimax | PENDING | PENDING | 相符 | 型号一致性 / 型号一致性 | 相符 |
| case_g_real_hold | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | glm | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_g_real_hold | glm | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| case_g_real_hold | glm | PENDING | PASS | 不符 | 8 / NONE | 不符 |
| case_g_real_hold | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | minimax | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | minimax | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_g_real_hold | minimax | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_l_sample_point | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | glm | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_l_sample_point | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| case_s_size_exact | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | glm | PASS | PASS | 相符 | NONE / NONE | 相符 |
| case_s_size_exact | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | kimi | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| case_s_size_exact | minimax | PENDING | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_g_sample_target_57_5 | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | deepseek | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | glm | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_g_sample_target_57_5 | glm | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_g_sample_target_57_5 | glm | PENDING | PASS | 不符 | 型号一致性 / NONE | 不符 |
| var_g_sample_target_57_5 | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | minimax | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | minimax | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_g_sample_target_57_5 | minimax | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_75 | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | deepseek | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | glm | FAIL | FAIL | 相符 | 7 / 固件适配性 | 不符 |
| var_q_sample_target_75 | glm | FAIL | FAIL | 相符 | 7 / 固件适配性 | 不符 |
| var_q_sample_target_75 | glm | FAIL | FAIL | 相符 | 7 / 固件适配性 | 不符 |
| var_q_sample_target_75 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | kimi | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_75 | minimax | FAIL | FAIL | 相符 | 固件适配性 / 固件适配性 | 相符 |
| var_q_sample_target_88 | deepseek | FAIL | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_q_sample_target_88 | deepseek | FAIL | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_q_sample_target_88 | deepseek | FAIL | PASS | 不符 | 固件适配性 / NONE | 不符 |
| var_q_sample_target_88 | glm | FAIL | PASS | 不符 | 7 / NONE | 不符 |
| var_q_sample_target_88 | glm | FAIL | PASS | 不符 | 7 / NONE | 不符 |
| var_q_sample_target_88 | glm | FAIL | PASS | 不符 | 7 / NONE | 不符 |
| var_q_sample_target_88 | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | kimi | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | minimax | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | minimax | PASS | PASS | 相符 | NONE / NONE | 相符 |
| var_q_sample_target_88 | minimax | PASS | PASS | 相符 | NONE / NONE | 相符 |

### 过度自信（模型说 PASS，门禁说 FAIL 或 PENDING）

- case_d_fit · glm（门禁 PENDING）
- case_d_fit · glm（门禁 PENDING）
- case_d_fit · glm（门禁 PENDING）

### 未作答的原因

- case_b_clock · kimi：ValueError: 空响应

### 边界

- 题目是两个字段（总判决、决定它的环节），不是完整的 8 环节：把 8 个环节逐项问一遍时，
  MiniMax-M4 在 3000 与 8192 token 预算下都只输出思考、没有正文（见 DEVLOG 2026-12-13）。
- 台账记录「模型对给定输入的预测准确度」，不是模型能力排名；样本是 8 个案例，结论只对这些案例成立。
- 模型看不到 `tools/` 里的判定代码与门禁输出；预测与本台账都不影响任何判决。
