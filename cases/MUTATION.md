# 变异击杀表

由 ```python tools/mutate.py``` 生成，不要手改。

击杀 30/30（100.0%）；漏判 0；语义偏差 0；未隔离 0；变异失败 0。

| # | 变异 | 案例 | 目标环节 | 基线 | 预期 | 实际 | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | fw-pin-move | case_g_real_hold | 固件适配性 | PASS | FAIL | FAIL | 击杀 |
| 2 | fw-hse-8m | case_g_real_hold | 固件适配性 | PASS | FAIL | FAIL | 击杀 |
| 3 | both-hse-8m | case_g_real_hold | 板载晶振 | PASS | FAIL | FAIL | 击杀 |
| 4 | board-crystal-8m | case_g_real_hold | 板载晶振 | PASS | FAIL | FAIL | 击杀 |
| 5 | fw-can-psc | case_g_real_hold | 固件适配性 | PASS | FAIL | FAIL | 击杀 |
| 6 | ioc-sysclk | case_g_real_hold | 固件适配性 | PASS | FAIL | FAIL | 击杀 |
| 7 | device-apb1 | case_g_real_hold | 时钟与 CAN 位时序 | PASS | FAIL | FAIL | 击杀 |
| 8 | device-unverified | case_g_real_hold | 时钟与 CAN 位时序 | PASS | PENDING | PENDING | 击杀 |
| 9 | old-sha | case_g_real_hold | 旧板事实来源 | PASS | FAIL | FAIL | 击杀 |
| 10 | new-undeclared | case_k_real_rev2_declared | 旧板→新板变化 | PASS | FAIL | FAIL | 击杀 |
| 11 | new-declared-net | case_k_real_rev2_declared | 旧板→新板变化 | PASS | FAIL | FAIL | 击杀 |
| 12 | pin-boardnet | case_g_real_hold | 引脚占用与复用 | PASS | FAIL | FAIL | 击杀 |
| 13 | elf-bigger | case_d_fit | 固件体积 | PASS | FAIL | FAIL | 击杀 |
| 14 | model-other | case_g_real_hold | 型号一致性 | PASS | FAIL | FAIL | 击杀 |
| 15 | pin-boot0 | case_g_real_hold | 引脚占用与复用 | PASS | FAIL | FAIL | 击杀 |
| 16 | new-source-sha | case_k_real_rev2_declared | 旧板→新板变化 | PASS | FAIL | FAIL | 击杀 |
| 17 | crystal-two | case_g_real_hold | 板载晶振 | PASS | PENDING | PENDING | 击杀 |
| 18 | ram-over | case_b_clock | 固件体积 | PASS | FAIL | FAIL | 击杀 |
| 19 | old-kind | case_g_real_hold | 旧板事实来源 | PASS | FAIL | FAIL | 击杀 |
| 20 | sample-edge | case_q_sample_point_ok | 固件适配性 | PASS | FAIL | FAIL | 击杀 |
| 21 | new-source-missing | case_k_real_rev2_declared | 旧板→新板变化 | PASS | PENDING | PENDING | 击杀 |
| 22 | new-unreadable | case_k_real_rev2_declared | 旧板→新板变化 | PASS | PENDING | PENDING | 击杀 |
| 23 | new-board-crystal-8m | case_k_real_rev2_declared | 板载晶振 | PASS | FAIL | FAIL | 击杀 |
| 24 | new-board-mcu-wrong | case_k_real_rev2_declared | 型号一致性 | PASS | FAIL | FAIL | 击杀 |
| 25 | build-manifest-elf | case_g_real_hold | 固件适配性 | PASS | FAIL | FAIL | 击杀 |
| 26 | kicad-source-sha | case_c_size | 旧板事实来源 | PASS | FAIL | FAIL | 击杀 |
| 27 | pin-alt-wrong | case_s_size_exact | 引脚占用与复用 | PASS | FAIL | FAIL | 击杀 |
| 28 | fw-c-af-wrong | case_s_size_exact | 固件适配性 | PASS | FAIL | FAIL | 击杀 |
| 29 | ioc-sh-wrong | case_g_real_hold | 固件适配性 | PASS | FAIL | FAIL | 击杀 |
| 30 | af-map-missing | case_s_size_exact | 引脚占用与复用 | PASS | PENDING | PENDING | 击杀 |

