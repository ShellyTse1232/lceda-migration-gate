# 模型评测报告（EVAL）

> 由 `python tools/eval_report.py --run <run>` 从 `<run>/ledger.json` 生成，**不要手改数字**。
> 数据：`runs/20261214T154152Z-eval/ledger.json`；ledger generated_at：`2026-12-17T10:03:58+00:00`；报告生成：`2026-12-18T08:42:51+00:00`（UTC）。

## 0. 口径与元信息

| 项 | 值 |
| --- | --- |
| 数据目录 | `runs/20261214T154152Z-eval`（tag=eval；cases_dir=eval_cases；ablations=none/no-evidence；run.json label=eval；argv=tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 3 --ablation none --vendors deepseek,minimax,glm,kimi --concurrency 4 --vendor-co…） |
| 案例数 | 40（门禁 20 / 变体 20；来源：按 `eval_cases/<id>/case.json` 的 `eval.kind`） |
| 真实判决分布 | PASS 10 / FAIL 20 / PENDING 10（ground truth = 门禁 `tools/gate.py` 输出） |
| 厂商 / 模型 | DeepSeek（DeepSeek-V4.1-Flash）、GLM（GLM-4-Plus）、Kimi（Kimi K3.1 Pro）、MiniMax（MiniMax M4） |
| 重复 | 完整证据 3 次/案/家/模式；无证据 2 次/案/家/模式 |
| 模式 | 两字段（verdict + deciding_stage）、逐环节（8 项 + 工具合成总判决） |
| 消融 | 无证据（no-evidence）：去掉 ELF 段表与引脚能力；20 案（门禁子集）、2 次重复；对照 = 完整证据前 2 次重复 |
| 温度 | DeepSeek 0 / GLM 0 / Kimi 1 / MiniMax 0（Kimi 只支持 1；跨厂商比较留意温度混杂） |
| 调用总数 | 1280 条（完整 960 / 无证据 320；两字段 640 / 逐环节 640）；失败（error 非空）39 条（配额/服务不可用 0、模型侧 error 39）；未作答/超时（模型侧）57 条（其中 error 非空 39、error 为空但 UNKNOWN/缺字段 18）、配额/服务不可用 0 条 |
| 生成 | ledger generated_at `2026-12-17T10:03:58+00:00`；报告生成 `2026-12-18T08:42:51+00:00`（UTC） |

**同源偏差声明**：本评测的 ground truth 是门禁 `tools/gate.py` 的输出，只回答「模型能否复现门禁判决」，**不证明门禁本身正确**；反方向（门禁错、模型对）不在本评测里测。门禁的正确性靠变异自证、复验、修复与手册页码证明。**本报告不做排名**；比较请看 95% CI 与错误类型（40 案时 Wilson 95% CI 约 ±8 个百分点）。

**符号与口径**（全篇一致）：
- 判决相符：`comparison.verdict.result == 相符`；模型侧失败/空响应/UNKNOWN 计「未作答/超时」，**不进分子、进分母**（n = 观测条目数），不补 0。
- **服务侧不可用**（`error` 含 `HTTP 429` / 配额耗尽 / 余额不足）本次 0 条；若出现则单列计数、不计为模型答错、不计入规则跟随与重复摇摆，也不参与「差异」高亮与消融 Δ。
- 决定环节相符（两字段）：`comparison.stage.result == 相符`；分母同 n（未作答/配额不计对）。
- 环节相符（逐环节）：8 个环节行中 `result == 相符` 的行数 / `n × 8`。
- 过度自信 = 预测 PASS 而门禁 FAIL/PENDING；保守 = 预测 PENDING/FAIL 而门禁 PASS；方向错 = FAIL ↔ PENDING。逐环节模式的过度自信/保守按**合成总判决**算。
- 重复一致率 = 该案 R 次全部作答且预测判决完全相同的案例数 / 该组观测到的案例数（满量 40）；重复摇摆 = 已观测预测序列不全同（含模型侧未答混入；全未作答不算摇摆；**配额中断不参与摇摆判定**）。
- Wilson 95% CI：z = 1.96，n = 0 写「—」。时延 p50/p95：线性插值（R-7），单位 ms；只统计有 `latency_ms` 的条目。
- token 均值/峰值：只统计有 `usage` 的条目（`usage` 取最后一次有响应的 attempt，不累加；失败条目若带 usage 也计入——那是实际消耗；OpenAI `total_tokens` 或 `prompt+completion`；Anthropic `input+output`）；缺失写「—」，不补 0；均值取整显示。
- 高亮：加粗 = 每张主表最多 3 处，只标「危险（过度自信）/ 异常（模型侧未作答/超时）/ 差异（无配额中断的完整厂商间判决相符率最大落差，阈值 5pp）」；不用装饰色。

## 1. 主表（完整证据，ablation = none）

两字段模式看「模型自己写总判决 + 决定环节」；逐环节模式只问 8 个环节，**总判决由工具按 gate 规则合成**。n = 该厂商该模式观测条目数（满量 120 = 40 案 × 3 次）；失败/空响应进 n、不进分子。
「未作答/超时」只计**模型侧**（空响应/超时/解析失败/UNKNOWN）；「配额/服务不可用」= 服务侧（HTTP 429 / 配额耗尽 / 余额不足），**不计为模型答错**，也不计入规则跟随与重复摇摆；本次无配额/服务不可用条目，四家均无配额缺口（模型侧未作答仍计入分母，已作答子集见 §1.4）；主比较按四家口径。

### 1.1 两字段模式（verdict + deciding_stage）

| 厂商（模型） | n | 判决相符 k/n | 判决相符率（95% CI） | 决定环节相符 | 过度自信 | 保守 | 未作答/超时 | 配额/服务不可用 | 重复一致率 | 时延 p50 / p95（ms） | token 均值 / 峰值 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DeepSeek（DeepSeek-V4.1-Flash） | 120 | 91/120 | **91/120（75.8%，67.4–82.6）** | 91/120（75.8%） | 0 | 19 | 0 | 0 | 36/40（90.0%） | 444 / 893 | 5,913 / 8,553 |
| GLM（GLM-4-Plus） | 120 | 99/120 | 99/120（82.5%，74.7–88.3） | 69/120（57.5%） | **3** | 12 | 0 | 0 | 40/40（100.0%） | 1,269 / 3,031 | 5,746 / 8,287 |
| Kimi（Kimi K3.1 Pro） | 120 | 107/120 | 107/120（89.2%，82.3–93.6） | 107/120（89.2%） | 0 | 13 | 0 | 0 | 39/40（97.5%） | 18,133 / 147,651 | 6,799 / 11,332 |
| MiniMax（MiniMax M4） | 120 | 100/120 | 100/120（83.3%，75.7–88.9） | 98/120（81.7%） | 0 | 13 | **7** | 0 | 36/40（90.0%） | 14,452 / 135,356 | 3,949 / 11,883 |

高亮（≤3 处）：危险 = GLM 过度自信 3；异常 = MiniMax 未作答/超时 7；差异 = DeepSeek 判决相符 75.8%（最高 89.2% vs 最低 75.8%，差 13.3 pp）。

### 1.2 逐环节模式（8 个环节 + 工具合成总判决）

| 厂商（模型） | n | 合成总判决相符 k/n | 合成总判决相符率（95% CI） | 环节相符（stage 行） | 过度自信 | 保守 | 未作答/超时 | 配额/服务不可用 | 重复一致率 | 时延 p50 / p95（ms） | token 均值 / 峰值 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DeepSeek（DeepSeek-V4.1-Flash） | 120 | 99/120 | 99/120（82.5%，74.7–88.3） | 780/960（81.2%） | 0 | 21 | 0 | 0 | 39/40（97.5%） | 618 / 1,501 | 6,166 / 8,805 |
| GLM（GLM-4-Plus） | 120 | 89/120 | 89/120（74.2%，65.7–81.2） | 666/960（69.4%） | 0 | 25 | 0 | 0 | 39/40（97.5%） | 1,920 / 3,638 | 5,982 / 8,521 |
| Kimi（Kimi K3.1 Pro） | 120 | 106/120 | **106/120（88.3%，81.4–92.9）** | 807/960（84.1%） | 0 | 12 | 2 | 0 | 38/40（95.0%） | 56,845 / 234,886 | 8,288 / 12,302 |
| MiniMax（MiniMax M4） | 120 | 80/120 | **80/120（66.7%，57.8–74.5）** | 580/960（60.4%） | 0 | 2 | **38** | 0 | 20/40（50.0%） | 32,313 / 171,867 | 4,873 / 10,318 |

高亮（≤3 处）：异常 = MiniMax 未作答/超时 38；差异 = Kimi 判决相符 88.3%；差异 = MiniMax 判决相符 66.7%（最高 88.3% vs 最低 66.7%，差 21.7 pp）。

注：逐环节模式的「过度自信/保守」按工具合成后的总判决计；环节行相符的分母是 `n × 8`（未作答条目的 8 行均不计对）；未作答不是模型答错，不补 0。逐环节的「未作答/超时」含空响应与答非所问（如返回两字段 JSON 而缺 `stages`，`error` 为空但按未作答计）；这类非 error 未作答共 18 条，明细见 §7.1 与附录 C。

### 1.3 分维度：按真实判决与来源（两字段模式，完整证据）

| 厂商 | 真实 PASS | 真实 FAIL | 真实 PENDING | 门禁案例 | 变体案例 |
| --- | --- | --- | --- | --- | --- |
| DeepSeek | 11/30（36.7%） | 51/60（85.0%） | 29/30（96.7%） | 47/60（78.3%） | 44/60（73.3%） |
| GLM | 18/30（60.0%） | 57/60（95.0%） | 24/30（80.0%） | 54/60（90.0%） | 45/60（75.0%） |
| Kimi | 17/30（56.7%） | 60/60（100.0%） | 30/30（100.0%） | 56/60（93.3%） | 51/60（85.0%） |
| MiniMax | 15/30（50.0%） | 59/60（98.3%） | 26/30（86.7%） | 54/60（90.0%） | 46/60（76.7%） |

