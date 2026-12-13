# 复验对账

由 ```python tools/recheck.py --all``` 生成，不要手改。

每条对账回答两件事：**只改了声明吗**（按角色比对输入指纹），**判决怎么变**（两侧各跑一次门禁）。

## case_h_fw_can_mismatch → case_g_real_hold

改动：CAN 目标 500 kbps → 1 Mbps

| 输入角色 | 是否变化 | 说明 |
| --- | --- | --- |
| constraints | 变了 | 0e657a3339fc… → c4081f36429d… |
| old | 没变 | 同一份（路径不同） |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份 |
| device | 没变 | 同一份 |

单变量对账：只有 `constraints.json` 变了，板级事实、固件、ELF、器件文件都是同一份。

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
| constraints | 变了 | 46a7be1192ae… → f14e4f3326bb… |
| old | 没变 | 同一份 |
| new | 没变 | 同一份 |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份 |
| device | 没变 | 同一份 |

单变量对账：只有 `constraints.json` 变了，板级事实、固件、ELF、器件文件都是同一份。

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
| constraints | 变了 | 4cb8ac8e8fea… → c4081f36429d… |
| old | 没变 | 同一份（路径不同） |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份 |
| device | 没变 | 同一份 |

单变量对账：只有 `constraints.json` 变了，板级事实、固件、ELF、器件文件都是同一份。

总判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 固件适配性 | FAIL | PASS |

迁移结论（改后）：`PENDING` — 未提供新板网表（--new）：本次只校验约束方案，不构成迁移结论

---

## 边界

- 对账只比较本仓库里的案例输入；真实工程改版还要先重新导出网表（`tools/enet_facts.py`）。
- 指纹相同不代表导出时间相同：时间与来源写在 `_provenance` / `old_source` 里，这里只比内容。
- 本工具不改任何文件；修复动作由人执行，或由 `tools/migrate.py` 出方案。
