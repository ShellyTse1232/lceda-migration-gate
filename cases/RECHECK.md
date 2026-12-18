# 复验对账

由 ```python tools/recheck.py --all``` 生成，不要手改。

每条对账回答两件事：**只改了声明吗**（按角色比对输入指纹），**判决怎么变**（两侧各跑一次门禁）。

## case_h_fw_can_mismatch → case_g_real_hold

改动说明（人工写，供阅读；证据是下面的字段级差异）：CAN 目标 500 kbps → 1 Mbps

| 输入角色 | 是否变化 | 说明 |
| --- | --- | --- |
| constraints | 变了 | 6e542d147c94… → af378ce63238… |
| old | 没变 | 同一份（路径不同） |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份 |
| device | 没变 | 同一份 |

只改了这一份输入：`constraints.json`；板级事实、固件、ELF、器件文件都是同一份。

### 约束字段级差异（自动计算，共 4 处）

| 字段 | 改前 | 改后 |
| --- | --- | --- |
| `case_id` | "case_h_fw_can_mismatch" | "case_g_real_hold" |
| `clock_requirements.can_bit_timing.baudrate_bps` | 500000 | 1000000 |
| `clock_requirements.can_bit_timing.note` | "约束目标 500 kbps；上游固件实际是 1 Mbps（1.ioc）" | "与上游固件 1.ioc 的实际配置一致（1 Mbps）；此前的 500 kbps 是笔误" |
| `note` | "真实工程 + 真实固件：CAN1 在 PD0/PD1；固件 CAN 1 Mbps/57.14%，约束写 500 kbps → 固件适配性 FAIL。" | "真实工程 + 真实固件：CAN1 保持 PD0/PD1；型号订货码按 DS8626 核实，ELF 为 GCC 移植产物，执行七道判据全 PASS。" |

总判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 固件适配性 | FAIL | PASS |

迁移结论（改后）：`PENDING` — 未提供新板网表（--new）：本次只校验约束方案，不构成迁移结论

---

## case_j_real_rev2 → case_k_real_rev2_declared

改动说明（人工写，供阅读；证据是下面的字段级差异）：补 4 处 rev2 网络对调声明

| 输入角色 | 是否变化 | 说明 |
| --- | --- | --- |
| constraints | 变了 | 7d9de2a7c7de… → af4a36d51000… |
| old | 没变 | 同一份 |
| new | 没变 | 同一份 |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份 |
| device | 没变 | 同一份 |

只改了这一份输入：`constraints.json`；板级事实、固件、ELF、器件文件都是同一份。

### 约束字段级差异（自动计算，共 21 处）

| 字段 | 改前 | 改后 |
| --- | --- | --- |
| `case_id` | "case_j_real_rev2" | "case_k_real_rev2_declared" |
| `generated_by` | "在 cases/case_i_board_change/constraints.json 基础上只改 case_id / note / generated_by / new… | "在 cases/case_j_real_rev2/constraints.json 基础上改 pins_mapping / note" |
| `note` | "真实 rev2：脚本把 MCU 页上 CAN 两路网络标签所挂的短线段对调（8 行），由客户端导出网表；PD0/PD1 改接 CAN_2_*，PB12/PB6 改接 CAN… | "与案例 J 同一份 rev2 事实，区别只在约束声明了 4 处网络变化。固件不用改：CAN1 仍在 PD0/PD1、CAN2 仍在 PB12/PB6，只是这两组脚现在接到对… |
| `pins_mapping[0].board_net` | "CAN_1_TX" | "CAN_2_TX" |
| `pins_mapping[0].change_kind` | "keep" | "net_swap" |
| `pins_mapping[0].note` | "真实工程里 CAN1_TX 已在 PD1。" | "rev2：PD1 改接第二路收发器，网络由 CAN_1_TX 变为 CAN_2_TX；引脚不变。" |
| `pins_mapping[1].board_net` | "CAN_1_RX" | "CAN_2_RX" |
| `pins_mapping[1].change_kind` | "keep" | "net_swap" |
| `pins_mapping[1].note` | "真实工程里 CAN1_RX 已在 PD0。" | "rev2：PD0 改接第二路收发器，网络由 CAN_1_RX 变为 CAN_2_RX；引脚不变。" |
| `pins_mapping[2].board_net` | （无） | "CAN_1_RX" |
| `pins_mapping[2].change_kind` | （无） | "net_swap" |
| `pins_mapping[2].note` | （无） | "rev2：PB12 改接第一路收发器，网络由 CAN_2_RX 变为 CAN_1_RX；引脚不变。" |
| `pins_mapping[2].peripheral` | （无） | "CAN2" |
| `pins_mapping[2].signal` | （无） | "CAN2_RX" |
| `pins_mapping[2].target_pin` | （无） | "PB12" |
| `pins_mapping[3].board_net` | （无） | "CAN_1_TX" |
| `pins_mapping[3].change_kind` | （无） | "net_swap" |
| `pins_mapping[3].note` | （无） | "rev2：PB6 改接第一路收发器，网络由 CAN_2_TX 变为 CAN_1_TX；引脚不变。" |
| `pins_mapping[3].peripheral` | （无） | "CAN2" |
| `pins_mapping[3].signal` | （无） | "CAN2_TX" |
| `pins_mapping[3].target_pin` | （无） | "PB6" |