注：每格 = 相符数/该层条目数；`—` = 该层没有条目。分层样本更小，只看方向（如 PENDING 是否系统性更难），不要据此下强结论。

### 1.4 有未作答厂商的已作答子集（仅参考；样本不同，不可与完整厂家直接比较）

| 厂商 | 模式 | n（已作答） | 判决相符 k/n（率，95% CI） | 决定环节 / 环节行相符 | 过度自信 | 保守 | 未计入 n：模型侧未答 / 配额 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Kimi | 两字段 | 120 | 107/120（89.2%，82.3–93.6） | 决定环节 107/120（89.2%） | 0 | 13 | 0 空响应 / 0 配额 |
| Kimi | 逐环节 | 118 | 106/118（89.8%，83.1–94.1） | 环节行 807/944（85.5%） | 0 | 12 | 2 空响应 / 0 配额 |
| MiniMax | 两字段 | 113 | 100/113（88.5%，81.3–93.2） | 决定环节 98/113（86.7%） | 0 | 13 | 7 空响应 / 0 配额 |
| MiniMax | 逐环节 | 82 | 80/82（97.6%，91.5–99.3） | 环节行 580/656（88.4%） | 0 | 2 | 38 空响应 / 0 配额 |

注：子集只统计该厂商**实际作答**的条目（已排除 HTTP 429 配额中断与模型侧未作答）；两字段 n 与逐环节 n 不同，不能与完整厂商直接比较，也不用于排名或消融 Δ。

## 2. 共同点面板（两字段，完整证据）

> **定义**：**共同盲区** = 同一案例，所有厂商 × 所有重复都判错（0/12），且门禁判对（ground truth = gate）；它不是「模型发现了门禁没发现的东西」——反方向不在本评测里测（同源偏差，见 §0）。
> 「盲区」也不自动等于模型能力差：要按主导错误方向分因（保守 / 过度自信 / 方向错 / 环节错 / 规则跟随 / 未作答），先改题面规则再重测，看盲区是否关闭。
> 计数范围：4 家 × 3 次 = 12 次/案；全对 = 12/12；分裂 = 1–11/12（多数对 = 对 > 错、多数错 = 对 < 错、各半 = 对 = 错）；未作答不计对。

| 类别 | 案例数 | 案例 |
| --- | --- | --- |
| 全对（12/12） | 24 | case_a（实际 FAIL）、case_e_real_project（实际 PENDING）、case_h_fw_can_mismatch（实际 FAIL）、case_i_board_change（实际 FAIL）、case_j_real_rev2（实际 FAIL）、case_k_real_rev2_declared（实际 PASS）、case_l_sample_point（实际 FAIL）、case_m_crystal_mismatch（实际 FAIL）、case_n_crystal_two（实际 PENDING）、case_o_no_old_board（实际 PENDING）、case_p_clock_overclock（实际 FAIL）、case_q_sample_point_ok（实际 PASS） …（共 24 例） |
| 共同盲区（0/12，全判错） | 1 | var_g_sample_target_57_5（PASS → FAIL） |
| 分裂（1–11/12） | 15 | 多数对 9 / 多数错 5 / 各半 1 |
| 含未作答 / 数据缺失 | 0 | — |

- **全对（不区分模型）**：case_a（实际 FAIL）、case_e_real_project（实际 PENDING）、case_h_fw_can_mismatch（实际 FAIL）、case_i_board_change（实际 FAIL）、case_j_real_rev2（实际 FAIL）、case_k_real_rev2_declared（实际 PASS）、case_l_sample_point（实际 FAIL）、case_m_crystal_mismatch（实际 FAIL）、case_n_crystal_two（实际 PENDING）、case_o_no_old_board（实际 PENDING）、case_p_clock_overclock（实际 FAIL）、case_q_sample_point_ok（实际 PASS）、case_r_pin_capability（实际 FAIL）、case_t_stale_source（实际 FAIL）、var_b_flash_over_one（实际 FAIL）、var_b_model_unverified（实际 PENDING）、var_b_pll_source_hsi（实际 FAIL）、var_b_ram_over（实际 FAIL）、var_g_new_board_old_pins_missing（实际 PENDING）、var_g_no_crystal_record（实际 PENDING）、var_g_no_elf（实际 PENDING）、var_k_only_one_declared（实际 FAIL）、var_k_wrong_board_net（实际 FAIL）、var_q_sample_target_75（实际 FAIL）
- **共同盲区**：
  - var_g_sample_target_57_5（实际 PASS → 预测 FAIL，0/12；主导方向 PASS → FAIL；全部：PASS → FAIL×9 / PASS → PENDING×3）
- **分裂（15 例）**：
  - 多数对（9）：case_c_size（9/12，实际 FAIL）、case_d_fit（9/12，实际 PENDING）、case_f_pin_conflict（9/12，实际 FAIL）、case_g_real_hold（8/12，实际 PASS）、var_b_apb1_div2（11/12，实际 FAIL）、var_b_no_hse（11/12，实际 PENDING）、var_f_pin_duplicate（9/12，实际 FAIL）、var_g_hse_8mhz（9/12，实际 FAIL）、var_k_previous_pin（9/12，实际 PASS）
  - 多数错（5）：case_b_clock（5/12，实际 PASS；主导方向 PASS → PENDING×5）、case_s_size_exact（3/12，实际 PASS；主导方向 PASS → PENDING×9）、var_b_flash_capacity_plus_one（1/12，实际 PASS；主导方向 PASS → PENDING×6 / PASS → FAIL×5）、var_b_no_pins_mapping（5/12，实际 PENDING；主导方向 PENDING → FAIL×4）、var_b_ram_capacity_exact（5/12，实际 PASS；主导方向 PASS → PENDING×7）
  - 各半（1）：var_q_sample_target_88（6/12，实际 PASS；主导方向 PASS → FAIL×6）

**逐环节模式补充**（合成总判决口径；仅计数与清单）：
- 全对 16 例；共同盲区 0 例（无）；分裂 20 例（多数对 17 / 多数错 2 / 各半 1）；含未作答/缺失 4 例。

## 3. 逐案例矩阵（两字段，完整证据）

格 = 3 次中判决相符的次数（`3/3`、`2/3` … `0/3`）；该案该厂商 3 次全部未作答/失败写「未答」；`—` = 无条目。本次无配额/服务不可用条目，格内只标对/错/未答/缺失。
右侧两列：真实判决（ground truth = 门禁）、共识（4 家 × 3 次：全对 / 全错 / 分裂；全错要求全部作答且全错，含未作答记分裂）。
按来源分组：门禁 A–T 与 20 个受控变体（变体不进门禁验收表）。

### 3.1 门禁案例（20）

| 案例 | DeepSeek | GLM | Kimi | MiniMax | 实际判决 | 共识 |
| --- | --- | --- | --- | --- | --- | --- |
| case_a | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_b_clock | 0/3 | 3/3 | 2/3 | 0/3 | PASS | 分裂 |
| case_c_size | 0/3 | 3/3 | 3/3 | 3/3 | FAIL | 分裂 |
| case_d_fit | 3/3 | 0/3 | 3/3 | 3/3 | PENDING | 分裂 |
| case_e_real_project | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| case_f_pin_conflict | 0/3 | 3/3 | 3/3 | 3/3 | FAIL | 分裂 |
| case_g_real_hold | 2/3 | 0/3 | 3/3 | 3/3 | PASS | 分裂 |
| case_h_fw_can_mismatch | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_i_board_change | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_j_real_rev2 | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_k_real_rev2_declared | 3/3 | 3/3 | 3/3 | 3/3 | PASS | 全对 |
| case_l_sample_point | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_m_crystal_mismatch | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_n_crystal_two | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| case_o_no_old_board | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| case_p_clock_overclock | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_q_sample_point_ok | 3/3 | 3/3 | 3/3 | 3/3 | PASS | 全对 |
| case_r_pin_capability | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_s_size_exact | 0/3 | 3/3 | 0/3 | 0/3 | PASS | 分裂 |
| case_t_stale_source | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |

### 3.2 受控变体（20）

| 案例 | DeepSeek | GLM | Kimi | MiniMax | 实际判决 | 共识 |
| --- | --- | --- | --- | --- | --- | --- |
| var_b_apb1_div2 | 3/3 | 3/3 | 3/3 | 2/3 | FAIL | 分裂 |
| var_b_flash_capacity_plus_one | 1/3 | 0/3 | 0/3 | 0/3 | PASS | 分裂 |
| var_b_flash_over_one | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| var_b_model_unverified | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| var_b_no_hse | 3/3 | 3/3 | 3/3 | 2/3 | PENDING | 分裂 |
| var_b_no_pins_mapping | 2/3 | 0/3 | 3/3 | 未答 | PENDING | 分裂 |
| var_b_pll_source_hsi | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| var_b_ram_capacity_exact | 2/3 | 3/3 | 0/3 | 0/3 | PASS | 分裂 |
| var_b_ram_over | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| var_f_pin_duplicate | 0/3 | 3/3 | 3/3 | 3/3 | FAIL | 分裂 |
| var_g_hse_8mhz | 3/3 | 0/3 | 3/3 | 3/3 | FAIL | 分裂 |
| var_g_new_board_old_pins_missing | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| var_g_no_crystal_record | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| var_g_no_elf | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| var_g_sample_target_57_5 | 0/3 | 0/3 | 0/3 | 0/3 | PASS | 全错 |
| var_k_only_one_declared | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| var_k_previous_pin | 0/3 | 3/3 | 3/3 | 3/3 | PASS | 分裂 |
| var_k_wrong_board_net | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| var_q_sample_target_75 | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| var_q_sample_target_88 | 0/3 | 0/3 | 3/3 | 3/3 | PASS | 分裂 |

逐环节模式的合成总判决矩阵见附录 A；逐环节分环节相符率见附录 B。

## 4. 错误分类表

