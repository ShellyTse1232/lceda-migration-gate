# rules-v5 小样本探针（2026-12-21）

> 目的：对 rules-v4 无泄漏主表里的共同盲区 `case_k_real_rev2_declared`（0/12）做归因；
> 只做小样本探针，**不替代 EVAL.md 的 rules-v4 主表**，不将 v5 宣布为新主口径。

## 归因：不只是规则措辞，v4 题面还缺新板字段

`tools/predict_ledger.py` 的 `visible_input()` 用 `_compact_board()` 生成题面，在 rules-v1–v4 中只给了：

- 旧板 `mcu` / `crystals` / `board_pins`；
- 新板 `new_board_pins` / `new_provenance`（`new_source` 另在 constraints 中）。

**新板的 `mcu` / `crystals` 没有进题面**。rules-v3 文本要求「给了 --new 时型号比新板 mcu、晶振取新板 crystals」，
但题面里没有 `new_mcu` / `new_crystals`，因此阶段模式把 `型号一致性`、`板载晶振` 判 PENDING 不是模型无据；
两字段模式也只能靠猜。这是输入构造缺口，而非纯规则缺句。

## rules-v5 只追加（不改 v1–v4 文本和题面）

`tools/predict_ledger.py`：

- 新增 `rules-v5` profile（`RULES_V5 = RULES_V4 + RULES_V5_APPENDIX`）；v1–v4 逐字节不变。
- 仅 v5 的 `visible_input(..., include_new_board_details=True)` 在 `board` 里补充
  `new_mcu` / `new_crystals`（来源于 `new_board` 的 `mcu` / `crystals`）。
- 附录澄清：新板语义用 `new_mcu` / `new_crystals`；现行 pin 表看 `new_board_pins`；
  `board_net` 不要求与 `signal` 同名；`change_kind/peripheral` 只是说明字段；
  `verified=false` 只是约束段填写状态，不使固件适配性 PENDING。

## 小样本与结果

复用 `eval_cases` 的 **17 个带 `new` 板事实的案例**（含 `case_k_real_rev2_declared`、`case_j_real_rev2` 等），
`--rules-profile rules-v5 --redact-input --mode fields --repeat 2`（17×4×2=136 条）；
再对 `case_k_real_rev2_declared` 单独跑 `--mode both --repeat 3`。
run：`runs/20261221T080500Z-eval-rules5/`，`ledger.json` 共 152 条；重试后余 **5 条 MiniMax 空响应**
（全在 136 条 fields 子集中）。

| 子集 | rules-v4 同键（从主 run 取） | rules-v5 探针 | 说明 |
| --- | ---: | ---: | --- |
| 17 案 fields repeat1–2，共 136 条 | 86/136（63.2%），7 error | 91/136（66.9%），5 error | +5 条描述性，未做显著性 |
| `case_k_real_rev2_declared` fields（12 次） | 0/12 | 3/12 | GLM 3/3 PASS；DS/Kimi/MiniMax 仍 PENDING×3 |
| `case_k_real_rev2_declared` stages 行（96 行） | 67/96 | 73/96 | stage 剩余错误：固件适配性 PENDING×8、引脚 FAIL×3、旧板来源 FAIL×3、体积 PENDING×1；另有 1 条未作答 |

**结论**：v5 的输入补全把 K 的 fields 从 0/12 提到 3/12，说明「新板字段缺失」是盲区的一个真实原因；
但只救回 GLM；stage 模式仍 15 行不符 + 8 行未作答。探针没有达到可转正的门槛：

- **不把 rules-v5 当当前主表**；[EVAL.md](../EVAL.md) 仍是 rules-v4 的 1,280 条；
- 没有对 v5 跑完整 40 案 × 4 家 × 3 次 × 两模式，不做整体比较；
- 下一步应先读 K 的剩余模型输出（仍多把固件/引脚判成非 PASS），再决定是补规则还是停止 prompt 调参；
  不建议为了 K 直接全量烧一轮。

复现：

```powershell
$newcases = 'case_b_clock,case_i_board_change,case_j_real_rev2,case_k_real_rev2_declared,var_b_apb1_div2,var_b_flash_capacity_plus_one,var_b_flash_over_one,var_b_model_unverified,var_b_no_hse,var_b_no_pins_mapping,var_b_pll_source_hsi,var_b_ram_capacity_exact,var_b_ram_over,var_g_new_board_old_pins_missing,var_k_only_one_declared,var_k_previous_pin,var_k_wrong_board_net'
python tools/predict_ledger.py --cases-dir eval_cases --cases $newcases --mode fields --repeat 2 --ablation none `
  --vendors deepseek,minimax,glm,kimi --concurrency 8 --vendor-concurrency kimi=8 `
  --rules-profile rules-v5 --redact-input --attempts 3 --retry-backoff 2 --max-tokens 8192 `
  --tag eval-rules5 --run-dir runs/20261221T080500Z-eval-rules5
python tools/predict_ledger.py --cases-dir eval_cases --cases case_k_real_rev2_declared --mode both --repeat 3 `
  --ablation none --vendors deepseek,minimax,glm,kimi --concurrency 8 --vendor-concurrency kimi=8 `
  --rules-profile rules-v5 --redact-input --attempts 3 --retry-backoff 2 --max-tokens 8192 `
  --tag eval-rules5 --run-dir runs/20261221T080500Z-eval-rules5
```
