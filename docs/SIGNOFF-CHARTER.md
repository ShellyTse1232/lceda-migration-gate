# 签核章程（v1，`constraint-consistency-v1`）

> 这份章程回答四件事：**签了什么、没签什么、缺哪条、哪一版算数**。
> 它不增加第九条判据，也不把三态改成四态。检查结论仍是 `gate.py` 的
> PASS / FAIL / PENDING；签核资格是独立层，最终放行由有名字、被授权的人作出。

## 1. 两句话与一个固定意见

- **检查结论**：只汇总已执行、且证据齐全的八类检查。`PASS` 不等于可签核，更不等于放行。
- **签核资格**：`可签核` / `不可签核（附原因码与文字）`。没有新板、只验约束方案、强制判据未执行、
  证据不全、范围声明缺失，都不能因其余项 PASS 取得资格。

本版只签一种意见（代码常量，不能由约束或调用者改写）：

> 对这份已批准的板级快照、约束合同、固件源码与构建产物，本门禁规定的八类约束关系已全部检查，
> 且没有未解决的不一致。本意见不包括电气兼容、原理图/PCB/DRC、实机行为、烧录一致性、EMC 或安全合规。

签核对象是**给定的约束合同和原理图网表层事实**，不是「板子可投产」，也不是「烧进板子的固件就是这一份」。
案例 J/K 的 rev2 只改原理图、PCB 未同步；门禁只读源码与 ELF，没有烧录或上板证据。谁批准约束合同是
前置条件——工具无法证明合同没有漏掉真实设计意图。

## 2. 为什么案例 G 仍是「检查 PASS、不可签核」

`gate.py` 的 `verdict` 只汇总已执行阶段。不给 `--new` 时它照旧输出 `PASS`，因为没有已执行项失败；
但 `migration` 恒为 `PENDING`，没有覆盖旧板→新板的完整迁移范围。独立层先看到：

- `migration_not_established`：只验约束方案，缺新板网表；
- `criterion_not_passed:旧板→新板变化` 被跳过/缺失（强制范围不完整）；
- `source_set_complete`：历史 `build.json` 只列 `.ioc` 与 linker，没绑定全部 C 编译单元；
- `signoff_block_missing`：没有本版章程要求的范围与合同批准记录。

所以 G 是「**检查 PASS、签核不可签核：只验约束方案**」。三态定义不变，32 个原案例的检查期望不变。
`gate --signoff`：检查 FAIL→1、PENDING→2、**PASS 但不可签核→3**、可签核→0。默认检查模式维持原退出码。

## 3. 必需判据：八类全部强制，没有自动「不适用」

所有签核范围都必须真实执行并 PASS 以下八类，跳过的阶段不能由其余 PASS 补足：

1. 型号一致性
2. 旧板事实来源
3. 板载晶振
4. 旧板→新板变化
5. 引脚占用与复用
6. 固件适配性
7. 时钟与 CAN 位时序
8. 固件体积

**缺字段不能静默变成「没启用」或「不适用」。** 本版没有「豁免某判据」字段；以后若要引入不适用，
必须给出合同/数据手册依据、批准人和适用范围，且不能由调用者随手写 `null`/删字段触发。当前
`change_types` 缺省是**不可签核**；未知类型、范围扩权字段、与观察事实不符的声明也都是不可签核。

## 4. 覆盖矩阵（按变更类型）

观察到的硬件变化由输入事实推导：旧/新主控归一化后不同 → 换主控；旧/新 `board_pins` 或
`previous_pin` 有变化 → 挪引脚/网络对调；旧/新 HSE 都无歧义且不同 → 换晶振。没有任何硬件变化时
才按「只重编固件」处理。`signoff.change_types` 必须与观察到的集合**完全相等**（多个硬件变化就都列）。
换主控时同时重建固件不需要另列 `firmware_rebuild`，因为该类型专指「只」。

| 变更类型（`signoff.change_types`） | 观察事实 | 该类型额外必需输入 | 必须执行的判据 | 不适用/拒绝条件 |
| --- | --- | --- | --- | --- |
| `mcu_replacement` 换主控 | 旧/新主控（去 TR 后缀）不同 | 旧、新主控及完整原始网表；**新**目标器件证据 `source.verified=true` 与 `memory.capacity_verified=true`；目标 device 与约束型号同一颗；器件 AF/IRQ-DMA/引脚能力证据（由判据读入） | 第 3 节八类全执行且 PASS | 缺旧/新主控、器件不核实、目标与 device 不同、未给新板→不可签核；不退回旧板 |
| `pin_or_net_change` 挪引脚／网络对调 | 旧→新 `board_change` 非空，或 `pins_mapping` 有 `previous_pin≠target_pin` | 旧/新完整 `board_pins`（原始 `.enet` 重导出一致）；`pins_mapping` 非空；每个变化脚有 `target_pin` 或 `previous_pin` 声明且新板 `board_net` 一致；新板来源摘要；固件引脚声明与 AF/重映射证据 | 八类全执行且 PASS（尤其第 4、5、6） | 只声明一部分、网络名写错、缺完整脚表、缺新板来源→不可签核；不靠「其余脚没提」当不适用 |
| `crystal_change` 换晶振 | 旧、新 HSE 都存在且不相等 | 旧板和新板各自无歧义的晶振事实（`crystals` 或 `mcu.hse_hz` 退路）；约束 HSE=新板晶振；固件时钟声明/`clock_source`；PLL/总线/ CAN 重算输入；新板来源 | 八类全执行且 PASS（尤其第 3、6、7） | 旧或新晶振缺失/多颗歧义、约束仍按旧晶振、固件时钟读不到→不可签核；不猜 OSC_IN |
| `firmware_rebuild` 只重编固件 | 未观察硬件变化；旧/新 project 快照的 `enet_sha256` 必须相等 | 同一板级快照的旧、新事实；**完整构建清单**：`sources` 覆盖命令或 `compile_units` 中所有 C/汇编编译单元，含固件配置 `firmware.pins`、linker、ELF、原始源码闭包；规则与门禁版本摘要 | 八类全执行且 PASS；第 4 项对同一快照确认无变化 | 板子其实改了→必须补报硬件变更类型；缺源码闭包/清单只列 ioc+linker→不可签核；不能把合成件当真实快照 |

