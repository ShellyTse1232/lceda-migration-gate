# 案例验收表

由 ```python tools/run_cases.py``` 生成，不要手改。

板级事实来源（由 `_provenance` 自动判定，不手写）：立创EDA导出 10；立创EDA导出 + rev2 实导 2；立创EDA导出 + 派生新板 2；立创EDA导出（含合成改动） 9；KiCad 导入真实板 2；无旧板 1；合成夹具 6。

| 案例 | 板级事实来源 | 预期 | 实际 | 逐环节 | 结论 |
| --- | --- | --- | --- | --- | --- |
| 案例 A：型号错配拦截 | 立创EDA导出 | FAIL | FAIL | 型号一致性=FAIL；旧板事实来源=跳过；板载晶振=跳过；引脚占用与复用=跳过；固件适配性=跳过；时钟与 CAN 位时序=跳过；固件体积=跳过 | 一致 |
| 案例 AA：新板来源类型不一致 | 立创EDA导出 + 派生新板 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；旧板→新板变化=FAIL；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 AB：Flash 超 1 字节 | 合成夹具 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=FAIL | 一致 |
| 案例 AC：只补了 2/4 声明 | 立创EDA导出（含合成改动） | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；旧板→新板变化=FAIL；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 AD：mcu.hse_hz 退路 | 立创EDA导出（含合成改动） | PASS | PASS | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 AE：固件仍用 F103 的中断名/DMA 映射 | 合成夹具 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；旧板→新板变化=PASS；引脚占用与复用=PASS；固件适配性=FAIL；时钟与 CAN 位时序=PASS；固件体积=PENDING | 一致 |
| 案例 AF：第二块真实立创工程（F103C8T6 最小系统/扩展板） | 立创EDA导出 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=FAIL；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 B：换主控 F103→F407 后的时钟、CAN 位时序与体积全链路 | 合成夹具 | PASS | PASS | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；旧板→新板变化=PASS；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 C：固件体积超限拦截 | KiCad 导入真实板 | FAIL | FAIL | 型号一致性=PENDING；旧板事实来源=PASS；板载晶振=PENDING；引脚占用与复用=PENDING；固件适配性=PENDING；时钟与 CAN 位时序=PENDING；固件体积=FAIL | 一致 |
| 案例 D：固件放得下（体积判据的通过路径） | KiCad 导入真实板 | PENDING | PENDING | 型号一致性=PENDING；旧板事实来源=PASS；板载晶振=PENDING；引脚占用与复用=PASS；固件适配性=PENDING；时钟与 CAN 位时序=PENDING；固件体积=PASS | 一致 |
| 案例 E：真实工程作为旧硬件（立创 EDA 网表） | 立创EDA导出 | PENDING | PENDING | 型号一致性=PENDING；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PENDING；固件适配性=PENDING；时钟与 CAN 位时序=PASS；固件体积=PENDING | 一致 |
| 案例 F：真实工程上的引脚占用冲突（PB8 已接 I2C1） | 立创EDA导出 | FAIL | FAIL | 型号一致性=PENDING；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=FAIL；固件适配性=FAIL；时钟与 CAN 位时序=PASS；固件体积=PENDING | 一致 |
| 案例 G：真实工程 + 真实固件的正确持平路径 | 立创EDA导出 | PASS | PASS | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 H：真实固件的 CAN 配置与约束不一致 | 立创EDA导出 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=FAIL；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 I：板子改了，约束与固件都没跟上 | 立创EDA导出 + 派生新板 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；旧板→新板变化=FAIL；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 J：真实 rev2 改了板子，约束没跟上 | 立创EDA导出 + rev2 实导 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；旧板→新板变化=FAIL；引脚占用与复用=FAIL；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 K：真实 rev2 的变化被约束声明后放行 | 立创EDA导出 + rev2 实导 | PASS | PASS | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；旧板→新板变化=PASS；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 L：真实固件的 CAN 采样点低于项目目标 | 立创EDA导出 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=FAIL；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 M：板载晶振与设计不一致（合成缺陷） | 立创EDA导出 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=FAIL；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 N：板载两颗 MHz 晶振，HSE 无法判定 | 立创EDA导出（含合成改动） | PENDING | PENDING | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PENDING；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 O：只给约束方案，没给旧板事实 | 无旧板 | PENDING | PENDING | 型号一致性=PENDING；旧板事实来源=PENDING；板载晶振=PENDING；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 P：时钟配置超出器件上限 | 合成夹具 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=FAIL；时钟与 CAN 位时序=FAIL；固件体积=PASS | 一致 |
| 案例 Q：CAN 采样点落在容差边界内 | 立创EDA导出 | PASS | PASS | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 R：把 CAN2_RX 挪到 PB9，芯片不支持该复用 | 立创EDA导出（含合成改动） | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=FAIL；固件适配性=FAIL；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 S：Flash 恰好等于容量 | 合成夹具 | PASS | PASS | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 T：旧板事实与声明的工程快照不一致 | 立创EDA导出（含合成改动） | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=FAIL；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 U：声明了变化但网络名写错 | 立创EDA导出（含合成改动） | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；旧板→新板变化=FAIL；引脚占用与复用=FAIL；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 V：旧板来源类型写错 | 立创EDA导出（含合成改动） | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=FAIL；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 W：新板快照过期 | 立创EDA导出（含合成改动） | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；旧板→新板变化=FAIL；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 X：RAM 超限 | 合成夹具 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=FAIL | 一致 |
| 案例 Y：采样点刚出容差 | 立创EDA导出 | FAIL | FAIL | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PASS；引脚占用与复用=PASS；固件适配性=FAIL；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |
| 案例 Z：只有 32.768kHz RTC 晶振 | 立创EDA导出（含合成改动） | PENDING | PENDING | 型号一致性=PASS；旧板事实来源=PASS；板载晶振=PENDING；引脚占用与复用=PASS；固件适配性=PASS；时钟与 CAN 位时序=PASS；固件体积=PASS | 一致 |

## 签核资格（不改变三态）

签核资格（独立层，不改变三态）：32 个可运行案例中可签核 0 个；检查 PASS 但不可签核 6 个。
- 案例 G：检查 PASS；签核资格 不可签核：只验约束方案：未提供可读的新板网表（--new）或迁移结论非 PASS，不构成迁移签核范围；未提供新板网表（--new）：本次只校验约束方案，不构成迁移结论（`migration_not_established`）。
- `PASS` 只表示已执行且证据齐全的检查通过；签核资格另判，最终放行仍由有名字的人签。