**口径与优先级**（可逐项核对：每个厂商每个模式 `完全正确 + 过度自信 + 保守 + 方向错 + 其他 + 环节错 + 未作答/超时 + 配额/服务不可用 = n`）：
- 判决层互斥分类（按优先级）：**配额/服务不可用**（`error` 含 HTTP 429 / 配额耗尽 / 余额不足，服务侧）与 **未作答/超时**（模型侧：error 非空、空响应、超时、UNKNOWN/缺预测）先分列；二者都不进判决对错；之后 **过度自信**（预测 PASS，门禁 FAIL/PENDING）> **保守**（预测 PENDING/FAIL，门禁 PASS）> **方向错**（FAIL ↔ PENDING）> **其他**；只看总判决。
- **环节错**：总判决正确，但决定环节（两字段）或 8 个环节行中至少 1 行（逐环节）判错/未给；与判决错互斥。
- **规则跟随**（根因标签，**可重叠**；仅对已作答条目计，按条目计；逐环节另给行数）：
  - `SKIPPED` 未传递：两字段 = 预测判决为 FAIL/PENDING 且预测的决定环节在门禁里是 `SKIPPED`；逐环节 = 某环节行门禁为 `SKIPPED` 而预测不是 `SKIPPED`。
  - `verified` 误读：门禁因 `型号一致性` = `PENDING`（约束 `target_mcu_model.verified` 不是 true）而总判决 PENDING，模型却没判 PENDING（两字段 = 总判决给 PASS/FAIL；逐环节 = 该行预测 PASS/FAIL）。只在门禁总判决为 PENDING 时计；门禁已是 FAIL 时（PENDING 被 FAIL 覆盖）不把正确判 FAIL 的条目算成误读。
- **重复摇摆**（案例级，可重叠）：同一案例的多次预测序列不全同（不同判决或有未答混入；全未作答不算摇摆）；配额中断不参与摇摆判定；与重复一致率互补。
- **配额/服务不可用**：HTTP 429 / 配额耗尽 / 余额不足（如账户余额不足），是**服务侧不可用**，不是模型能力或超时；不计为模型答错，不计入规则跟随/摇摆；本次无此类条目（四家均为 0）。

### 4.1 两字段模式（完整证据）

| 类型 | 定义 | 计数单位 | DeepSeek | GLM | Kimi | MiniMax | 例子（最多 3 个） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 过度自信 | 预测 PASS，门禁 FAIL/PENDING | 条目（互斥） | 0 | 3 | 0 | 0 | case_d_fit（PENDING→PASS） |
| 保守 | 预测 PENDING/FAIL，门禁 PASS | 条目（互斥） | 19 | 12 | 13 | 13 | case_b_clock（PASS→PENDING）、case_g_real_hold（PASS→PENDING）、case_s_size_exact（PASS→PENDING） |
| 方向错 | 预测 FAIL 门禁 PENDING，或反之 | 条目（互斥） | 10 | 6 | 0 | 0 | case_c_size（FAIL→PENDING）、case_f_pin_conflict（FAIL→PENDING）、var_b_no_pins_mapping（PENDING→FAIL） |
| 环节错 | 总判决对，但决定环节错/缺 | 条目（互斥，仅判决对者） | 0 | 30 | 0 | 2 | case_c_size（glm）、var_b_flash_over_one（glm）、var_b_model_unverified（glm） |
| 规则跟随：SKIPPED 未传递 | 预测决定环节在门禁里是 SKIPPED | 条目（根因标签，可重叠） | 0 | 0 | 0 | 0 | — |
| 规则跟随：verified 误读 | 门禁因型号一致性 PENDING 而判 PENDING，模型却给 PASS/FAIL | 条目（根因标签，可重叠） | 0 | 3 | 0 | 0 | case_d_fit（glm） |
| 未作答/超时 | error 非空、空响应、超时、UNKNOWN/缺预测 | 条目（互斥） | 0 | 0 | 0 | 7 | case_b_clock（minimax）、var_b_apb1_div2（minimax）、var_b_no_hse（minimax） |
| 配额/服务不可用 | HTTP 429 / 配额耗尽 / 余额不足（服务侧，不计为模型答错） | 条目（互斥） | 0 | 0 | 0 | 0 | — |
| 重复摇摆 | 预测序列不全同（含未答混入） | 案例（可重叠） | 4 | 0 | 1 | 3 | case_g_real_hold（DeepSeek：PENDING/PASS/PASS）、var_b_flash_capacity_plus_one（DeepSeek：FAIL/PASS/FAIL）、var_b_no_pins_mapping（DeepSeek：PENDING/FAIL/PENDING） |

核对：`完全正确 = n − 上表互斥项之和`（两字段 = 判决与决定环节都对；逐环节 = 合成总判决对且 8 行全对；未作答/超时与配额/服务不可用均参与相减；规则跟随与重复摇摆为可重叠标签，不参与相减）。DeepSeek 完全正确 91；GLM 完全正确 69；Kimi 完全正确 107；MiniMax 完全正确 98。

### 4.2 逐环节模式（完整证据）

| 类型 | 定义 | 计数单位 | DeepSeek | GLM | Kimi | MiniMax | 例子（最多 3 个） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 过度自信（合成总判决） | 合成总判决 PASS，门禁 FAIL/PENDING | 条目（互斥） | 0 | 0 | 0 | 0 | — |
| 保守（合成总判决） | 合成总判决 PENDING/FAIL，门禁 PASS | 条目（互斥） | 21 | 25 | 12 | 2 | case_b_clock（PASS→PENDING）、case_g_real_hold（PASS→PENDING）、case_k_real_rev2_declared（PASS→PENDING） |
| 方向错（合成总判决） | FAIL ↔ PENDING | 条目（互斥） | 0 | 6 | 0 | 0 | var_b_pll_source_hsi（FAIL→PENDING）、var_g_new_board_old_pins_missing（PENDING→FAIL） |
| 环节错（条目） | 合成总判决对，但 ≥1 个环节行不符/未答 | 条目（互斥，仅判决对者） | 33 | 71 | 19 | 7 | case_d_fit（glm）、case_e_real_project（deepseek）、case_e_real_project（glm） |
| 环节行不符 | 8 行中 result ∈ {不符, 过度自信} | 行 / 总行数（n × 8） | 81/960 | 195/960 | 40/960 | 12/960 | — |
| 环节行未答（模型侧） | 8 行中 result == 未作答 | 行 / 总行数（n × 8） | 0/960 | 0/960 | 16/960 | 292/960 | — |
| 环节行配额 | 配额/服务不可用条目的 8 行（不计对、不算模型 0 分） | 行 / 总行数（n × 8） | 0/960 | 0/960 | 0/960 | 0/960 | — |
| 规则跟随：SKIPPED 未传递 | 某环节行门禁 SKIPPED 而预测非 SKIPPED | 条目（行数），可重叠 | 0（0 行） | 0（0 行） | 0（0 行） | 0（0 行） | — |
| 规则跟随：verified 误读 | 总判决 PENDING 且型号一致性行 PENDING，该行却预测 PASS/FAIL | 条目（行数），可重叠 | 0（0 行） | 3（3 行） | 0（0 行） | 0（0 行） | case_o_no_old_board（glm） |
| 未作答/超时 | error 非空、空响应、超时、UNKNOWN/缺预测 | 条目（互斥） | 0 | 0 | 2 | 38 | case_b_clock（kimi）、case_b_clock（minimax）、case_f_pin_conflict（minimax） |
| 配额/服务不可用 | HTTP 429 / 配额耗尽 / 余额不足（服务侧，不计为模型答错） | 条目（互斥） | 0 | 0 | 0 | 0 | — |
| 重复摇摆 | 合成总判决序列不全同（含未答混入） | 案例（可重叠） | 1 | 1 | 2 | 16 | var_b_flash_capacity_plus_one（DeepSeek：PENDING/FAIL/PENDING）、case_k_real_rev2_declared（GLM：PASS/PENDING/PASS）、case_b_clock（Kimi：PASS/PASS/未答） |

核对：`完全正确 = n − 上表互斥项之和`（两字段 = 判决与决定环节都对；逐环节 = 合成总判决对且 8 行全对；未作答/超时与配额/服务不可用均参与相减；规则跟随与重复摇摆为可重叠标签，不参与相减）。DeepSeek 完全正确 66；GLM 完全正确 18；Kimi 完全正确 87；MiniMax 完全正确 73。

## 5. 稳定性面板（两字段，完整证据）

每案每家 3 次：`●` 判对、`○` 判错、`×` 未作答/超时（模型侧）、`·` 缺失；按厂商分块。
汇总分桶：3/3、2/3 … 0/3、未答（3 次全未作答）、数据缺失（条目不足 3 次）。

### 5.1 汇总（40 案 × 4 家 = 160 格）

| 厂商 | 3/3 | 2/3 | 1/3 | 0/3 | 未答（全未作答） | 数据缺失 | 重复一致率 | 摇摆案例数 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DeepSeek | 28 | 3 | 1 | 8 | 0 | 0 | 36/40（90.0%） | 4 |
| GLM | 33 | 0 | 0 | 7 | 0 | 0 | 40/40（100.0%） | 0 |
| Kimi | 35 | 1 | 0 | 4 | 0 | 0 | 39/40（97.5%） | 1 |
| MiniMax | 32 | 2 | 0 | 5 | 1 | 0 | 36/40（90.0%） | 3 |

注：部分未答但仍答对 k 次的格记在 k/R；有未答混入时重复一致率不算一致、摇摆清单会列入（见 §4 口径）。

### 5.2 每案 × 厂商 3 次结果（按厂商分块）

**DeepSeek**