总判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 旧板→新板变化 | FAIL | PASS |
| 引脚占用与复用 | FAIL | PASS |

迁移结论（改后）：`PASS` — 旧板 → 新板的变化均已声明

---

## case_l_sample_point → case_g_real_hold

改动说明（人工写，供阅读；证据是下面的字段级差异）：去掉采样点目标 87.5%

| 输入角色 | 是否变化 | 说明 |
| --- | --- | --- |
| constraints | 变了 | c050eb2c24b5… → af378ce63238… |
| old | 没变 | 同一份（路径不同） |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份 |
| device | 没变 | 同一份 |

只改了这一份输入：`constraints.json`；板级事实、固件、ELF、器件文件都是同一份。

### 约束字段级差异（自动计算，共 5 处）

| 字段 | 改前 | 改后 |
| --- | --- | --- |
| `case_id` | "case_l_sample_point" | "case_g_real_hold" |
| `clock_requirements.can_bit_timing.note` | "目标 87.5% 是 CiA 惯例，写进约束才是判据；容差 2.5 个百分点。同一分频下 85.71%（BS1=5/BS2=1）可实现，见 clock_tree 的候选表。" | "与上游固件 1.ioc 的实际配置一致（1 Mbps）；此前的 500 kbps 是笔误" |
| `clock_requirements.can_bit_timing.sample_point_pct` | 87.5 | null |
| `generated_by` | "在 cases/case_g_real_hold/constraints.json 基础上加 can_bit_timing.sample_point_pct" | "tools/build_constraints.py" |
| `note` | "同一块真板、同一份真固件（1.ioc：1 Mbps、BS1/BS2=3TQ、采样点 57.14%），约束把采样点目标写成 87.5%±2.5。判 FAIL 的依据是约束里的… | "真实工程 + 真实固件：CAN1 保持 PD0/PD1；型号订货码按 DS8626 核实，ELF 为 GCC 移植产物，执行七道判据全 PASS。" |

总判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 固件适配性 | FAIL | PASS |

迁移结论（改后）：`PENDING` — 未提供新板网表（--new）：本次只校验约束方案，不构成迁移结论

---

## case_y_sample_edge → case_q_sample_point_ok

改动说明（人工写，供阅读；证据是下面的字段级差异）：采样点目标 88.5% → 87.5%

| 输入角色 | 是否变化 | 说明 |
| --- | --- | --- |
| constraints | 变了 | cc37a853147b… → d3a7b256cc77… |
| old | 没变 | 同一份（路径不同） |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份（路径不同） |
| device | 没变 | 同一份 |

只改了这一份输入：`constraints.json`；板级事实、固件、ELF、器件文件都是同一份。

### 约束字段级差异（自动计算，共 5 处）

| 字段 | 改前 | 改后 |
| --- | --- | --- |
| `case_id` | "case_y_sample_edge" | "case_l_sample_point" |
| `clock_requirements.can_bit_timing.note` | "目标 87.5% 是 CiA 惯例，写进约束才是判据；容差 2.5 个百分点。本案例把目标改成 88.5%（合成缺陷）：同一分频下固件 85.71%（BS1=5/BS2=1… | "目标 87.5% 是 CiA 惯例，写进约束才是判据；容差 2.5 个百分点。同一分频下 85.71%（BS1=5/BS2=1）可实现，见 clock_tree 的候选表。" |
| `clock_requirements.can_bit_timing.sample_point_pct` | 88.5 | 87.5 |
| `generated_by` | "在 cases/case_q_sample_point_ok/constraints.json 基础上只改 can_bit_timing.sample_point_pct（… | "在 cases/case_g_real_hold/constraints.json 基础上加 can_bit_timing.sample_point_pct" |
| `note` | "与案例 Q 同一块真板、同一份真固件（1.ioc 改两行：BS1/BS2=5/1，采样点 85.71%），唯一区别：约束的采样点目标从 87.5% 改成 88.5%。85.… | "真实固件在 Q 中改 BS1/BS2=5/1（采样点 85.71%），约束目标 87.5%±2.5，差 1.79 个百分点在容差内 → 固件适配性 PASS；其余按 G 全过。" |

总判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 固件适配性 | FAIL | PASS |

