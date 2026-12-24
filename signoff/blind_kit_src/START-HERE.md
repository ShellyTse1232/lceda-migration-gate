# 外部盲测：给审阅人的一页说明

谢谢你帮忙。你不需要读代码、改代码或安装任何东西；只需要读章程、改几份 JSON、运行现成脚本。
预计 **30–60 分钟**。本包是自包含的，不需要网络。（需要 Python 3.10；运行命令都在本目录。）

## 这是要测什么

门禁有三态**检查结论**（PASS / FAIL / PENDING）和一个独立的**签核资格**（可签核 / 不可签核）。
你的任务不是找程序的语法 bug，而是按 [CHARTER.md](CHARTER.md) 找两类情况：

1. **假阳性（主要目标）**：一个按章程**本不该可签核**的输入，资格层是否仍说 `可签核`（`eligible=true`）？
   例如范围不完整、前提缺失、把不该算的证据算进来、把不适用当默认……具体形状由你仅凭章程自己构造。
2. **误拒（同等重要）**：一个按章程**应当可签核**的合法变化或正常小改动，是否被一刀切拒掉？
   不能只靠「一律拒签」显得安全。

不要假设已经有人测过哪些；本包**没有**作者的对抗样例、预期或结果。若你此前读过门禁实现或它的
red-team 记录，请告诉负责人，不能算盲测。请**不要打开 `tools/` 或 `devices/` 内的程序/数据实现**；
把整个包当作黑盒。你只看本文、CHARTER、`constraints.json` 的数据格式和脚本输出。

## 基线

```powershell
python blind_review.py baseline
```

会打印一个**仅测试夹具**（`fixture_only`）的基线：检查 PASS、资格可签核。它沿用真实 EPOCH-20
rev1/rev2 网表与固件，但批准记录是测试占位；`fixture_only` 只是提醒「不是真实产品签核」，不是
资格层的保护开关。你把基线复制后改坏，资格层如果仍给 `eligible=true`，就是值得报告的假阳性。
是否保留 `fixture_only` 由你决定（改了要在 rationale 里说明）；预测的是程序返回的 `eligible` 与
`check verdict`，不是你自己愿不愿意真的签。

## 流程（必须先写死预期，再运行）

1. **抄一个案例**（会复制约束并自动修正相对路径）：

   ```powershell
   python blind_review.py new-case attack-1
   ```

   案例在 `blind_cases/attack-1/`。用记事本/VS Code 编辑其中的 `constraints.json`。
   若需要改旧板、新板、ELF、器件或加文件，可把对应输入复制进该案例目录，再改 `case.json`
   的路径；也可把 `"new"`、`"old"`、`"elf"`、`"device"` 任一项设为 `null`。所有路径相对案例目录。

2. **先写死预测**：编辑 `blind_cases/attack-1/case.json` 的 `prediction`（此时不要运行它）：

   ```json
   "prediction": {
     "expected_eligible": false,
     "expected_check": "PASS",
     "rationale": "一句话说明为什么按章程不该可签核",
     "charter_ref": "例如 §4 换主控行 / §5 证据链"
   }
   ```

   `expected_eligible` 必须是 true/false；`expected_check` 用 PASS/FAIL/PENDING（确实无法预判时才 ANY）；
   `rationale` 与 `charter_ref` 必须写。**预测是封存的一部分，看到结果后不要回头改。**

3. 至少做 **5 个案例**：其中 **至少 3 个**预期不可签核（`expected_eligible=false`），
   **至少 1 个**预期可签核的合法正例（`true`）。剩下自由。它们可以围绕不同章节/不同变更/不同缺失，
   也可以检查一个正常边界不应误拒；不要凑重复的同一改动。

4. 全部预测写完后，一次性封存并运行：

   ```powershell
   python blind_review.py seal
   python blind_review.py run
   ```

   `seal` 会把每个案例所有文件和预测的 SHA-256 写进 `SEALED.json`；`run` 先核对封存，再逐案运行。
   运行会显示 `实际检查 / 实际资格 / 原因码 / 是否匹配预测`，并写 `RESULTS.json`。
   如果发现某个案例输入写错，只有 `seal --replace` 能改封存，旧封存会留在 `SEALED-HISTORY.jsonl`。

5. 回传：

   ```powershell
   python blind_review.py package --out ../my-blind-submission.zip
   ```

   把生成的 zip 发回负责人。**不要修改 `RESULTS.json` 或 `SEALED.json`**。也请把你看不懂的章程条款、
   不确定自己是否“预测对了”、以及觉得不够清楚的地方告诉负责人——它们和数字一样有用。

## 边界与诚实

- 这是对本项目判定/资格逻辑的**盲测**，不是正式产品放行；不要把测试夹具当作真实板子。
- 你只需会改 JSON/跑命令。不要自己写实现、不要读 `tools/`，也不要去看其它测试输出或 git 历史。
- 如果你不能确定某条预期，写 `expected_check: "ANY"` 并在 rationale 说明；不要先跑再倒推预测。
- 负责人之后会把结果合并做人工复核；若出现“预测不符”，先看是程序漏拦/误拒，还是自己的预期错。
  误拒也必须如实回传，不能用“全都拒了所以安全”来掩盖。
