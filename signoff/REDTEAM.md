# 作者构造的假 PASS 对抗：影子运行记录

由 `python tools/redteam.py --write` 生成；预期在运行前冻结于 `signoff/adversarial/expected.json`。

> **这不是外部人工盲测。** 作者知道实现与这些形状，能防回归，不能证明没有未知漏判；`human_blind=false`。P3 的外部盲测闸门仍未关闭，当前只称预检/第二双眼睛。

- 预期文件 SHA-256：`0b3698c72ca1faf8d4490449b3811721e3bb93040fbf0226d403d11928e34d09`
- 运行时间（UTC）：2026-12-23T11:17:05+00:00
- 正例控制：**1/1**，误拒 **0**
- 攻击拦截：**14/14**
- 全部符合冻结预期：**True**

## 正例（防“一律拒签显得安全”）

| id | 检查结论 | 可签核 | 夹具 | 通过 |
| --- | --- | --- | --- | --- |
| `control_base_fixture` | PASS | True | True | 是 |

## 对抗（本不该签却被放过的形状）

| id | 类型 | 观察 | 原因码 | 符合预期 |
| --- | --- | --- | --- | --- |
| `attack_missing_new_g` | gate+signoff | check=PASS eligible=False | migration_not_established · source_set_complete · signoff_block_missing · signoff_scope_valid | 是 |
| `attack_scope_claim_release` | gate+signoff | check=PASS eligible=False | signoff_scope_overreach | 是 |
| `attack_missing_approver` | gate+signoff | check=PASS eligible=False | contract_approval_missing | 是 |
| `attack_missing_change_types` | gate+signoff | check=PASS eligible=False | change_types_missing · change_type_underdeclared | 是 |
| `attack_underdeclare_change` | gate+signoff | check=PASS eligible=False | change_type_underdeclared · change_type_mismatch | 是 |
| `attack_approval_claims_external` | gate+signoff | check=PASS eligible=False | contract_approval_evidence_level | 是 |
| `attack_manifest_missing_compile_unit` | gate+signoff | check=PASS eligible=False | source_set_complete | 是 |
| `attack_manifest_missing_firmware_binding` | gate+signoff | check=PASS eligible=False | source_set_complete | 是 |
| `attack_synthetic_board` | gate+signoff | check=PASS eligible=False | source_level_not_signable · signoff_block_missing · signoff_scope_valid · change_type_underdeclared | 是 |
| `attack_missing_required_pin_table` | gate+signoff | check=FAIL eligible=False | check_verdict_pass · migration_not_established · criterion_not_passed:旧板→新板变化 · criterion_not_passed:引脚占用与复用 · all_required_criteria_executed · raw_netlist_derivation_mismatch · change_type_underdeclared · change_type_mismatch · firmware_rebuild_board_changed | 是 |
| `attack_tampered_payload` | evidence_pack | integrity=False rules_ok=True | payload_hash_mismatch | 是 |
| `attack_removed_payload_member` | evidence_pack | integrity=False rules_ok=True | missing_payload | 是 |
| `attack_extra_pack_member` | evidence_pack | integrity=False rules_ok=True | extra_payload | 是 |
| `attack_changed_rule_version` | evidence_pack | integrity=True rules_ok=False | rules_changed · rules_digest_mismatch | 是 |

## 未完成的外部环节

- **外部人工盲测仍待完成**：需要不读实现的人仅凭章程写死预期，本轮没有做也不冒充。
- 由不读实现的人仅凭章程构造盲测、先冻结预期再运行；本轮是作者自测，不冒充盲测。
- 记录外部人工复核的误拒、复审工时和残余风险。
- 外部授权签字人名单为空；没有真实签核记录，工具不对外宣称已有签字资格。