迁移结论（改后）：`PENDING` — 未提供新板网表（--new）：本次只校验约束方案，不构成迁移结论

---

## case_ac_partial_declare → case_k_real_rev2_declared

改动说明（人工写，供阅读；证据是下面的字段级差异）：只声明 2 根 → 补齐 4 根

| 输入角色 | 是否变化 | 说明 |
| --- | --- | --- |
| constraints | 变了 | fba567329955… → af4a36d51000… |
| old | 没变 | 同一份 |
| new | 没变 | 同一份 |
| elf | 没变 | 同一份 |
| firmware | 没变 | 同一份 |
| device | 没变 | 同一份 |

只改了这一份输入：`constraints.json`；板级事实、固件、ELF、器件文件都是同一份。

### 约束字段级差异（自动计算，共 26 处）

| 字段 | 改前 | 改后 |
| --- | --- | --- |
| `case_id` | "case_ac_partial_declare" | "case_k_real_rev2_declared" |
| `generated_by` | "在 cases/case_k_real_rev2_declared/constraints.json 基础上只删掉 PD0/PD1 两条声明（合成改动）" | "在 cases/case_j_real_rev2/constraints.json 基础上改 pins_mapping / note" |
| `note` | "与案例 K 同一份 rev2 事实与同一组声明，唯一区别：pins_mapping 只保留 PB12/PB6 两条声明，删掉 PD0/PD1（CAN1_RX/CAN1_TX… | "与案例 J 同一份 rev2 事实，区别只在约束声明了 4 处网络变化。固件不用改：CAN1 仍在 PD0/PD1、CAN2 仍在 PB12/PB6，只是这两组脚现在接到对… |
| `pins_mapping[0].board_net` | "CAN_1_RX" | "CAN_2_TX" |
| `pins_mapping[0].note` | "rev2：PB12 改接第一路收发器，网络由 CAN_2_RX 变为 CAN_1_RX；引脚不变。" | "rev2：PD1 改接第二路收发器，网络由 CAN_1_TX 变为 CAN_2_TX；引脚不变。" |
| `pins_mapping[0].peripheral` | "CAN2" | "CAN1" |
| `pins_mapping[0].signal` | "CAN2_RX" | "CAN1_TX" |
| `pins_mapping[0].target_pin` | "PB12" | "PD1" |
| `pins_mapping[1].board_net` | "CAN_1_TX" | "CAN_2_RX" |
| `pins_mapping[1].note` | "rev2：PB6 改接第一路收发器，网络由 CAN_2_TX 变为 CAN_1_TX；引脚不变。" | "rev2：PD0 改接第二路收发器，网络由 CAN_1_RX 变为 CAN_2_RX；引脚不变。" |
| `pins_mapping[1].peripheral` | "CAN2" | "CAN1" |
| `pins_mapping[1].signal` | "CAN2_TX" | "CAN1_RX" |
| `pins_mapping[1].target_pin` | "PB6" | "PD0" |
| `pins_mapping[2].board_net` | （无） | "CAN_1_RX" |
| `pins_mapping[2].change_kind` | （无） | "net_swap" |
| `pins_mapping[2].note` | （无） | "rev2：PB12 改接第一路收发器，网络由 CAN_2_RX 变为 CAN_1_RX；引脚不变。" |
| `pins_mapping[2].peripheral` | （无） | "CAN2" |
| `pins_mapping[2].signal` | （无） | "CAN2_RX" |
| `pins_mapping[2].target_pin` | （无） | "PB12" |
| `pins_mapping[3].board_net` | （无） | "CAN_1_TX" |
| `pins_mapping[3].change_kind` | （无） | "net_swap" |
| `pins_mapping[3].note` | （无） | "rev2：PB6 改接第一路收发器，网络由 CAN_2_TX 变为 CAN_1_TX；引脚不变。" |
| `pins_mapping[3].peripheral` | （无） | "CAN2" |
| `pins_mapping[3].signal` | （无） | "CAN2_TX" |
| `pins_mapping[3].target_pin` | （无） | "PB6" |
| `provenance.note` | "案例标注：立创EDA导出（含合成改动）" | （无） |

总判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 旧板→新板变化 | FAIL | PASS |

迁移结论（改后）：`PASS` — 旧板 → 新板的变化均已声明

---

## 边界

- 对账只比较本仓库里的案例输入；真实工程改版还要先重新导出网表（`tools/enet_facts.py`）。
- 指纹相同不代表导出时间相同：时间与来源写在 `_provenance` / `old_source` 里，这里只比内容。
- 字段级差异是按 JSON 路径自动展开的；它说明声明改了什么，不判断「该改固件还是改约束」。
- 本工具不改任何文件；修复动作由人执行，或由 `tools/migrate.py` 出方案。
