# 签核资格夹具：EPOCH-20 rev2（仅机制验证）

这不是一张真正获批投产的板子，也不是一份真实签核记录。它只复用仓库已有的
EPOCH-20 rev1/rev2 真实网表和固件，用来证明「带新板、完整范围的项目事实可以通过
独立签核资格层」。

- 事实：`cases/case_j_real_rev2/old_device.json`、`new_board.json`（原始 `.enet`
  在工作区 `runs/eprj3/`，证据包会把它和派生事实一起带走）。
- 来源级别：`project`，原始 `.enet` 可重新导出的事实必须与输入的 `mcu`/`crystals`/
  `board_pins` 逐字段相等。
- 变更类型：`pin_or_net_change`。约束与固件：沿用案例 K 的四条 rev2 声明、EPOCH
  固件源码闭包与 ELF；`build-full.json` 在同一份 ELF 的构建记录上补齐了 36 个编译
  单元和头文件闭包，原 `build.json` 未被改写。
- `constraints.signoff.contract_approval` 故意写的是
  `TEST FIXTURE — 未获真实授权`，`evidence_level=self_asserted`，`fixture_only=true`。
  签核层会显示「可签核」但带夹具警告，不能拿它做最终放行依据。
- 真实签核还需要外部指定的约束合同批准人、授权签字人，以及完成独立盲测；这些不是
  代码能伪造的。

## 命令

```powershell
python tools/gate.py `
  --constraints signoff/fixtures/epoch20_rev2/constraints.json `
  --old cases/case_j_real_rev2/old_device.json `
  --new cases/case_j_real_rev2/new_board.json `
  --elf hardware/epoch20/firmware/epoch_main.elf `
  --device devices/stm32f407vet6.json `
  --signoff --brief
```

退出码 0 只表示夹具「可签核」；它是测试夹具，不产生真实签核。
`python tools/evidence_pack.py inspect <包>` 可在不读实现的情况下看到签了什么、
没签什么、缺哪条、哪版规则和能否独立复跑。