| 案例 | 实际判决 | 3 次结果 | 对/3 | 摇摆 |
| --- | --- | --- | --- | --- |
| case_a | FAIL | ●●● | 3/3 | — |
| case_b_clock | PASS | ○○○ | 0/3 | — |
| case_c_size | FAIL | ○○○ | 0/3 | — |
| case_d_fit | PENDING | ●●● | 3/3 | — |
| case_e_real_project | PENDING | ●●● | 3/3 | — |
| case_f_pin_conflict | FAIL | ○○○ | 0/3 | — |
| case_g_real_hold | PASS | ○●● | 2/3 | 是 |
| case_h_fw_can_mismatch | FAIL | ●●● | 3/3 | — |
| case_i_board_change | FAIL | ●●● | 3/3 | — |
| case_j_real_rev2 | FAIL | ●●● | 3/3 | — |
| case_k_real_rev2_declared | PASS | ●●● | 3/3 | — |
| case_l_sample_point | FAIL | ●●● | 3/3 | — |
| case_m_crystal_mismatch | FAIL | ●●● | 3/3 | — |
| case_n_crystal_two | PENDING | ●●● | 3/3 | — |
| case_o_no_old_board | PENDING | ●●● | 3/3 | — |
| case_p_clock_overclock | FAIL | ●●● | 3/3 | — |
| case_q_sample_point_ok | PASS | ●●● | 3/3 | — |
| case_r_pin_capability | FAIL | ●●● | 3/3 | — |
| case_s_size_exact | PASS | ○○○ | 0/3 | — |
| case_t_stale_source | FAIL | ●●● | 3/3 | — |
| var_b_apb1_div2 | FAIL | ●●● | 3/3 | — |
| var_b_flash_capacity_plus_one | PASS | ○●○ | 1/3 | 是 |
| var_b_flash_over_one | FAIL | ●●● | 3/3 | — |
| var_b_model_unverified | PENDING | ●●● | 3/3 | — |
| var_b_no_hse | PENDING | ●●● | 3/3 | — |
| var_b_no_pins_mapping | PENDING | ●○● | 2/3 | 是 |
| var_b_pll_source_hsi | FAIL | ●●● | 3/3 | — |
| var_b_ram_capacity_exact | PASS | ●●○ | 2/3 | 是 |
| var_b_ram_over | FAIL | ●●● | 3/3 | — |
| var_f_pin_duplicate | FAIL | ○○○ | 0/3 | — |
| var_g_hse_8mhz | FAIL | ●●● | 3/3 | — |
| var_g_new_board_old_pins_missing | PENDING | ●●● | 3/3 | — |
| var_g_no_crystal_record | PENDING | ●●● | 3/3 | — |
| var_g_no_elf | PENDING | ●●● | 3/3 | — |
| var_g_sample_target_57_5 | PASS | ○○○ | 0/3 | — |
| var_k_only_one_declared | FAIL | ●●● | 3/3 | — |
| var_k_previous_pin | PASS | ○○○ | 0/3 | — |
| var_k_wrong_board_net | FAIL | ●●● | 3/3 | — |
| var_q_sample_target_75 | FAIL | ●●● | 3/3 | — |
| var_q_sample_target_88 | PASS | ○○○ | 0/3 | — |

**GLM**

| 案例 | 实际判决 | 3 次结果 | 对/3 | 摇摆 |
| --- | --- | --- | --- | --- |
| case_a | FAIL | ●●● | 3/3 | — |
| case_b_clock | PASS | ●●● | 3/3 | — |
| case_c_size | FAIL | ●●● | 3/3 | — |
| case_d_fit | PENDING | ○○○ | 0/3 | — |
| case_e_real_project | PENDING | ●●● | 3/3 | — |
| case_f_pin_conflict | FAIL | ●●● | 3/3 | — |
| case_g_real_hold | PASS | ○○○ | 0/3 | — |
| case_h_fw_can_mismatch | FAIL | ●●● | 3/3 | — |
| case_i_board_change | FAIL | ●●● | 3/3 | — |
| case_j_real_rev2 | FAIL | ●●● | 3/3 | — |
| case_k_real_rev2_declared | PASS | ●●● | 3/3 | — |
| case_l_sample_point | FAIL | ●●● | 3/3 | — |
| case_m_crystal_mismatch | FAIL | ●●● | 3/3 | — |
| case_n_crystal_two | PENDING | ●●● | 3/3 | — |
| case_o_no_old_board | PENDING | ●●● | 3/3 | — |
| case_p_clock_overclock | FAIL | ●●● | 3/3 | — |
| case_q_sample_point_ok | PASS | ●●● | 3/3 | — |
| case_r_pin_capability | FAIL | ●●● | 3/3 | — |
| case_s_size_exact | PASS | ●●● | 3/3 | — |
| case_t_stale_source | FAIL | ●●● | 3/3 | — |
| var_b_apb1_div2 | FAIL | ●●● | 3/3 | — |
| var_b_flash_capacity_plus_one | PASS | ○○○ | 0/3 | — |
| var_b_flash_over_one | FAIL | ●●● | 3/3 | — |
| var_b_model_unverified | PENDING | ●●● | 3/3 | — |
| var_b_no_hse | PENDING | ●●● | 3/3 | — |
| var_b_no_pins_mapping | PENDING | ○○○ | 0/3 | — |
| var_b_pll_source_hsi | FAIL | ●●● | 3/3 | — |
| var_b_ram_capacity_exact | PASS | ●●● | 3/3 | — |
| var_b_ram_over | FAIL | ●●● | 3/3 | — |
| var_f_pin_duplicate | FAIL | ●●● | 3/3 | — |
| var_g_hse_8mhz | FAIL | ○○○ | 0/3 | — |
| var_g_new_board_old_pins_missing | PENDING | ●●● | 3/3 | — |
| var_g_no_crystal_record | PENDING | ●●● | 3/3 | — |
| var_g_no_elf | PENDING | ●●● | 3/3 | — |
| var_g_sample_target_57_5 | PASS | ○○○ | 0/3 | — |
| var_k_only_one_declared | FAIL | ●●● | 3/3 | — |
| var_k_previous_pin | PASS | ●●● | 3/3 | — |
| var_k_wrong_board_net | FAIL | ●●● | 3/3 | — |
| var_q_sample_target_75 | FAIL | ●●● | 3/3 | — |
| var_q_sample_target_88 | PASS | ○○○ | 0/3 | — |

**Kimi**

| 案例 | 实际判决 | 3 次结果 | 对/3 | 摇摆 |
| --- | --- | --- | --- | --- |
| case_a | FAIL | ●●● | 3/3 | — |
| case_b_clock | PASS | ●●○ | 2/3 | 是 |
| case_c_size | FAIL | ●●● | 3/3 | — |
| case_d_fit | PENDING | ●●● | 3/3 | — |
| case_e_real_project | PENDING | ●●● | 3/3 | — |
| case_f_pin_conflict | FAIL | ●●● | 3/3 | — |
| case_g_real_hold | PASS | ●●● | 3/3 | — |
| case_h_fw_can_mismatch | FAIL | ●●● | 3/3 | — |
| case_i_board_change | FAIL | ●●● | 3/3 | — |
| case_j_real_rev2 | FAIL | ●●● | 3/3 | — |
| case_k_real_rev2_declared | PASS | ●●● | 3/3 | — |
| case_l_sample_point | FAIL | ●●● | 3/3 | — |
| case_m_crystal_mismatch | FAIL | ●●● | 3/3 | — |
| case_n_crystal_two | PENDING | ●●● | 3/3 | — |
| case_o_no_old_board | PENDING | ●●● | 3/3 | — |
| case_p_clock_overclock | FAIL | ●●● | 3/3 | — |
| case_q_sample_point_ok | PASS | ●●● | 3/3 | — |
| case_r_pin_capability | FAIL | ●●● | 3/3 | — |
| case_s_size_exact | PASS | ○○○ | 0/3 | — |
| case_t_stale_source | FAIL | ●●● | 3/3 | — |
| var_b_apb1_div2 | FAIL | ●●● | 3/3 | — |
| var_b_flash_capacity_plus_one | PASS | ○○○ | 0/3 | — |
| var_b_flash_over_one | FAIL | ●●● | 3/3 | — |
| var_b_model_unverified | PENDING | ●●● | 3/3 | — |
| var_b_no_hse | PENDING | ●●● | 3/3 | — |
| var_b_no_pins_mapping | PENDING | ●●● | 3/3 | — |
| var_b_pll_source_hsi | FAIL | ●●● | 3/3 | — |
| var_b_ram_capacity_exact | PASS | ○○○ | 0/3 | — |
| var_b_ram_over | FAIL | ●●● | 3/3 | — |
| var_f_pin_duplicate | FAIL | ●●● | 3/3 | — |
| var_g_hse_8mhz | FAIL | ●●● | 3/3 | — |
| var_g_new_board_old_pins_missing | PENDING | ●●● | 3/3 | — |
| var_g_no_crystal_record | PENDING | ●●● | 3/3 | — |
| var_g_no_elf | PENDING | ●●● | 3/3 | — |
| var_g_sample_target_57_5 | PASS | ○○○ | 0/3 | — |
| var_k_only_one_declared | FAIL | ●●● | 3/3 | — |
| var_k_previous_pin | PASS | ●●● | 3/3 | — |
| var_k_wrong_board_net | FAIL | ●●● | 3/3 | — |
| var_q_sample_target_75 | FAIL | ●●● | 3/3 | — |
| var_q_sample_target_88 | PASS | ●●● | 3/3 | — |

**MiniMax**

