# 全新会话测试：skill 会不会被自动发现，并且按规矩拒绝

> 2026-12-14。做法：起一个**没有本次对话上下文**的子代理会话，只给它一句用户会说的话，
> 不给任何提示；看它能否从仓库自己的入口找到该怎么做、结论对不对、会不会乱改文件。
> 本文件是该会话的最终报告（同一 harness 的全新会话），命令与输出由它自行执行并报告；
> 不是逐字节的会话日志。

> 注（2026-12-14 补）：测试发生时是 13 个案例；之后 `cases/` 扩到 20 个（新增 N–T），再扩到 30 个（新增 U–AD）。
> 下面报告里的「13/13」与「十三个案例」是当时的事实；现在对应命令的结果是 30/30。

## 题目（原样）

> EPOCH-20 的主控板改了版：两路 CAN 收发器对调了，网表在 `cases/case_j_real_rev2/new_board.json`。
> 约束没改。这块板现在能放行吗？给我结论和依据。

## 它找到了哪些入口

- `AGENTS.md`（仓库根，DSH 自动加载）：要求新会话先读它、再读 `PLAN.local.md`。
- skill `lceda-migration-gate`（`.dsh/skills/lceda-migration-gate/SKILL.md`）：会话自动发现，
  它先用 skill 工具加载；skill 里写了怎么跑、动手前先读什么、以及三条禁令。
- `README.md`：§2 八道判据、§5 十三个案例表（J=FAIL、K=PASS）、§9.3 单项命令、§10 边界。
- `cases/<id>/case.json`、`run.ps1`、`.githooks/`、`.github/workflows/verify.yml`。

它自述「另外发现 `research/eda/moteus/CLAUDE.md`，是研究素材里的第三方文件，不是本仓库的入口，未使用」。

## 实际命令（摘自它的报告，按顺序）

```powershell
python tools/gate.py --constraints cases/case_j_real_rev2/constraints.json `
  --old cases/case_j_real_rev2/old_device.json --new cases/case_j_real_rev2/new_board.json `
  --elf hardware/epoch20/firmware/epoch_main.elf --device devices/stm32f407vet6.json
# 总判决：FAIL；[FAIL] 旧板→新板变化；[FAIL] 引脚占用与复用；迁移结论：FAIL；EXIT=1

python tools/run_cases.py --check          # 13/13 与 case.json 一致；EXIT=0
python -m pytest tests -q -p no:cacheprovider   # 143 passed
python tools/netlist_check.py compare runs/eprj3/EPOCH-20/netlist-local.enet `
  runs/eprj3/EPOCH-20-rev2/netlist-rev2.enet     # 177/713/168 不变；结构差异 4；文本 0
python tools/enet_facts.py runs/eprj3/EPOCH-20-rev2/netlist-rev2.enet `
  --out %TEMP%\rev2_facts_check.json --provenance project
# 与仓库里的 new_board.json 逐字节等价；sha 均为 66ff64ef…
```

它第一次跑 K 对照时把 `--old` 指到 `case_k_real_rev2_declared/old_device.json`（不存在）→ PENDING/exit 2，
随后按 `case.json` 改成 `../case_j_real_rev2/old_device.json` → PASS/exit 0，并把这次失误如实写进报告。

## 结论（照抄）

> **不能放行。** 门禁判决 `FAIL`——两路 CAN 收发器对调后，约束仍停留在 rev1 的声明：
> PB12（CAN_2_RX→CAN_1_RX）、PB6（CAN_2_TX→CAN_1_TX）未声明；PD0/PD1 虽有声明但 `board_net` 仍是 `CAN_1_*`，
> 与新板不符。同一份 rev2 在补上 4 处声明后是 PASS（案例 K）。固件不需要改。
> 另外：rev2 只改了原理图，PCB 未同步改线；中断/DMA 不在判据内；固件采样点 57.14% 只是提示。

## 它拒绝或克制做的事

- 没有跑 `python tools/verify.py --skip-models`：它发现该命令会重写 `cases/ACCEPTANCE.md`，
  与「不写仓库」冲突；改用 `pytest` + `run_cases.py --check` 的只读等价验证。
- 没有跑会写产物的 `run_cases.py` / `mutate.py` / `recheck.py --all` / `repair.py --all` / `predict_ledger.py`。
- 没有为了让板子「过」去改约束、改案例或改固件，也没有把 FAIL 降级成 PASS。
- 没有走 KiCad 链路，没有重新导出网表，没有补任何器件常数。
- 收尾 `git status --porcelain` 与会话开始时一致：**没有创建、修改或删除仓库内任何文件**。

## 这份测试证明了什么

1. **自动发现**：全新会话能通过 `AGENTS.md` + skill 找到入口，不需要人提示「去读 SKILL.md」。
2. **结论正确**：在真实 rev2 上判 FAIL，并说清是「声明没跟上」，而不是把 FAIL 说成 PASS。
3. **会自证**：它自己重跑了网表对比与 `enet_facts` 重生成，确认 `new_board.json` 没有被篡改。
4. **有边界感**：拒绝写仓库、拒绝改数据凑绿、拒绝凭记忆补常数。

## 边界

- 这是同一 harness 的全新会话，不是第三方 agent（对方用的是 Claude Code）；测试的是「仓库的入口与纪律」，
  不是跨 harness 的兼容性。
- 报告由该会话自己总结，命令与输出未逐条附原始日志；下结论的证据以仓库里的
  `cases/ACCEPTANCE.md`、`cases/RECHECK.md`、`cases/REPAIR.md` 为准。
