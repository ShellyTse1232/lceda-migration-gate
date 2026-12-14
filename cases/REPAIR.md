# 修复复验表

由 ```python tools/repair.py --all``` 生成，不要手改。

每行回答三件事：**改哪里**（哪些输入）、**改完能不能过**（判决）、**只改了那里吗**（逐行 / 逐字段差异）。

自动修复 6/6 项到达 PASS；不能自动修的 2 项见文末。

| # | 修复 | 案例 | 改前 | 改后 | 改了哪个输入 |
| --- | --- | --- | --- | --- | --- |
| 1 | fw-can-sample | case_l_sample_point | FAIL | PASS | fw.ioc |
| 2 | fw-can-baud | case_h_fw_can_mismatch | FAIL | PASS | fw.ioc |
| 3 | fw-hse-25m | case_m_crystal_mismatch | FAIL | PASS | constraints.json, fw.ioc |
| 4 | declare-rev2 | case_j_real_rev2 | FAIL | PASS | constraints.json |
| 5 | sample-target | case_y_sample_edge | FAIL | PASS | constraints.json |
| 6 | board-net | case_u_declared_net_wrong | FAIL | PASS | constraints.json |

## 逐项

### fw-can-sample · case_l_sample_point

为什么：真固件采样点 57.14% 低于项目目标 87.5%：把 CAN1 的 BS1/BS2 从 3/3 改成 5/1，同一预分频下采样点变 85.71%

判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 固件适配性 | FAIL | PASS |

固件差异：

```diff
--- 改前
+++ 改后
@@ -4,4 +4,4 @@
 CAD.provider=
-CAN1.BS1=CAN_BS1_3TQ
-CAN1.BS2=CAN_BS2_3TQ
+CAN1.BS1=CAN_BS1_5TQ
+CAN1.BS2=CAN_BS2_1TQ
 CAN1.CalculateBaudRate=1000000
```

### fw-can-baud · case_h_fw_can_mismatch

为什么：约束要 500 kbps、固件是 1 Mbps：把 CAN1 预分频 6 改成 12

判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 固件适配性 | FAIL | PASS |

固件差异：

```diff
--- 改前
+++ 改后
@@ -6,3 +6,3 @@
 CAN1.BS2=CAN_BS2_3TQ
-CAN1.CalculateBaudRate=1000000
+CAN1.CalculateBaudRate=500000
 CAN1.CalculateTimeBit=1000
@@ -10,3 +10,3 @@
 CAN1.IPParameters=CalculateTimeQuantum,CalculateTimeBit,CalculateBaudRate,Prescaler,BS1,BS2
-CAN1.Prescaler=\ 6
+CAN1.Prescaler=\ 12
 CAN2.BS1=CAN_BS1_3TQ
```

### fw-hse-25m · case_m_crystal_mismatch

为什么：约束与固件都按 8 MHz 写、板载是 25 MHz：固件 HSE/PLLM 改成 25，声明同步

判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 板载晶振 | FAIL | PASS |

固件差异：

```diff
--- 改前
+++ 改后
@@ -273,3 +273,3 @@
 RCC.HCLKFreq_Value=168000000
-RCC.HSE_VALUE=8000000
+RCC.HSE_VALUE=25000000
 RCC.HSI_VALUE=16000000
@@ -281,3 +281,3 @@
 RCC.PLLCLKFreq_Value=168000000
-RCC.PLLM=8
+RCC.PLLM=25
 RCC.PLLN=336
```

约束差异：

- clock_requirements.hse_hz: 8000000 → 25000000
- clock_requirements.pll.m: 8 → 25
- note: '合成缺陷件：约束与固件一致地按 8 MHz 晶振设计，而 EPOCH-20 板上 X1 是 25 MHz。只为证明「板载晶振」判据能抓住两边一起错；板级事实仍来自真实网表。' → '合成缺陷件：约束与固件一致地按 8 MHz 晶振设计，而 EPOCH-20 板上 X1 是 25 MHz。只为证明「板载晶振」判据能抓住两边一起错；板级事实仍来自真实网表。（修复：HSE/PLLM 与板载 25MHz 对齐）'

### declare-rev2 · case_j_real_rev2

为什么：真实 rev2 的两路 CAN 收发器对调：补 CAN2 的两条，改 CAN1 的两条 board_net

判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 旧板→新板变化 | FAIL | PASS |
| 引脚占用与复用 | FAIL | PASS |

约束差异：

- pins_mapping[0].board_net: 'CAN_1_TX' → 'CAN_2_TX'
- pins_mapping[0].change_kind: 'keep' → 'net_swap'
- pins_mapping[0].note: '真实工程里 CAN1_TX 已在 PD1。' → 'rev2：PD1 改接第二路收发器（CAN_2_TX），引脚不变。'
- pins_mapping[1].board_net: 'CAN_1_RX' → 'CAN_2_RX'
- pins_mapping[1].change_kind: 'keep' → 'net_swap'
- pins_mapping[1].note: '真实工程里 CAN1_RX 已在 PD0。' → 'rev2：PD0 改接第二路收发器（CAN_2_RX），引脚不变。'
- pins_mapping[2]: （新增）{"signal": "CAN2_RX", "peripheral": "CAN2", "target_pin": "PB12", "board_net": "
- pins_mapping[3]: （新增）{"signal": "CAN2_TX", "peripheral": "CAN2", "target_pin": "PB6", "board_net": "C

### sample-target · case_y_sample_edge

为什么：约束把采样点目标写成 88.5%，固件 85.71% 差 2.79 个百分点；改回 87.5% 后落入 ±2.5 容差

判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 固件适配性 | FAIL | PASS |

约束差异：

- clock_requirements.can_bit_timing.sample_point_pct: 88.5 → 87.5

### board-net · case_u_declared_net_wrong

为什么：rev2 的 PD1 实际接 CAN_2_TX，约束却写回旧网络 CAN_1_TX：把 board_net 改正

判决：`FAIL` → `PASS`

| 环节 | 改前 | 改后 |
| --- | --- | --- |
| 旧板→新板变化 | FAIL | PASS |
| 引脚占用与复用 | FAIL | PASS |

约束差异：

- pins_mapping[0].board_net: 'CAN_1_TX' → 'CAN_2_TX'

## 不能自动修的（human_eco）

| 案例 | 为什么不是工具能修的 |
| --- | --- |
| case_c_size | 94,140 B 的固件放进 64 KB 预算——要删功能或换片，不是改声明能解决的 |
| case_f_pin_conflict | CAN1_RX 想放 PB8，但板上 PB8 是 I2C1_SCL——要么改板、要么换脚 |

## 边界

- 修复计划改的是真实产物（CubeMX `.ioc`、约束文件），不是把门禁调松：
  每项都跑同一套 `gate.py`，判决变化与差异一起给出。
- 只改临时副本；仓库里的案例文件是只读的。
- 计划是代码不是魔法：新增一类缺陷，要么加一条计划，要么写进 human_eco。