换主控 + 挪脚等组合：按观察到的并集声明，每一类对应的额外必需输入都要满足。矩阵中的「额外」是叠加在
下面公共要求上的；第八种之外没有「其他，自动 N/A」。**只重编固件**的「同一快照」由原始网表内容摘要
相等验证；旧/新事实的 `mcu/crystals/board_pins` 还必须能从原始 `.enet` 用 `tools/enet_facts.py` 重导出
逐字段相等（`raw_netlist_derivation_mismatch` 会被拒）。

## 5. 公共必需输入与证据链

每次可签核都必须同时具备（缺任一项均不可签核）：

| 输入 | 绑定/检查 | 缺失或变更时 |
| --- | --- | --- |
| 旧、新板事实 | JSON + `_provenance` + `_source.enet`；只接受 `project` 原始链；要求新板 `--new` | 缺新板→`migration_not_established`；缺原始 `.enet`→`raw_netlist_missing` |
| 原始网表派生事实 | 用 `tools/enet_facts.py` 重新读 `.enet`，内容 SHA（剔除 `projectId`）等于 `_provenance.enet_sha256`，重导出的 `mcu/crystals/board_pins` 与输入相等 | 对不上→`raw_netlist_hash_mismatch` / `raw_netlist_derivation_mismatch` |
| 约束合同 + 固定章程 | `signoff.charter_id=constraint-consistency-v1`、`change_types`、`contract_approval`（approver/role/approved_at/reference/evidence_level=self_asserted）；不接受扩权字段 | 缺/扩权/自称外部证明→不可签核 |
| 固件源码、配置、清单、ELF | 构建清单逐字节核 SHA；签核层另查 `sources` 覆盖编译命令或 `compile_units` 的 C/汇编单元，且含 `firmware.pins`、linker、ELF；`build-full.json` 是夹具用的完整闭包 | gate 缺清单 PENDING；清单漏编译单元但 gate 仍 PASS 时，资格层 `source_set_complete` 拒 |
| 器件/手册/引脚证据 | 目标 device `source.verified`、`memory.capacity_verified`、AF/IRQ-DMA/引脚表；时钟/CAN 常数的证据 | 未核实/缺失→相应检查 PENDING 或资格拒 |
| 规则与门禁版本 | `gate-2026.12.22-signoff1`、policy `signoff-policy-1.0.0`、八份规则文件逐文件 SHA-256 与集合 `rules.digest` | 任一字节变→旧包 `rules_changed`、旧记录失效 |
| 证据包与复跑 | 原始网表→事实、全部输入、规则摘要、预期语义结果摘要与复跑命令；当前 checkout 隔离复跑必须同摘要 | 任一 payload 字节/成员变/规则变/复跑不一致→资格失效 |

**证据来源级别是写明的，不是自称越高越好。** 本版可签核只接受旧、新板都是
`project_export_facts`，并且 `_source.enet` 真的能重建派生事实；`synthetic_fixture`（例如 B）、
`kicad_import`（C/D）、`project_derived_modified` 都不是本版的可签核来源。`self_asserted` 的约束合同
批准记录只代表声明，`approval_authenticated=false`。SHA-256 只能防误改，不能证明网表来自真实厂家、
批准人存在或其身份已被认证；自签清单不能冒充外部证明。

## 6. 证据包（`tools/evidence_pack.py`）

- 成员是仓库相对镜像 `payload/<原仓库相对路径>`，不是绝对路径；归档与 `PACK.json` 固定排序、
  固定时间戳，构建确定。
- `PACK.json` 记录：`pack_id`、规则逐文件 SHA/集合摘要、`gate_version`/policy/charter、每个成员的
  SHA/字节/角色、旧/新 `derivation_chain`（含原始 `.enet` 摘录）、`run` 相对路径、复跑命令、预期语义
  结果摘要、资格结论与限制。
