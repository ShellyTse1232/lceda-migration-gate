# 外部盲测执行包（给项目负责人）

这份文件是**给你看的**，不用发给审阅人；要发出去的只有
[`external-blind-v1.zip`](</D:/EDA/lceda-migration-gate/signoff/blind_kit/external-blind-v1.zip>)。

- 归档 SHA-256：`41409c11282bf42583f2d458bc27719761821707749f50019adab37f9f3abca1`
- 大小：850,869 字节，121 个文件；`python tools/blind_kit.py verify` 通过。
- 包内有 `START-HERE.md`、`CHARTER.md`、`blind_review.py`，以及一个可跑的 `fixture_only` 基线、
  EPOCH-20 rev1/rev2 原始 `.enet`/事实/源码闭包/ELF、gate/signoff 的离线 runtime 和必需器件数据。
- **不含**作者的 red-team 样例、预期、结果或实现解释（`CHARTER.md` 已去掉第 8 节自测结果）。
  包内仍有 runtime 源码是为了离线能跑；请只让审阅人读 `START-HERE.md` 与 `CHARTER.md`，不打开 `tools/`。

## 你只需要做的三件事

1. **找一位此前没读过本门禁实现、没看过 red-team 记录的人**（同学、同事、朋友都行）。
   不要求会写正式测试；会用记事本改 JSON、会运行 Python 命令即可。不要把整个项目仓库给他，只发 zip。
2. **把下面这段转发给他**（可原样复制）：

   > 请你帮我做一个外部盲测。不要读 zip 里的 `tools/` 源码，也不要搜项目其他资料；只看包里的
   > `START-HERE.md` 和 `CHARTER.md`，把我当成完全不懂实现的人。请用 30–60 分钟构造至少 5 个案例
   > （至少 3 个你认为按章程不该可签核的，至少 1 个应该仍然可签核的正常正例），**先写死预期**再
   > `python blind_review.py seal`，然后 `run`，最后 `package --out ../my-blind-submission.zip`。
   > 把得到的 `my-blind-submission.zip` 原样回传；若有你拿不准或看不大懂的地方也一并说。
   > 解压到新目录后全部命令都在该目录执行（需要 Python 3.10，不需要联网/安装额外包）。

3. **收到回传 zip 后**，放进本机一个目录，运行：

   ```powershell
   python tools/blind_kit.py verify-submission <回传.zip>
   ```

   机械校验通过只说明：案例数/先封存后运行/回传未被改、逐案独立复跑结果一致。**它不证明对方没读过
   实现，也不能替代人工看案例质量**——那要你自己确认（或把回传文件交给我帮你做下一步整理）。

## 回传应该包含什么

`blind_review.py package` 只放：

- `SUBMISSION.json`：包版本、规则摘要、`SEALED.json`/`RESULTS.json` 的 SHA；
- `SEALED.json`：每个案例输入/预测的 SHA-256 与封存时间；
- `RESULTS.json`：实际检查/资格/原因码、是否匹配预测、误拒/漏拦汇总；
- `blind_cases/<id>/`：他改的 `constraints.json`、`case.json`（预测量）和可选的输入副本。

若对方改过预测后重新封存，包会更 `SEALED.json`（而历史留在 kit 目录的 `SEALED-HISTORY.jsonl`；
如果只发 submission zip，替换历史不在包内——因此建议**第一次封存后就不要改**；若改过请让他在消息里说）。

## 怎么判读（等回传后再做）

- 预测“不可签核”但实际 `eligible=true`：优先人工复核是否是真漏判；若是，补成回归案例，必要时按
  `tools/signoff_ledger.py revoke-impact` 撤销受影响签核（目前真实台账为空，无真实记录可撤）。
- 预测“可签核”但实际 `eligible=false`：这是误拒，也要记录原因/章程条款；不能靠一律拒签显得安全。
- 预测“可签核”且实际也可签核：这是正例控制，防止只测“拒绝”而漏掉可用性。
- 预测不符也可能只是审阅人预期错：要把他的 rationale 与章程对照，不能先把责任推给他或改预期。
- **不要把这一步的结果说成已有签字资格。** 外部盲测完成后还要人工复核；真实组织授权/签字仍空。

## 重建

```powershell
python tools/blind_kit.py build
python tools/blind_kit.py verify
```

`build` 会重新取当前 `tools/` 的规则、当前 `docs/SIGNOFF-CHARTER.md`（去第 8 节）和基线夹具；
若之后改动 gate/signoff/章程，请重跑并更新上面的归档 SHA。当前包是按 `6fa30e8` 规则构建的。