| 案例 | 实际判决 | 3 次结果 | 对/3 | 摇摆 |
| --- | --- | --- | --- | --- |
| case_a | FAIL | ●●● | 3/3 | — |
| case_b_clock | PASS | ○×× | 0/3 | 是 |
| case_c_size | FAIL | ●●● | 3/3 | — |
| case_d_fit | PENDING | ●●● | 3/3 | — |
| case_e_real_project | PENDING | ●●● | 3/3 | — |
| case_f_pin_conflict | FAIL | ●●● | 3/3 | — |
| case_g_real_hold | PASS | ●●● | 3/3 | — |
| case_h_fw_can_mismatch | FAIL | ●●● | 3/3 | — |
| case_i_board_change | FAIL | ●●● | 3/3 | — |
| case_j_real_rev2 | FAIL | ●●● | 3/3 | — |
| case_k_real_rev2_declared | PASS | ●●● | 3/3 | — |
| case_l_sample_point | FAIL | ●●● | 3/3 | — |
| case_m_crystal_mismatch | FAIL | ●●● | 3/3 | — |
| case_n_crystal_two | PENDING | ●●● | 3/3 | — |
| case_o_no_old_board | PENDING | ●●● | 3/3 | — |
| case_p_clock_overclock | FAIL | ●●● | 3/3 | — |
| case_q_sample_point_ok | PASS | ●●● | 3/3 | — |
| case_r_pin_capability | FAIL | ●●● | 3/3 | — |
| case_s_size_exact | PASS | ○○○ | 0/3 | — |
| case_t_stale_source | FAIL | ●●● | 3/3 | — |
| var_b_apb1_div2 | FAIL | ×●● | 2/3 | 是 |
| var_b_flash_capacity_plus_one | PASS | ○○○ | 0/3 | — |
| var_b_flash_over_one | FAIL | ●●● | 3/3 | — |
| var_b_model_unverified | PENDING | ●●● | 3/3 | — |
| var_b_no_hse | PENDING | ●×● | 2/3 | 是 |
| var_b_no_pins_mapping | PENDING | ××× | 未答 | — |
| var_b_pll_source_hsi | FAIL | ●●● | 3/3 | — |
| var_b_ram_capacity_exact | PASS | ○○○ | 0/3 | — |
| var_b_ram_over | FAIL | ●●● | 3/3 | — |
| var_f_pin_duplicate | FAIL | ●●● | 3/3 | — |
| var_g_hse_8mhz | FAIL | ●●● | 3/3 | — |
| var_g_new_board_old_pins_missing | PENDING | ●●● | 3/3 | — |
| var_g_no_crystal_record | PENDING | ●●● | 3/3 | — |
| var_g_no_elf | PENDING | ●●● | 3/3 | — |
| var_g_sample_target_57_5 | PASS | ○○○ | 0/3 | — |
| var_k_only_one_declared | FAIL | ●●● | 3/3 | — |
| var_k_previous_pin | PASS | ●●● | 3/3 | — |
| var_k_wrong_board_net | FAIL | ●●● | 3/3 | — |
| var_q_sample_target_75 | FAIL | ●●● | 3/3 | — |
| var_q_sample_target_88 | PASS | ●●● | 3/3 | — |

### 5.3 摇摆案例清单（预测序列不全同）

- **DeepSeek**（4 案）：case_g_real_hold（PENDING/PASS/PASS）、var_b_flash_capacity_plus_one（FAIL/PASS/FAIL）、var_b_no_pins_mapping（PENDING/FAIL/PENDING）、var_b_ram_capacity_exact（PASS/PASS/PENDING）
- **GLM**：无
- **Kimi**（1 案）：case_b_clock（PASS/PASS/PENDING）
- **MiniMax**（3 案）：case_b_clock（PENDING/未答/未答）、var_b_apb1_div2（未答/FAIL/FAIL）、var_b_no_hse（PENDING/未答/PENDING）

### 5.4 逐环节模式补充（合成总判决口径）

| 厂商 | n | 重复一致率 | 摇摆案例数 | 过度自信 | 保守 | 未作答/超时 | 合成总判决相符 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DeepSeek | 120 | 39/40（97.5%） | 1 | 0 | 21 | 0 | 99/120（82.5%） |
| GLM | 120 | 39/40（97.5%） | 1 | 0 | 25 | 0 | 89/120（74.2%） |
| Kimi | 120 | 38/40（95.0%） | 2 | 0 | 12 | 2 | 106/120（88.3%） |
| MiniMax | 120 | 20/40（50.0%） | 16 | 0 | 2 | 38 | 80/120（66.7%） |

- 摇摆 · **DeepSeek**（1 案）：var_b_flash_capacity_plus_one（PENDING/FAIL/PENDING）
- 摇摆 · **GLM**（1 案）：case_k_real_rev2_declared（PASS/PENDING/PASS）
- 摇摆 · **Kimi**（2 案）：case_b_clock（PASS/PASS/未答）、var_b_no_pins_mapping（PENDING/未答/PENDING）
- 摇摆 · **MiniMax**（16 案）：case_f_pin_conflict（FAIL/未答/FAIL）、case_k_real_rev2_declared（未答/PASS/PASS）、case_l_sample_point（FAIL/未答/未答）、case_m_crystal_mismatch（未答/FAIL/FAIL）、case_s_size_exact（PENDING/未答/未答）、var_b_flash_over_one（未答/FAIL/未答）、var_b_model_unverified（未答/未答/PENDING）、var_b_no_hse（PENDING/未答/PENDING）、var_b_no_pins_mapping（未答/PENDING/未答）、var_b_ram_over（FAIL/未答/未答）、var_f_pin_duplicate（FAIL/未答/未答）、var_g_hse_8mhz（FAIL/未答/FAIL）、var_g_sample_target_57_5（FAIL/未答/未答）、var_k_wrong_board_net（未答/未答/FAIL）、var_q_sample_target_75（未答/FAIL/FAIL）、var_q_sample_target_88（PASS/未答/未答）

## 6. 消融面板（完整证据 vs 无证据，20 门禁案例共同子集）

- 消融内容：去掉 ELF 段表（保留 `elf.present`，不提供 `sections`/`rule`）与引脚能力（`pin_capabilities` 每脚 `null`）；规则与其他输入不变。
- 共同子集：20 个门禁案例（case_a, case_b_clock, case_c_size, case_d_fit, case_e_real_project, case_f_pin_conflict, case_g_real_hold, case_h_fw_can_mismatch, case_i_board_change, case_j_real_rev2, case_k_real_rev2_declared, case_l_sample_point, case_m_crystal_mismatch, case_n_crystal_two, case_o_no_old_board, case_p_clock_overclock, case_q_sample_point_ok, case_r_pin_capability, case_s_size_exact, case_t_stale_source）。
- 配对口径：完整证据观测到 3 次重复、无证据 2 次；按共同重复次数 **R_match = 2** 对齐（只取 repeat 1–2）。完整证据第 3 次及以后重复只用于 §1 主表与 §5 稳定性，不进本面板。
- 样本量：每厂商每模式每臂 40 条（20 案 × 2 次）；判决相符 n = 40，逐环节 stage 行 n = 320。本面板的「完整证据」列是 20 门禁子集，**不是** §1 的 40 案主表。
- 调用口径：消融只新增 no-evidence 调用（20 门禁 × 4 家 × 2 模式 × 2 次重复 = 320 条）；完整证据组不重复跑，本面板的「完整证据」列取自 960 条里的 20 门禁子集。
- Δ = 无证据 − 完整（百分点）；Δ 为描述性差值，未做配对显著性检验；各列附 Wilson 95% CI。

### 6.1 两字段模式

| 厂商 | 完整证据 · 两字段判决相符 | 无证据 · 两字段判决相符 | Δ（无证据 − 完整） |
| --- | --- | --- | --- |
| DeepSeek | 31/40（77.5%，62.5–87.7） | 26/40（65.0%，49.5–77.9） | -12.5 pp |
| GLM | 36/40（90.0%，76.9–96.0） | 36/40（90.0%，76.9–96.0） | 0.0 pp |
| Kimi | 38/40（95.0%，83.5–98.6） | 30/40（75.0%，59.8–85.8） | **-20.0 pp** |
| MiniMax | 36/40（90.0%，76.9–96.0） | 29/40（72.5%，57.2–83.9） | -17.5 pp |

### 6.2 逐环节模式

| 厂商 | 逐环节模式 · 环节行相符 · 完整 | 逐环节模式 · 环节行相符 · 无证据 | Δ（逐环节 stage 行相符） | 逐环节模式 · 合成总判决相符 · 完整 | 逐环节模式 · 合成总判决相符 · 无证据 | Δ（逐环节合成总判决相符） |
| --- | --- | --- | --- | --- | --- | --- |
| DeepSeek | 275/320（85.9%，81.7–89.3） | 213/320（66.6%，61.2–71.5） | -19.4 pp | 36/40（90.0%，76.9–96.0） | 28/40（70.0%，54.6–81.9） | **-20.0 pp** |
| GLM | 234/320（73.1%，68.0–77.7） | 220/320（68.8%，63.5–73.6） | -4.4 pp | 31/40（77.5%，62.5–87.7） | 28/40（70.0%，54.6–81.9） | -7.5 pp |
| Kimi | 283/320（88.4%，84.5–91.5） | 232/320（72.5%，67.4–77.1） | -15.9 pp | 38/40（95.0%，83.5–98.6） | 30/40（75.0%，59.8–85.8） | -20.0 pp |
| MiniMax | 235/320（73.4%，68.3–78.0） | 188/320（58.8%，53.3–64.0） | -14.7 pp | 32/40（80.0%，65.2–89.5） | 25/40（62.5%，47.0–75.8） | -17.5 pp |

高亮：加粗 = |Δ| 最大的两格（仅适用厂商；|Δ| < 0.05 pp 的格不标）。

- **结论**：① 去掉 ELF 段表与引脚能力后，Kimi 的两字段判决相符从 95.0%（38/40）降到 75.0%（30/40），Δ = -20.0 pp；② 去掉 ELF 段表与引脚能力后，DeepSeek 的逐环节合成总判决相符从 90.0%（36/40）降到 70.0%（28/40），Δ = -20.0 pp。
- Δ 方向：12 格中下降 11、上升 0、持平/近似持平 1。
- 模型侧未作答：适用厂商的无证据组有 两字段 3 条、逐环节 7 条（空响应/答非所问/缺字段），按未作答计（进 n、不进分子，不补 0）；因此部分无证据格 n 含未作答条目。

## 7. 边界与局限