- 本案夹具包：`signoff/evidence_packs/epoch20-rev2-fixture.zip`。它包含原始 rev1/rev2 `.enet`
  （`runs/eprj3`）、`old_device/new_board/constraints`、83 个 `manifest.sources`（36 个编译单元及头文件
  闭包）、完整 `build-full.json`、device/引脚/IRQ-DMA/AF 证据、ELF、rev2 patch/compare/来源说明。
- 一键复核：

  ```powershell
  python tools/evidence_pack.py inspect signoff/evidence_packs/epoch20-rev2-fixture.zip
  python tools/evidence_pack.py verify signoff/evidence_packs/epoch20-rev2-fixture.zip --replay
  ```

  `verify` 先逐成员核 SHA、`pack_id`、当前 checkout 规则 SHA；再把 payload 解到隔离临时目录，用该
  checkout 的规则代码重跑 gate + 资格层，比较语义结果摘要（三态、逐阶段、迁移结论、范围、原因码、
  资格字段）。它不需要相信上次报告。修改一个 payload 字节、删/加成员、改 `PACK.json` 不更新 `pack_id`、
  改规则一个字节或复跑不一致都会非零。`--no-replay` 只做结构与规则检查，不能替代复核。

## 7. 资格记录、授权、失效与撤销（P4 是持续机制）

- `tools/signoff_ledger.py issue` 只接受 `signoff/registry.json` 中的 active 授权签字人；
  记录写明 `signer/role`、固定意见与范围、`change_types`、`charter/policy/gate` 版本、规则摘要、
  包 ID/归档 SHA、六类输入摘要、失效条件、`local_attestation.identity_verified=false`。
  这是本地审计记录，不是 PKI 签名，也不替代组织的授权/追责安排。
- **默认仓库名单是空的**：`authorized_signers=[]`、`authorized_revokers=[]`、`ledger.jsonl` 无记录。
  没有任何真实签核，因为本轮没有外部指定、能承担责任的真实授权人。工具不能自行授权。
- `verify --replay` 每次重查：归档 SHA、包完整性、当前规则 SHA、`rules.digest` 与复跑结果；任一不符，
  原 active 记录变为 `invalid`（输入/规则/版本不继承）。撤销记录另标 `revoked`。
- 发现假 PASS 时：`impact --rule-digest <sha>` / `--pack-sha256` / `--input-sha256` 定位受影响记录；
  `revoke-impact --rule-digest ... --by <authorized_revoker> --reason ... --regression <现存测试路径>`
  批量撤销并强制补一个存在的回归路径。单个 `revoke --false-pass` 也要求回归路径。工具只能检查
  路径存在，不能证明测试真覆盖缺陷——这仍是人的责任。

## 8. P3 当前状态与诚实边界

- 已提供 `tools/redteam.py`：预期先冻结在 `signoff/adversarial/expected.json`，再运行；
  正例控制 1 个（合法夹具），作者构造攻击 14 个。最新影子运行记录：
  `signoff/REDTEAM.md` / `.json`，**14/14 攻击被拒、1/1 正例通过、误拒 0**。
- 首次运行 13/14：唯一未符合的是作者把「删新板 `board_pins`」的检查结论预期写成 PENDING，实际 gate
  回退到约束的 `board_pins` 并因网络冲突判 FAIL；安全结论仍是不可签核。首跑原样保留在
  `signoff/REDTEAM.first-run.*`，只校准该非安全观察，不隐去失败。
- **这不是外部盲测**：`human_blind=false`。作者知道实现和这些形状，不能证明没有未知漏判。由不读实现
  的人仅凭本札记构造盲测、先写死预期、记录误拒与人工复审工时，仍待完成；在它完成前只称
  **预检 / 第二双眼睛**，不对外宣称已有真实签字资格或「签字人」。P4 是持续机制，不因一次性代码通过结束。

## 9. 半小时复核清单

一个没参与的人只拿证据包与同规则的干净 checkout，可按顺序回答：

1. `python tools/evidence_pack.py inspect <zip>`：签的是哪段固定意见？范围排除了 PCB/烧录/安全？变更类型？
2. 同一输出：规则/门禁/章程版本与摘要；输入逐项 SHA；原始 `.enet` →事实的派生链；批准人是自述。
3. 看 `签核资格` 与原因码：缺新板/缺批准/清单不全/范围扩权分别是哪条？
4. `python tools/evidence_pack.py verify <zip> --repo <干净checkout> --replay`：包结构、规则 SHA、隔离复跑
   是否一致？不一致是否明确指出哪条代码/字节？
5. 查看 `signoff/registry.json` 与 `ledger.jsonl`：有没有真实授权人/记录？是否 `fixture_only`？
6. 若已有记录：`python tools/signoff_ledger.py verify --ledger ... --replay`；规则或输入改动后为何不再有效？
   发现假 PASS 时用哪条 `impact`/`revoke-impact` 找受影响报告并补回归？

夹具的预期答案是：**检查结论 PASS；夹具可签核但 `fixture_only`；不是真实签核/放行；真实授权名单为空；
外部人工盲测未完成。** 任何人把它读成真实产品签字，都是越界。