## 每条变异在证明什么

| 变异 | 为什么这是缺陷 |
| --- | --- |
| fw-pin-move | 固件把 CAN1_RX 从 PD0 挪到 PB8，约束仍声明 PD0 |
| fw-hse-8m | 固件按 8 MHz 晶振配 PLL，约束与板载是 25 MHz |
| both-hse-8m | 约束与固件一致地按 8 MHz 设计，板载晶振是 25 MHz（两边一起错） |
| board-crystal-8m | 板载晶振改成 8 MHz，约束与固件仍按 25 MHz 设计 |
| fw-can-psc | 固件 CAN1 预分频 6→12：实际波特率是约束的一半 |
| ioc-sysclk | `.ioc` 的 SYSCLK 声明与它自己的 PLL 参数复算结果矛盾 |
| device-apb1 | 器件上限 APB1 降到 30 MHz，设计值 42 MHz 越界 |
| device-unverified | 器件常数未核实：门禁必须转 PENDING 而不是照常签 PASS |
| old-sha | 旧板事实的来源摘要改一位，与约束引用的快照不一致 |
| new-undeclared | 新板 PA2/PA3 网络对调，约束没有声明这次变化 |
| new-declared-net | 新板上已声明的 PD0 接的不是约束写的网络 |
| pin-boardnet | 约束把 CAN1_RX 的板级网络写成 CAN_2_RX |
| elf-bigger | 94 KB 的真实固件放进 64 KB 预算 |
| model-other | 目标型号与工程实际型号不是同一颗 |
| pin-boot0 | 目标脚 BOOT0 在官方数据里没有任何可复用信号：不能当 CAN1_TX |
| new-source-sha | 约束里的新板快照摘要换回旧板摘要：新板事实与声明不是同一次导出 |
| crystal-two | 板上多了一颗 8 MHz 晶振：两颗 MHz 级晶振，无法判定哪颗是 HSE |
| ram-over | RAM 预算只有 2048 B，真实 ELF 实占 3072 B，超出预算 |
| old-kind | 约束按 synthetic 引用旧板，old_device 的来源实际是 project（类型不一致） |
| sample-edge | 采样点目标挪到 88.5%：固件 85.71% 差 2.79 个百分点，超出 ±2.5 容差 |
| new-source-missing | 约束删掉 new_source：给了新板却没声明它引用的是哪次快照 / 哪种事实 |
| new-unreadable | 新板事实文件不是合法 JSON：读不出新板时不能当成「没给新板」放行 |
| new-board-crystal-8m | 新板晶振写成 8 MHz，约束与固件仍是 25 MHz：换晶振必须读新板 |
| new-board-mcu-wrong | 新板主控改成 VGT6，约束目标是 VET6TR：换主控必须读新板 |
| build-manifest-elf | 构建清单的 ELF 摘要改一位：旧 ELF 与清单不一致，构建绑定必须拦住 |
| kicad-source-sha | 真实 Blue Pill 的 KiCad 原理图摘要改一位：旧板事实与声明不是同一版 |
| pin-alt-wrong | 约束把 USB_DM 在 PA11 的 AF 写成 AF0，数据手册是 AF10 |
| fw-c-af-wrong | C 固件引脚表把 USB_DM/PA11 的 AF 写成 0，但 Table 9 要求 AF10 |
| ioc-sh-wrong | 约束要求 TIM1_CH1=PA8，.ioc 的 SH 记录却把 S_TIM1_CH1 指向 TIM2_CH1 |
| af-map-missing | 器件缺 af_map：约束声明了 AF 编号却没有数据手册表，不能签 PASS |

## 边界

- 变异只改案例输入，不改 `tools/` 的代码；门禁的判定函数保持原样。
- 击杀率不是覆盖率：目录里只有 30 条，新增判据时应同步加变异。
- 每条变异先跑原案例做基线；目标环节基线已同判的变异计入「未隔离」，不算击杀。
- 等价变异会虚高击杀率；每条变异都写清「为什么这是缺陷」，可逐条复核。