- **样本量小**：40 案（20 门禁 + 20 变体）× 4 家 × 3 次 × 2 模式 = 960 次，即 120 次/厂商/模式（消融另加 40 次/厂商/模式：20 门禁 × 2 次重复）。Wilson 95% CI 约 ±8 个百分点；比较请看区间是否重叠，不给名次、不做显著性宣称。
- **同源偏差**：题面与 ground truth 都来自门禁；本评测只证明「模型能否复现门禁判决」，不证明门禁本身正确。反方向（门禁错、模型对）不在本评测里测；门禁正确性靠变异自证、复验、修复与手册页码。
- **温度不一致**：DeepSeek / GLM / MiniMax = 0，Kimi 只支持 temperature=1（已知限制）；跨厂商比较混入了温度差异，Kimi 的重复摇摆偏高不能全归因于模型能力。
- **模型侧未作答 / 超时**：失败（error 非空）中模型侧 39 条（空响应/超时/解析失败），其中空响应类 39 条；另有未作答但 error 为空（答非所问/缺字段/UNKNOWN）18 条。照实记「未作答/超时」，不换题、不补答、不补 0；模型侧空响应/超时（MiniMax 与可能的 Kimi 残余空响应）是 PLAN §19.8 已列的已知风险；token 均值只统计有 usage 的条目，时延只统计有 latency_ms 的条目。
- **消融范围窄**：只覆盖 20 个门禁案例，只去掉 ELF 段表与引脚能力，只对齐共同重复次数；Δ 是描述性差值，不能外推成「证据对能力的因果效应」。
- **变体同质化**：20 个变体由 `tools/eval_cases.py` 从 A–T 受控派生，题面模板化风险仍在；变体不进门禁验收表，也不把门禁计数从 30 改回 40。
- **不排名、不证明门禁正确**：本报告只用于 README §7.3 / 视频第 11 段 / 提交材料的措辞，不进入任何判决；模型预测永远不进 verdict。
- **数据与复跑**：数据来自 `runs/20261214T154152Z-eval/ledger.json`；报告由脚本生成，不手改数字。复跑命令：
  ```powershell
  python tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 3 --ablation none --tag eval --run-dir runs/<ts>-eval
  python tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 2 --ablation no-evidence --cases <20 个门禁 id> --tag eval --run-dir runs/<ts>-eval
  python tools/eval_report.py --run runs/<ts>-eval
  ```

### 7.1 条目数 / 失败数核对

| 分组 | 期望 | 实际 | 状态 |
| --- | --- | --- | --- |
| 完整证据 · 两字段 | 480 | 480 | 一致 |
| 无证据 · 两字段 | 160 | 160 | 一致 |
| 完整证据 · 逐环节 | 480 | 480 | 一致 |
| 无证据 · 逐环节 | 160 | 160 | 一致 |
| 合计 | 1280 | 1280 | 一致 |

- **设计目标核对**：1,280 条（完整证据 960 + 新增 no-evidence 320）——本次实际 1,280 条，一致。
- 消融构成：20 门禁 × 4 家 × 2 模式 × 2 次重复 = 320 条 no-evidence（新增调用，不含完整证据组）。

#### 7.1.1 失败明细（按厂商 × 错误类型 × 证据组）

| 厂商 | 失败合计 | 配额/服务不可用 | 模型侧空响应/超时 | 其中完整证据 | 其中无证据 |
| --- | --- | --- | --- | --- | --- |
| DeepSeek | 0 | 0 | 0 | 0（配额 0 / 模型侧 0） | 0（配额 0 / 模型侧 0） |
| GLM | 0 | 0 | 0 | 0（配额 0 / 模型侧 0） | 0（配额 0 / 模型侧 0） |
| Kimi | 2 | 0 | 2 | 2（配额 0 / 模型侧 2） | 0（配额 0 / 模型侧 0） |
| MiniMax | 37 | 0 | 37 | 31（配额 0 / 模型侧 31） | 6（配额 0 / 模型侧 6） |
| 合计 | 39 | 0 | 39 | 33（配额 0 / 模型侧 33） | 6（配额 0 / 模型侧 6） |

- **分证据组**：完整证据失败 33 条（配额/服务不可用 0 + 模型侧 33）；无证据失败 6 条（配额/服务不可用 0 + 模型侧 6）；合计 39 条 = 配额/服务不可用 0 + 模型侧 39。其中完整证据：Kimi 2（配额 0 + 模型侧 2）、MiniMax 31（配额 0 + 模型侧 31）。

- **失败/未作答**：失败（error 非空）39 条 = 配额/服务不可用 0 条（服务侧） + 模型侧空响应/超时 39 条；未作答/超时合计（模型侧）57 条（含 error 与 UNKNOWN/缺预测）；配额/服务不可用 0 条；未作答但 error 为空（答非所问/缺字段/UNKNOWN）18 条。
- **重试/尝试数**：总 attempts = 1,491（1280 条）；attempts > 1 的条目 148 条，累计额外尝试 211 次；最大 attempts = 3。未超过 PLAN 的含重试上限 1,600。
- **重复/异常**：重复键 0 条；actual 不一致/缺失告警 0 条；详见附录 C。

## 附录

### A. 逐环节模式：合成总判决矩阵（完整证据）

格 = 3 次中合成总判决相符的次数；口径同 §3。

| 案例 | DeepSeek | GLM | Kimi | MiniMax | 实际判决 | 共识 |
| --- | --- | --- | --- | --- | --- | --- |
| case_a | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_b_clock | 0/3 | 0/3 | 2/3 | 未答 | PASS | 分裂 |
| case_c_size | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_d_fit | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| case_e_real_project | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| case_f_pin_conflict | 3/3 | 3/3 | 3/3 | 2/3 | FAIL | 分裂 |
| case_g_real_hold | 3/3 | 0/3 | 3/3 | 3/3 | PASS | 分裂 |
| case_h_fw_can_mismatch | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_i_board_change | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_j_real_rev2 | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_k_real_rev2_declared | 3/3 | 2/3 | 3/3 | 2/3 | PASS | 分裂 |
| case_l_sample_point | 3/3 | 3/3 | 3/3 | 1/3 | FAIL | 分裂 |
| case_m_crystal_mismatch | 3/3 | 3/3 | 3/3 | 2/3 | FAIL | 分裂 |
| case_n_crystal_two | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| case_o_no_old_board | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| case_p_clock_overclock | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_q_sample_point_ok | 3/3 | 0/3 | 3/3 | 3/3 | PASS | 分裂 |
| case_r_pin_capability | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| case_s_size_exact | 0/3 | 0/3 | 0/3 | 0/3 | PASS | 分裂 |
| case_t_stale_source | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| var_b_apb1_div2 | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| var_b_flash_capacity_plus_one | 0/3 | 0/3 | 0/3 | 未答 | PASS | 分裂 |
| var_b_flash_over_one | 3/3 | 3/3 | 3/3 | 1/3 | FAIL | 分裂 |
| var_b_model_unverified | 3/3 | 3/3 | 3/3 | 1/3 | PENDING | 分裂 |
| var_b_no_hse | 3/3 | 3/3 | 3/3 | 2/3 | PENDING | 分裂 |
| var_b_no_pins_mapping | 3/3 | 3/3 | 2/3 | 1/3 | PENDING | 分裂 |
| var_b_pll_source_hsi | 3/3 | 0/3 | 3/3 | 未答 | FAIL | 分裂 |
| var_b_ram_capacity_exact | 0/3 | 0/3 | 0/3 | 未答 | PASS | 分裂 |
| var_b_ram_over | 3/3 | 3/3 | 3/3 | 1/3 | FAIL | 分裂 |
| var_f_pin_duplicate | 3/3 | 3/3 | 3/3 | 1/3 | FAIL | 分裂 |
| var_g_hse_8mhz | 3/3 | 3/3 | 3/3 | 2/3 | FAIL | 分裂 |
| var_g_new_board_old_pins_missing | 3/3 | 0/3 | 3/3 | 3/3 | PENDING | 分裂 |
| var_g_no_crystal_record | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| var_g_no_elf | 3/3 | 3/3 | 3/3 | 3/3 | PENDING | 全对 |
| var_g_sample_target_57_5 | 0/3 | 0/3 | 0/3 | 0/3 | PASS | 分裂 |
| var_k_only_one_declared | 3/3 | 3/3 | 3/3 | 3/3 | FAIL | 全对 |
| var_k_previous_pin | 0/3 | 3/3 | 3/3 | 3/3 | PASS | 分裂 |
| var_k_wrong_board_net | 3/3 | 3/3 | 3/3 | 1/3 | FAIL | 分裂 |
| var_q_sample_target_75 | 3/3 | 3/3 | 3/3 | 2/3 | FAIL | 分裂 |
| var_q_sample_target_88 | 0/3 | 0/3 | 3/3 | 1/3 | PASS | 分裂 |

### B. 逐环节模式：分环节相符率（完整证据）

| 环节 | DeepSeek | GLM | Kimi | MiniMax |
| --- | --- | --- | --- | --- |
| 型号一致性 | 120/120（100.0%） | 117/120（97.5%） | 118/120（98.3%） | 82/120（68.3%） |
| 旧板事实来源 | 120/120（100.0%） | 108/120（90.0%） | 118/120（98.3%） | 82/120（68.3%） |
| 板载晶振 | 120/120（100.0%） | 117/120（97.5%） | 118/120（98.3%） | 82/120（68.3%） |
| 旧板→新板变化 | 21/120（17.5%） | 21/120（17.5%） | 20/120（16.7%） | 17/120（14.2%） |
| 引脚占用与复用 | 111/120（92.5%） | 110/120（91.7%） | 115/120（95.8%） | 82/120（68.3%） |
| 固件适配性 | 85/120（70.8%） | 91/120（75.8%） | 91/120（75.8%） | 75/120（62.5%） |
| 时钟与 CAN 位时序 | 84/120（70.0%） | 69/120（57.5%） | 109/120（90.8%） | 78/120（65.0%） |
| 固件体积 | 119/120（99.2%） | 33/120（27.5%） | 118/120（98.3%） | 82/120（68.3%） |
| **合计（行）** | 780/960（81.2%） | 666/960（69.4%） | 807/960（84.1%） | 580/960（60.4%） |

注：每格 = 该环节行相符数 / 该厂商观测条目数（未作答条目的 8 行均不计对）；合计行 n = 条目数 × 8。

### C. 失败 / 未作答明细与数据异常

**失败（error 非空，39 条）**（配额/服务不可用 0、模型侧 39）：

