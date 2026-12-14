# 复验对账

由 ```python tools/recheck.py --all``` 生成，不要手改。

每条对账回答两件事：**只改了声明吗**（按角色比对输入指纹），**判决怎么变**（两侧各跑一次门禁）。

## case_h_fw_can_mismatch → case_g_real_hold

改动：CAN 目标 500 kbps → 1 Mbps

| 输入角色 | 是否变化 | 说明 |
| --- | --- | --- |
| constraints | 变了 | 773683b0bf18… → 1a4df7a7e83d… |
| old | 没变 | 同一份（路径不同） |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份 |
| device | 没变 | 同一份 |

只改了这一份输入：`constraints.json`；板级事实、固件、ELF、器件文件都是同一份。

总判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 固件适配性 | FAIL | PASS |

迁移结论（改后）：`PENDING` — 未提供新板网表（--new）：本次只校验约束方案，不构成迁移结论

---

## case_j_real_rev2 → case_k_real_rev2_declared

改动：补 4 处 rev2 网络对调声明

| 输入角色 | 是否变化 | 说明 |
| --- | --- | --- |
| constraints | 变了 | 49372076ace9… → 1cf581129d94… |
| old | 没变 | 同一份 |
| new | 没变 | 同一份 |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份 |
| device | 没变 | 同一份 |

只改了这一份输入：`constraints.json`；板级事实、固件、ELF、器件文件都是同一份。

总判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 旧板→新板变化 | FAIL | PASS |
| 引脚占用与复用 | FAIL | PASS |

迁移结论（改后）：`PASS` — 旧板 → 新板的变化均已声明

---

## case_l_sample_point → case_g_real_hold

改动：去掉采样点目标 87.5%

| 输入角色 | 是否变化 | 说明 |
| --- | --- | --- |
| constraints | 变了 | ff4f6e5211c3… → 1a4df7a7e83d… |
| old | 没变 | 同一份（路径不同） |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份 |
| device | 没变 | 同一份 |

只改了这一份输入：`constraints.json`；板级事实、固件、ELF、器件文件都是同一份。

总判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 固件适配性 | FAIL | PASS |

迁移结论（改后）：`PENDING` — 未提供新板网表（--new）：本次只校验约束方案，不构成迁移结论

---

## case_y_sample_edge → case_q_sample_point_ok

改动：采样点目标 88.5% → 87.5%

| 输入角色 | 是否变化 | 说明 |
| --- | --- | --- |
| constraints | 变了 | 6a7433eb22a5… → 5f2f85891fe8… |
| old | 没变 | 同一份（路径不同） |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份（路径不同） |
| device | 没变 | 同一份 |

只改了这一份输入：`constraints.json`；板级事实、固件、ELF、器件文件都是同一份。

总判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 固件适配性 | FAIL | PASS |

迁移结论（改后）：`PENDING` — 未提供新板网表（--new）：本次只校验约束方案，不构成迁移结论

---

## case_ac_partial_declare → case_k_real_rev2_declared

改动：只声明 2 根 → 补齐 4 根

| 输入角色 | 是否变化 | 说明 |
| --- | --- | --- |
| constraints | 变了 | 635b3cd76c34… → 1cf581129d94… |
| old | 没变 | 同一份 |
| new | 没变 | 同一份 |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份 |
| device | 没变 | 同一份 |

只改了这一份输入：`constraints.json`；板级事实、固件、ELF、器件文件都是同一份。

总判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 旧板→新板变化 | FAIL | PASS |

迁移结论（改后）：`PASS` — 旧板 → 新板的变化均已声明

---

## 边界

- 对账只比较本仓库里的案例输入；真实工程改版还要先重新导出网表（`tools/enet_facts.py`）。
- 指纹相同不代表导出时间相同：时间与来源写在 `_provenance` / `old_source` 里，这里只比内容。
- 本工具不改任何文件；修复动作由人执行，或由 `tools/migrate.py` 出方案。