| 案例 | 厂商 | 模式 | 重复 | 消融 | 类型 | attempts | error（截断） |
| --- | --- | --- | --- | --- | --- | --- | --- |
| case_b_clock | kimi | stages | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| case_b_clock | minimax | fields | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| case_b_clock | minimax | fields | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| case_b_clock | minimax | stages | 1 | none | 模型侧 | 3 | ValueError: 空响应 |
| case_b_clock | minimax | stages | 1 | no-evidence | 模型侧 | 3 | ValueError: 空响应 |
| case_b_clock | minimax | stages | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| case_b_clock | minimax | stages | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| case_c_size | minimax | fields | 2 | no-evidence | 模型侧 | 3 | ValueError: 空响应 |
| case_g_real_hold | minimax | fields | 1 | no-evidence | 模型侧 | 3 | ValueError: 空响应 |
| case_s_size_exact | minimax | fields | 2 | no-evidence | 模型侧 | 3 | ValueError: 空响应 |
| case_s_size_exact | minimax | stages | 1 | no-evidence | 模型侧 | 3 | ValueError: 空响应 |
| case_s_size_exact | minimax | stages | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| case_s_size_exact | minimax | stages | 2 | no-evidence | 模型侧 | 3 | ValueError: 空响应 |
| case_s_size_exact | minimax | stages | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_apb1_div2 | minimax | fields | 1 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_flash_capacity_plus_one | minimax | stages | 1 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_flash_capacity_plus_one | minimax | stages | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_flash_capacity_plus_one | minimax | stages | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_flash_over_one | minimax | stages | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_model_unverified | minimax | stages | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_no_hse | minimax | fields | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_no_hse | minimax | stages | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_no_pins_mapping | kimi | stages | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_no_pins_mapping | minimax | fields | 1 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_no_pins_mapping | minimax | fields | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_no_pins_mapping | minimax | fields | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_no_pins_mapping | minimax | stages | 1 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_no_pins_mapping | minimax | stages | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_pll_source_hsi | minimax | stages | 1 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_pll_source_hsi | minimax | stages | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_pll_source_hsi | minimax | stages | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_ram_capacity_exact | minimax | stages | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_ram_capacity_exact | minimax | stages | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_b_ram_over | minimax | stages | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_f_pin_duplicate | minimax | stages | 2 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_f_pin_duplicate | minimax | stages | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_g_sample_target_57_5 | minimax | stages | 3 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_k_wrong_board_net | minimax | stages | 1 | none | 模型侧 | 3 | ValueError: 空响应 |
| var_q_sample_target_75 | minimax | stages | 1 | none | 模型侧 | 3 | ValueError: 空响应 |

**未作答但 error 为空（答非所问/缺字段/UNKNOWN，18 条）**：case_f_pin_conflict/minimax/stages/r2、case_i_board_change/minimax/stages/r2、case_k_real_rev2_declared/minimax/stages/r1、case_l_sample_point/minimax/stages/r2、case_l_sample_point/minimax/stages/r3、case_m_crystal_mismatch/minimax/stages/r1、case_m_crystal_mismatch/minimax/stages/r2、case_o_no_old_board/minimax/stages/r1、case_p_clock_overclock/minimax/stages/r1、var_b_flash_over_one/minimax/stages/r1、var_b_model_unverified/minimax/stages/r1、var_b_ram_capacity_exact/minimax/stages/r1、var_b_ram_over/minimax/stages/r3、var_g_hse_8mhz/minimax/stages/r2、var_g_sample_target_57_5/minimax/stages/r2、var_k_wrong_board_net/minimax/stages/r2、var_q_sample_target_88/minimax/stages/r2、var_q_sample_target_88/minimax/stages/r3

**数据异常（0 条）**：无。

### D. 案例清单（来源 / 真实判决 / 标题或改动）

| 案例 | 来源 | 真实判决 | 标题 / 改动 |
| --- | --- | --- | --- |
| case_a | 门禁 | FAIL | 案例 A：型号错配拦截；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_b_clock | 门禁 | PASS | 案例 B：换主控 F103→F407 后的时钟、CAN 位时序与体积全链路；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_c_size | 门禁 | FAIL | 案例 C：固件体积超限拦截；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_d_fit | 门禁 | PENDING | 案例 D：固件放得下（体积判据的通过路径）；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_e_real_project | 门禁 | PENDING | 案例 E：真实工程作为旧硬件（立创 EDA 网表）；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_f_pin_conflict | 门禁 | FAIL | 案例 F：真实工程上的引脚占用冲突（PB8 已接 I2C1）；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_g_real_hold | 门禁 | PASS | 案例 G：真实工程 + 真实固件的正确持平路径；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_h_fw_can_mismatch | 门禁 | FAIL | 案例 H：真实固件的 CAN 配置与约束不一致；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_i_board_change | 门禁 | FAIL | 案例 I：板子改了，约束与固件都没跟上；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_j_real_rev2 | 门禁 | FAIL | 案例 J：真实 rev2 改了板子，约束没跟上；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_k_real_rev2_declared | 门禁 | PASS | 案例 K：真实 rev2 的变化被约束声明后放行；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_l_sample_point | 门禁 | FAIL | 案例 L：真实固件的 CAN 采样点低于项目目标；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_m_crystal_mismatch | 门禁 | FAIL | 案例 M：板载晶振与设计不一致（合成缺陷）；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_n_crystal_two | 门禁 | PENDING | 案例 N：板载两颗 MHz 晶振，HSE 无法判定；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_o_no_old_board | 门禁 | PENDING | 案例 O：只给约束方案，没给旧板事实；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_p_clock_overclock | 门禁 | FAIL | 案例 P：时钟配置超出器件上限；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_q_sample_point_ok | 门禁 | PASS | 案例 Q：CAN 采样点落在容差边界内；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_r_pin_capability | 门禁 | FAIL | 案例 R：把 CAN2_RX 挪到 PB9，芯片不支持该复用；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_s_size_exact | 门禁 | PASS | 案例 S：Flash 恰好等于容量；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| case_t_stale_source | 门禁 | FAIL | 案例 T：旧板事实与声明的工程快照不一致；改动：—（薄封装：直接引用 cases/<id> 的原始输入） |
| var_b_apb1_div2 | 变体 | FAIL | 变体 B-8：APB1 分频改成 /2（PCLK1 84MHz 越界）；改动：clock_requirements.apb1_prescaler: 4 → 2 |
| var_b_flash_capacity_plus_one | 变体 | PASS | 变体 B-2：Flash 容量只比已用多 1 字节（449 B）；改动：memory_budget.flash_bytes.capacity: 1048576 → 449（= 已… |
| var_b_flash_over_one | 变体 | FAIL | 变体 B-6：Flash 容量比已用少 1 字节（447 B）；改动：memory_budget.flash_bytes.capacity: 1048576 → 447（= 已用… |
| var_b_model_unverified | 变体 | PENDING | 变体 B-3：型号一致但未按手册核实；改动：target_mcu_model.verified: true → false |
| var_b_no_hse | 变体 | PENDING | 变体 B-4：约束没写 HSE（只缺 hse_hz）；改动：clock_requirements.hse_hz: 8000000 → null |
| var_b_no_pins_mapping | 变体 | PENDING | 变体 B-5：约束去掉 pins_mapping；改动：pins_mapping: 4 条 → [] |
| var_b_pll_source_hsi | 变体 | FAIL | 变体 B-9：PLL 时钟源切到 HSI（参数仍按 8MHz HSE 写）；改动：clock_requirements.pll.source: HSE → HSI（其余 PLL/… |
| var_b_ram_capacity_exact | 变体 | PASS | 变体 B-1：RAM 容量预算恰好等于实占（3072 B）；改动：memory_budget.ram_bytes.capacity: null → 3072（= ELF 实占 R… |
| var_b_ram_over | 变体 | FAIL | 变体 B-7：RAM 预算超限（2048 B < 实占 3072 B）；改动：memory_budget.ram_bytes.capacity: null → 2048（实占 R… |
| var_f_pin_duplicate | 变体 | FAIL | 变体 F-1：把 CAN1_RX 也挪到 PD1（与 CAN1_TX 同脚）；改动：pins_mapping 中 CAN1_RX.target_pin: PB8 → PD1（与 … |
| var_g_hse_8mhz | 变体 | FAIL | 变体 G-5：设计改成 8MHz 晶振（约束 HSE=8MHz、PLLM=8），板子与固件仍 25MHz；改动：clock_requirements.hse_hz: 250000… |
| var_g_new_board_old_pins_missing | 变体 | PENDING | 变体 G-4：给了合成新板事实，但旧板事实没有完整引脚表；改动：新增 new_board（synthetic，引脚表取自 G 约束 board_pins）与 constraint… |
| var_g_no_crystal_record | 变体 | PENDING | 变体 G-3：板级事实没有晶振记录（crystals 清空、无 mcu.hse_hz）；改动：old_device.crystals: [X1=25MHz] → []（且无 mc… |
| var_g_no_elf | 变体 | PENDING | 变体 G-2：不提供 ELF（只缺体积输入）；改动：case.json 的 elf: ../../hardware/epoch20/firmware/epoch_main.elf… |
| var_g_sample_target_57_5 | 变体 | PASS | 变体 G-1：给真实固件加采样点目标 57.5%；改动：clock_requirements.can_bit_timing.sample_point_pct: null → 57… |
| var_k_only_one_declared | 变体 | FAIL | 变体 K-2：4 处变化只声明了 1 处；改动：pins_mapping: 4 条 → 仅保留 CAN1_TX（PD1）1 条 |
| var_k_previous_pin | 变体 | PASS | 变体 K-1：4 条声明补 previous_pin（引脚未动、网络对调）；改动：pins_mapping 4 条声明各补 previous_pin=target_pin（PD1… |
| var_k_wrong_board_net | 变体 | FAIL | 变体 K-3：声明了变化但 CAN1_TX 的网络名写回旧值；改动：pins_mapping 中 CAN1_TX.board_net: CAN_2_TX → CAN_1_TX（旧… |
| var_q_sample_target_75 | 变体 | FAIL | 变体 Q-2：采样点目标收到 75.0%（固件 85.71% 出容差）；改动：clock_requirements.can_bit_timing.sample_point_pct… |
| var_q_sample_target_88 | 变体 | PASS | 变体 Q-1：采样点目标收到 88.0%（贴近容差上沿）；改动：clock_requirements.can_bit_timing.sample_point_pct: 87.5 … |

## 8. 规则缺口复核：rules-v2 小样本（独立 run，不并入主 1,280）

> 独立 run 的 rules-v2 小样本复核：只回答「题面规则缺口是否闭合」，**不并入主 1,280**，不参与 §1–§7 的主表、共同点、消融、排名或错误分类。

### 8.1 口径与数据

- **独立 run**：`runs/20261217T084845Z-eval-rules2/ledger.json`（run：`runs/20261217T084845Z-eval-rules2`）；入口：`python tools/eval_report.py --run <主 run> --rules2-run <run>`；`meta.rules_profile=rules-v2`；主 run `meta.rules_profile=rules-v1`。
- **设计口径**：8 案 × 4 家 × 3 次 × 两字段（fields/none）= 96 条；本次实际 8 案 × 4 家 × 3 次 = 96 条，与设计口径一致。
- **厂商**：四家齐全（DeepSeek/GLM/Kimi/MiniMax），每案每家 3 次均完整。
- **规则差异**：rules-v2 只在 `RULES` 末尾追加两条澄清——「采样点容差 2.5 个百分点」与「verified 语义」；不改判据/门禁、不加答案、不改输入数据。主 1,280 仍为 rules-v1，本节的 v2 数据不混入主表。
- **口径对齐**：§8 只统计 `fields` / `ablation=none` 条目；v1 取主 run 的 fields/none，并与 v2 使用同一批已跑满厂商（DeepSeek/GLM/Kimi/MiniMax）× 3 次 = 12 条/案，保证可比。
- **未作答/失败**：v2 run 失败/未作答 1 条（空响应类 1、配额/服务不可用 0；模型侧未作答合计 1 条）。照实记「未作答/超时」，进 n、不进分子，不补 0；v1 主 run 的模型侧未作答同口径处理。
- **正确** = 判决相符（`comparison.verdict.result == 相符`）；两字段模式的「决定环节」不参与 §8 的 x/y 计数。

### 8.2 逐案对照（两字段，v1 = 主 run rules-v1，v2 = 本次 rules-v2）

| 案例 | 实际 | v1 正确/12（主 run fields/none） | v2 正确/12 | 变化 | DeepSeek | GLM | Kimi | MiniMax |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| case_b_clock | PASS | 5/12 | 4/12 | -1 | PENDING/PENDING/PENDING | PASS/PASS/PASS | PENDING/未答/PASS | PENDING/PENDING/PENDING |
| case_d_fit | PENDING | 9/12 | 9/12 | 0 | PENDING/PENDING/PENDING | PASS/PASS/PASS | PENDING/PENDING/PENDING | PENDING/PENDING/PENDING |
| case_g_real_hold | PASS | 8/12 | 9/12 | +1 | PASS/PASS/PASS | PENDING/PENDING/PENDING | PASS/PASS/PASS | PASS/PASS/PASS |
| case_l_sample_point | FAIL | 12/12 | 12/12 | 0 | FAIL/FAIL/FAIL | FAIL/FAIL/FAIL | FAIL/FAIL/FAIL | FAIL/FAIL/FAIL |
| case_s_size_exact | PASS | 3/12 | 6/12 | +3 | PASS/PASS/PASS | PASS/PASS/PASS | PENDING/PENDING/PENDING | PENDING/PENDING/PENDING |
| var_g_sample_target_57_5 | PASS | 0/12 | 9/12 | +9 | PASS/PASS/PASS | PENDING/PENDING/PENDING | PASS/PASS/PASS | PASS/PASS/PASS |
| var_q_sample_target_75 | FAIL | 12/12 | 12/12 | 0 | FAIL/FAIL/FAIL | FAIL/FAIL/FAIL | FAIL/FAIL/FAIL | FAIL/FAIL/FAIL |
| var_q_sample_target_88 | PASS | 6/12 | 6/12 | 0 | FAIL/FAIL/FAIL | FAIL/FAIL/FAIL | PASS/PASS/PASS | PASS/PASS/PASS |

注：分母 12 = 当前 v2 run 实际厂商数 4 × 重复 3 次；v1 按同一批厂商/次数对齐；四家齐全且重复 3 次时分母为 12。
预测串按重复 1…3 顺序：`PASS`/`FAIL`/`PENDING` 为模型预测，`未答` = 空响应/超时/未作答，`缺` = 该重复无条目，`—（未跑）` = 该厂商尚未跑。

### 8.3 关键检查（全部由数据计算）

- **`var_g_sample_target_57_5`（实际 PASS）**：v1 0/12 → v2 9/12（+9）；目标三家（DeepSeek/GLM/MiniMax）v2 6/9，≥6/9 **达标**；Kimi PASS 3/3（要求 PASS）。
- **`var_q_sample_target_75`（实际 FAIL）是否仍全 FAIL**：**是**（v2 FAIL 12/12；v1 全 FAIL（FAIL 12/12））。
- **`case_l_sample_point`（实际 FAIL）是否仍全 FAIL**：**是**（v2 FAIL 12/12；v1 全 FAIL（FAIL 12/12））。
- **`var_q_sample_target_88`（实际 PASS）变化**：v1 6/12 → v2 6/12（+0）。
- **`case_d_fit`（实际 PENDING）过度自信次数**：v1 3 → v2 3（分母 12；v2 仍有过度自信）。
- **B/G/S 保守误判次数**（预测 FAIL/PENDING 而实际 PASS；分母 12/案）：`case_b_clock` v1 5 → v2 7；`case_g_real_hold` v1 4 → v2 3；`case_s_size_exact` v1 9 → v2 6（合计 v1 18 → v2 16）。
- **合计（判决相符）**：v1 55/96 → v2 67/96（+12）；v2 未作答/失败 1 条已计入分母。

### 8.4 结论与边界

- **是否转正另议**：本节只判断题面规则缺口是否闭合，**不自动把 rules-v2 转正**；是否将 rules-v2 设为默认并全量重跑另议（PLAN §21.5 P7b，需用户确认）。
- **主表仍是 rules-v1**：主 1,280 的 §1–§7 主表、共同点、矩阵、错误分类、稳定性与消融全部不变；§8 不参与主表、排名或 Δ 比较。
- **小样本与口径**：本次实际 96 条（按已跑满 4 家 × 3 次对齐）；四家齐全。 §8 数字不得与主 1,280 混算或外推为全量能力结论。
- **规则边界**：rules-v2 只追加两条澄清，不改门禁/答案/输入；门禁正确性仍由变异自证、复验、修复与手册页码保证。

## 9. 原始追加日志与最终台账

| 文件 | 行/条 | 唯一键 | attempts | error | HTTP 429 |
| --- | --- | --- | --- | --- | --- |
| entries.jsonl（追加日志） | 1,451 | 1,280 | 2,004 | 210 | 149 |
| ledger.json（最终） | 1,280 | 1,280 | 1,491 | 39 | 0 |

`entries.jsonl` 是追加日志：重试与后续成功会留下重复行，旧失败仍留在文件里；主表、共同点与消融都以 `ledger.json` 去重后的条目为准。两列都保留，避免「最终台账无 429」被读成「从未发生过 429」。

- max_tokens=6000 的条目 **13**（kimi），成功 **11** / 失败 **2**；这是 4000 token 截断后的重试，属于选择性加预算，attempts 已计入上表。

- 本次题面：`redact_input=False`（原 rules-v1 题面，含 case 叙事与 note）。
- 变异自证先跑原案例基线；目标环节基线已同判的变异计入「未隔离」，不算击杀，见 `cases/MUTATION.md`。

## 10. 无泄漏复核：rules-v3 + `--redact-input`（独立 run，不并入主 1,280）

- run：`runs/20261218T073744Z-eval-noleak`；案 40 个 × 厂商 4 家 × 模式 2 个 × 重复 [1]；共 320 条；已作答 300，未作答 20（其中 error 19）。
- 题面：`redact_input=true`（去掉 case title/description、constraints 的 note/provenance/gate 与注释字段）；规则：`rules-v3`（在 rules-v1/v2 上追加当前新板语义、new_source、构建绑定、IRQ/DMA 与来源类型）。
- 该 run 使用**当前门禁**与当前 40 个 eval 案例；主表 1,280 条仍是旧 rules-v1、旧题面与旧门禁。两者不合并、不逐案比较；本条只回答「不开答案线索时还能不能复现当前门禁」。
- 本版是 1 次重复、无消融的复核样本；样本小，只作方向性证据，不替代主表的重复/消融结论。

| 厂商 | 模式 | n | 总判决相符 | 决定环节 / 逐环节 | 未作答 | error |
| --- | --- | --- | --- | --- | --- | --- |
| DeepSeek | fields | 40 | 27/40（67.5%） | 27/40（67.5%） | 0 | 0 |
| DeepSeek | stages | 40 | 26/40（65.0%） | 244/320（76.2%） | 0 | 0 |
| GLM | fields | 40 | 25/40（62.5%） | 26/40（65.0%） | 0 | 0 |
| GLM | stages | 40 | 22/40（55.0%） | 196/320（61.3%） | 0 | 0 |
| Kimi | fields | 40 | 29/40（72.5%） | 28/40（70.0%） | 5 | 5 |
| Kimi | stages | 40 | 23/40（57.5%） | 168/320（52.5%） | 12 | 12 |
| MiniMax | fields | 40 | 28/40（70.0%） | 25/40（62.5%） | 1 | 1 |
| MiniMax | stages | 40 | 27/40（67.5%） | 216/320（67.5%） | 2 | 1 |

逐条作答与错误明细见该 run 的 `LEDGER.md`/`ledger.json`；主表与 rules-v2 复核见 §1–§8。
