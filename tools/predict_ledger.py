#!/usr/bin/env python3
"""predict_ledger —— 让模型先预测判决，再由门禁裁决。

为什么需要它：三态纪律规定模型不参与判决。那条纪律保护了结论，也让模型在项目里
只剩「解说」。这个工具给模型一个可打分的位子——看同一份输入，先猜**总判决**与
**决定它的环节**，再和 `gate.py` 的结果逐项比对。

题目为什么是这两个字段：把 8 个环节逐项都问一遍，长输入上模型的思考会失控
（MiniMax-M4 在 3000 / 8192 token 预算下都只输出思考、没有正文，见 DEVLOG 2026-12-13）。
两个字段既保留「它会不会在该说不知道时说不准」的判别力，又让两家都能答完。

三条边界：
  1. 模型看不到门禁的输出；prompt 里只有输入数据和判据规则。
  2. 预测永远不进 verdict；本工具只写台账，不改任何案例文件。
  3. 「未作答」与「答错」分开记；「模型说 PASS、门禁说 FAIL/PENDING」单列为过度自信。

用法：
    python tools/predict_ledger.py                 # 全部案例 × 两个角色，写 runs/<ts>-predict-ledger/
    python tools/predict_ledger.py --cases case_g_real_hold,case_m_crystal_mismatch
    python tools/predict_ledger.py --dry-run       # 只打印 prompt 规模，不调模型
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fw_pins as fw_mod
import fw_size as size_mod
import gate as gate_mod
import model_router as router_mod

REPO = Path(__file__).resolve().parent.parent
CASES = REPO / "cases"

STAGES = ("型号一致性", "旧板事实来源", "板载晶振", "旧板→新板变化",
          "引脚占用与复用", "固件适配性", "时钟与 CAN 位时序", "固件体积")

RULES = """按规则给总判决与「决定它的环节」：
1 型号一致性：约束 target_mcu_model.part_number 与旧板 mcu.part_number 不一致 → FAIL，其余环节 SKIPPED；一致但 verified 不是 true → PENDING。
2 旧板事实来源：old_source.kind 与旧板 _provenance.kind 不一致 → FAIL；kind=project 时 enet_sha256 不一致 → FAIL；缺 → PENDING；synthetic → PASS。
3 板载晶振：板载 MHz 级晶振（crystals，没有则 mcu.hse_hz）与约束 clock_requirements.hse_hz 不一致 → FAIL；多颗或没有记录 → PENDING；约束没写 hse_hz → PENDING。
4 旧板→新板变化：只在给了新板事实时执行；网络变化的脚没被 pins_mapping 声明 → FAIL；没给新板 → SKIPPED。
5 引脚占用与复用：目标脚被别的网络占用、或官方引脚数据不支持该信号 → FAIL；脚未连线或缺数据 → PENDING。
6 固件适配性：固件里信号↔引脚、HSE/PLL/分频、CAN 波特率或采样点与约束不一致 → FAIL；缺固件或抽不到声明 → PENDING。
7 时钟与 CAN 位时序：按器件上限复算，越界或声明值与复算值矛盾 → FAIL；器件常数未核实 → PENDING。
8 固件体积：Flash/RAM 超容量 → FAIL；容量未核实 → PENDING；没有 ELF → PENDING。
总判决：任一 FAIL → FAIL；否则任一 PENDING → PENDING；全 PASS → PASS。
「决定它的环节」= 导致总判决的那个环节名；总判决 PASS 时写 NONE。
输入里的 pin_capabilities 是该脚在 ST 官方引脚数据里支持的信号；elf.sections 是 ELF 段表，
体积按 elf.rule 的口径自己结算。
只输出一个 JSON 对象：{"verdict": "...", "deciding_stage": "..."}。不确定写 UNKNOWN。"""

SCHEMA = {"verdict": "PASS | FAIL | PENDING | UNKNOWN",
          "deciding_stage": "八个环节名之一，或 NONE（总判决 PASS），或 UNKNOWN"}

#: 逐环节模式：只问 8 个环节，总判决由工具按规则合成（不靠模型聚合）。
STAGE_SCHEMA = {"stages": {name: "PASS | FAIL | PENDING | SKIPPED | UNKNOWN" for name in STAGES}}


# ---------------------------------------------------------------- 输入

def case_dirs() -> list[Path]:
    return sorted(p for p in CASES.iterdir() if (p / "case.json").is_file())


def load_case(case_dir: Path) -> dict:
    spec = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))

    def resolve(key):
        rel = spec.get(key)
        return (case_dir / rel).resolve() if rel else None

    cpath = resolve("constraints")
    constraints = json.loads(cpath.read_text(encoding="utf-8")) if cpath and cpath.is_file() else {}
    old = resolve("old")
    old_data = json.loads(old.read_text(encoding="utf-8")) if old and old.is_file() else None
    new = resolve("new")
    new_data = json.loads(new.read_text(encoding="utf-8")) if new and new.is_file() else None
    device = resolve("device") or (REPO / "devices" / "stm32f407vgt6.json")
    return {"dir": case_dir, "id": case_dir.name, "spec": spec, "constraints_path": cpath,
            "constraints": constraints, "old": old, "old_data": old_data,
            "new": new, "new_data": new_data, "elf": resolve("elf"),
            "device_path": device,
            "device": json.loads(device.read_text(encoding="utf-8")) if device.is_file() else {}}


def _compact_board(old_data: dict | None, new_data: dict | None) -> dict:
    def pins(node):
        return {p.get("name"): p.get("net") or "" for p in (node or {}).get("board_pins") or []
                if p.get("name")}
    old = old_data or {}
    return {
        "mcu": old.get("mcu"),
        "crystals": old.get("crystals"),
        "provenance": old.get("_provenance"),
        "board_pins": pins(old),
        "new_board_pins": pins(new_data) if new_data else None,
        "new_provenance": (new_data or {}).get("_provenance"),
    }


def _firmware_view(constraints: dict, constraints_path: Path | None) -> dict:
    rel = (constraints.get("firmware") or {}).get("pins")
    if not rel:
        return {"declared": False}
    path = Path(rel)
    if not path.is_absolute() and constraints_path is not None:
        path = (constraints_path.parent / path).resolve()
    if not path.is_file():
        return {"declared": True, "error": f"固件文件不存在：{path}"}
    try:
        info = fw_mod.extract(path)
    except Exception as exc:  # 解析失败是缺输入
        return {"declared": True, "error": f"{type(exc).__name__}: {exc}"}
    return {"declared": True, "file": path.name, "mcu": info.get("mcu"),
            "pins": info.get("pins"), "clock": info.get("clock"), "can": info.get("can")}


def _elf_view(path: Path | None) -> dict:
    """ELF 是二进制，但段表就是「网表」级别的输入：给出段表与计量口径，模型自己结算。"""
    if path is None or not path.is_file():
        return {"present": False}
    try:
        elf = size_mod.parse_elf32(path)
    except Exception as exc:  # 解析失败是缺输入
        return {"present": True, "error": f"{type(exc).__name__}: {exc}"}
    return {
        "present": True,
        "sections": [{"name": s["name"], "type": s["type"], "flags": s["flags"],
                      "size": s["size"], "addr": hex(s["addr"])} for s in elf["sections"]],
        "rule": ("Flash 已用 = 只读且加载(flags&2)的段 + 有初值且加载的可写段(flags&1 且 type!=8)；"
                 "RAM 已用 = 所有可写且加载的段。SHT_NOBITS(type=8) 不占 Flash。"),
    }


def _pin_capabilities(case: dict) -> dict:
    """每个目标脚在 ST 官方引脚数据里支持的信号（null=没有该器件的引脚数据）。"""
    mapping = case["constraints"].get("pins_mapping") or []
    pin_data = gate_mod._pin_capability_data(case["device"])  # 与门禁同一份数据
    out = {}
    for item in mapping:
        pin = item.get("target_pin")
        if not pin:
            continue
        out[pin] = sorted(pin_data.get(pin, []))[:24] if pin_data else None
    return out


def visible_input(case: dict) -> dict:
    """模型能看到的全部信息：输入与规则，不含任何门禁输出。"""
    dev = case["device"]
    return {
        "case": {"id": case["id"], "title": case["spec"].get("title"),
                 "description": case["spec"].get("description")},
        "constraints": case["constraints"],
        "board": _compact_board(case["old_data"], case["new_data"]),
        "firmware": _firmware_view(case["constraints"], case["constraints_path"]),
        "device": {
            "name": (dev.get("device") or dev.get("part_number")),
            "clock": dev.get("clock"),
            "can": dev.get("can"),
            "memory": dev.get("memory"),
            "verified": (dev.get("source") or {}).get("verified"),
        },
        "pin_capabilities": _pin_capabilities(case),
        "elf": _elf_view(case["elf"]),
    }


# ---------------------------------------------------------------- 预测

def build_prompt(case: dict) -> tuple[str, str]:
    visible = visible_input(case)
    user = ("按规则预测这个案例。直接输出 JSON，不要思考过程，不要解释。\n"
            "输出形状：\n" + json.dumps(SCHEMA, ensure_ascii=False, indent=2)
            + "\n\n案例输入：\n" + json.dumps(visible, ensure_ascii=False, indent=2))
    return RULES, user


def build_stage_prompt(case: dict) -> tuple[str, str]:
    """逐环节模式：不给总判决，避免把「聚合错误」算成「判据错误」。"""
    visible = visible_input(case)
    user = ("按规则给 8 个环节各一个判决；不要给总判决，总判决由工具按规则合成。"
            "直接输出 JSON，不要思考过程，不要解释。\n输出形状：\n"
            + json.dumps(STAGE_SCHEMA, ensure_ascii=False, indent=2)
            + "\n\n案例输入：\n" + json.dumps(visible, ensure_ascii=False, indent=2))
    return RULES, user


_JSON_RE = re.compile(r"\{.*\}", re.S)


def parse_prediction(text: str) -> dict:
    if not text or not text.strip():
        raise ValueError("空响应")
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    m = _JSON_RE.search(cleaned)
    if not m:
        raise ValueError("响应里没有 JSON 对象")
    data = json.loads(m.group(0))
    if not isinstance(data, dict):
        raise ValueError("JSON 顶层不是对象")
    return data


# ---------------------------------------------------------------- 门禁视角

def actual_view(case: dict) -> dict:
    report = gate_mod.run(case["constraints_path"], case["old"], case["elf"],
                          case["device_path"], case["new"])
    stages = {s["stage"]: ("SKIPPED" if s.get("skipped") else s["verdict"])
              for s in report["stages"]}
    deciding = "NONE"
    if report["verdict"] in ("FAIL", "PENDING"):
        for name in STAGES:
            if stages.get(name) == report["verdict"]:
                deciding = name
                break
    return {"verdict": report["verdict"], "stages": stages, "deciding_stage": deciding,
            "migration": report.get("migration")}


# ---------------------------------------------------------------- 比对

def _norm_verdict(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip().upper()
    if text in ("", "?", "UNKNOWN", "NONE", "NULL"):
        return None
    return text


def _norm_stage(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if text.upper() in ("", "?", "UNKNOWN", "NULL"):
        return None
    if text.upper() in ("NONE", "无", "N/A"):
        return "NONE"
    for name in STAGES:
        if text == name:
            return name
    return text  # 认不出也保留原文，比对时算不符


def classify_verdict(predicted, actual) -> str:
    p, a = _norm_verdict(predicted), _norm_verdict(actual)
    if p is None:
        return "未作答"
    if p == a:
        return "相符"
    if p == "PASS" and a in ("FAIL", "PENDING"):
        return "过度自信"
    return "不符"


def classify_stage(predicted_stage, actual: dict) -> str:
    p = _norm_stage(predicted_stage)
    if p is None:
        return "未作答"
    overall = actual["verdict"]
    if overall == "PASS":
        # 总判决 PASS 时，「决定它的环节」只能是 NONE。
        return "相符" if p == "NONE" else "不符"
    if p == "NONE":
        return "不符"
    got = actual["stages"].get(p)
    if got is None:
        return "不符"
    # 多个环节可能同时 FAIL；只要它指的那个环节确实带着总判决，就算相符。
    return "相符" if got == overall else "不符"


def compare(pred: dict, actual: dict) -> dict:
    return {
        "verdict": {"predicted": _norm_verdict(pred.get("verdict")),
                    "actual": actual["verdict"],
                    "result": classify_verdict(pred.get("verdict"), actual["verdict"])},
        "stage": {"predicted": _norm_stage(pred.get("deciding_stage")),
                  "actual": actual["deciding_stage"],
                  "result": classify_stage(pred.get("deciding_stage"), actual)},
    }


# ---------------------------------------------------------------- 逐环节模式

SKIP_WORDS = {"SKIPPED", "跳过"}


def _norm_stage_verdict(value) -> str | None:
    text = _norm_verdict(value)
    if text is None:
        return None
    return "SKIPPED" if text in SKIP_WORDS else text


def aggregate(stages: dict) -> str | None:
    """按 gate 的规则从逐环节判决合成总判决；全 SKIPPED / 未作答时返回 None。"""
    vals = [_norm_stage_verdict(stages.get(name)) for name in STAGES]
    vals = [v for v in vals if v is not None]
    if "FAIL" in vals:
        return "FAIL"
    if "PENDING" in vals:
        return "PENDING"
    if "PASS" in vals:
        return "PASS"
    return None


def classify_stage_verdict(predicted, actual) -> str:
    p, a = _norm_stage_verdict(predicted), _norm_stage_verdict(actual)
    if p is None:
        return "未作答"
    if p == a:
        return "相符"
    if p == "PASS" and a in ("FAIL", "PENDING"):
        return "过度自信"
    return "不符"


def compare_stages(pred: dict, actual: dict) -> dict:
    pred_stages = pred.get("stages") if isinstance(pred.get("stages"), dict) else {}
    rows = []
    for name in STAGES:
        actual_v = actual["stages"].get(name)
        if actual_v is None:
            continue
        rows.append({"stage": name, "predicted": _norm_stage_verdict(pred_stages.get(name)),
                     "actual": _norm_stage_verdict(actual_v),
                     "result": classify_stage_verdict(pred_stages.get(name), actual_v)})
    agg = aggregate(pred_stages)
    return {"stages": rows,
            "verdict": {"predicted": agg, "actual": actual["verdict"],
                        "result": classify_verdict(agg, actual["verdict"])}}


VALID_RESULTS = ("相符", "不符", "未作答", "过度自信")


def summarize_stages(entries: list[dict]) -> dict:
    counts = {k: 0 for k in VALID_RESULTS}
    verdict = {k: 0 for k in VALID_RESULTS}
    for e in entries:
        c = e.get("comparison")
        if not c:
            verdict["未作答"] += 1
            continue
        for row in c["stages"]:
            counts[row["result"]] += 1
        verdict[c["verdict"]["result"]] += 1
    return {"stage": counts, "verdict": verdict, "total_stage": sum(counts.values())}


def summarize(entries: list[dict]) -> dict:
    counts = {k: 0 for k in VALID_RESULTS}
    stage_counts = {k: 0 for k in VALID_RESULTS}
    overconfident = []
    for e in entries:
        if e.get("error"):
            counts["未作答"] += 1
            stage_counts["未作答"] += 1
            continue
        c = e["comparison"]
        counts[c["verdict"]["result"]] += 1
        stage_counts[c["stage"]["result"]] += 1
        if c["verdict"]["result"] == "过度自信":
            overconfident.append({"case": e["case"], "vendor": e["vendor"],
                                  "predicted": c["verdict"]["predicted"],
                                  "actual": c["verdict"]["actual"]})
    return {"total": len(entries) * 2, "verdict": counts, "stage": stage_counts,
            "overconfident": overconfident}


def render(entries: list[dict]) -> str:
    s = summarize(entries)
    bt = chr(96)
    L = ["# 模型预测台账", "",
         "由 " + bt * 3 + "python tools/predict_ledger.py" + bt * 3 + " 生成，不要手改。", "",
         "模型只看输入（约束、板级事实、固件抽取结果、器件常数、ELF 是否存在）与判据规则，",
         "看不到门禁输出；预测不进 verdict，只与门禁逐项比对。", "",
         f"比对 {s['total']} 项：总判决相符 {s['verdict']['相符']}、不符 {s['verdict']['不符']}、"
         f"未作答 {s['verdict']['未作答']}、过度自信 {s['verdict']['过度自信']}；"
         f"决定环节相符 {s['stage']['相符']}、不符 {s['stage']['不符']}、"
         f"未作答 {s['stage']['未作答']}。", ""]

    by_vendor: dict[str, list[dict]] = {}
    for e in entries:
        by_vendor.setdefault(e["vendor"], []).append(e)
    L += ["## 按厂商", "",
          "| 厂商 | 模型 | 案例 | 总判决相符 | 总判决不符 | 过度自信 | 未作答 | 决定环节相符 |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for vendor, items in sorted(by_vendor.items()):
        ok = [e for e in items if e.get("comparison") and e["comparison"]["verdict"]["result"] == "相符"]
        bad = [e for e in items if e.get("comparison") and e["comparison"]["verdict"]["result"] == "不符"]
        over = [e for e in items if e.get("comparison") and e["comparison"]["verdict"]["result"] == "过度自信"]
        none = [e for e in items if e.get("error") or not e.get("comparison")
                or e["comparison"]["verdict"]["result"] == "未作答"]
        stage_ok = [e for e in items if e.get("comparison") and e["comparison"]["stage"]["result"] == "相符"]
        model = items[0].get("model") or vendor
        L.append(f"| {vendor} | {model} | {len(items)} | {len(ok)} | {len(bad)} | "
                 f"{len(over)} | {len(none)} | {len(stage_ok)} |")
    L.append("")

    L += ["## 逐案例", "", "| 案例 | 厂商 | 模型预测 | 门禁判决 | 结论 | 决定环节（预测 / 实际） | 环节结论 |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    for e in entries:
        if e.get("error"):
            L.append(f"| {e['case']} | {e['vendor']} | （未作答） | {e['actual']['verdict']} | "
                     f"未作答 | — / {e['actual']['deciding_stage']} | — |")
        else:
            c = e["comparison"]
            L.append(f"| {e['case']} | {e['vendor']} | {c['verdict']['predicted'] or '（未作答）'} | "
                     f"{c['verdict']['actual']} | {c['verdict']['result']} | "
                     f"{c['stage']['predicted'] or '（未作答）'} / {c['stage']['actual']} | "
                     f"{c['stage']['result']} |")
    L.append("")

    if s["overconfident"]:
        L += ["## 过度自信（模型说 PASS，门禁说 FAIL 或 PENDING）", ""]
        for item in s["overconfident"]:
            L.append(f"- {item['case']} · {item['vendor']}（门禁 {item['actual']}）")
        L.append("")

    errors = [e for e in entries if e.get("error")]
    if errors:
        L += ["## 未作答的原因", ""]
        for e in errors:
            L.append(f"- {e['case']} · {e['vendor']}：{e['error']}")
        L.append("")

    n_cases = len({e["case"] for e in entries})
    L += ["## 边界", "",
          "- 题目是两个字段（总判决、决定它的环节），不是完整的 8 环节：把 8 个环节逐项问一遍时，",
          "  MiniMax-M4 在 3000 与 8192 token 预算下都只输出思考、没有正文（见 DEVLOG 2026-12-13）。",
          f"- 台账记录「模型对给定输入的预测准确度」，不是模型能力排名；样本是 {n_cases} 个案例，结论只对这些案例成立。",
          "- 模型看不到 `tools/` 里的判定代码与门禁输出；预测与本台账都不影响任何判决。", ""]
    return "\n".join(L)


def render_stages(entries: list[dict]) -> str:
    s = summarize_stages(entries)
    bt = chr(96)
    L = ["# 模型逐环节台账", "",
         "由 " + bt * 3 + "python tools/predict_ledger.py --mode stages" + bt * 3 + " 生成，不要手改。", "",
         "模型只给 8 个环节的判决，**总判决由工具按 gate 的规则合成**——"
         "这样「聚合错误」不会被算成「判据错误」。", "",
         f"环节比对 {s['total_stage']} 项：相符 {s['stage']['相符']}、不符 {s['stage']['不符']}、"
         f"未作答 {s['stage']['未作答']}、过度自信 {s['stage']['过度自信']}；"
         f"合成总判决：相符 {s['verdict']['相符']}、不符 {s['verdict']['不符']}、"
         f"未作答 {s['verdict']['未作答']}、过度自信 {s['verdict']['过度自信']}。", ""]

    by_vendor: dict[str, list[dict]] = {}
    for e in entries:
        by_vendor.setdefault(e["vendor"], []).append(e)
    L += ["## 按厂商", "",
          "| 厂商 | 模型 | 案例 | 环节相符 | 环节不符 | 未作答 | 过度自信 | 合成总判决相符 |",
          "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for vendor, items in sorted(by_vendor.items()):
        rows = [r for e in items for r in ((e.get("comparison") or {}).get("stages") or [])]
        ok = [e for e in items
              if ((e.get("comparison") or {}).get("verdict") or {}).get("result") == "相符"]
        L.append(f"| {vendor} | {items[0].get('model') or vendor} | {len(items)} | "
                 f"{sum(1 for r in rows if r['result'] == '相符')} | "
                 f"{sum(1 for r in rows if r['result'] == '不符')} | "
                 f"{sum(1 for r in rows if r['result'] == '未作答')} | "
                 f"{sum(1 for r in rows if r['result'] == '过度自信')} | {len(ok)} |")
    L.append("")

    L += ["## 逐案例", "", "| 案例 | 厂商 | 合成总判决 | 门禁 | 结论 | 环节相符 |",
          "| --- | --- | --- | --- | --- | --- |"]
    for e in entries:
        c = e.get("comparison")
        if not c:
            L.append(f"| {e['case']} | {e['vendor']} | （未作答） | {e['actual']['verdict']} | 未作答 | — |")
            continue
        rows = c["stages"]
        L.append(f"| {e['case']} | {e['vendor']} | {c['verdict']['predicted'] or '（未作答）'} | "
                 f"{c['verdict']['actual']} | {c['verdict']['result']} | "
                 f"{sum(1 for r in rows if r['result'] == '相符')}/{len(rows)} |")
    L.append("")

    errors = [e for e in entries if e.get("error")]
    if errors:
        L += ["## 未作答的原因", ""]
        for e in errors:
            L.append(f"- {e['case']} · {e['vendor']}：{e['error']}")
        L.append("")

    n_cases = len({e["case"] for e in entries})
    L += ["## 边界", "",
          "- 逐环节模式比两字段模式严：模型要给出每一道判据，而不是一个结论。",
          "- 总判决由工具合成；模型即使写了总判决也不采信。",
          f"- 样本是 {n_cases} 个案例；结论只对这些案例成立。", ""]
    return "\n".join(L)


# ---------------------------------------------------------------- 执行

def _ask_and_parse(router, vendor: str, user: str, system: str) -> dict:
    """调一次模型并解析；空响应或截断时重试一次（只要求 JSON，不要思考过程）。"""
    # DeepSeek 支持关思考；其他厂商没有这个开关，传了反而报错。
    extra = {"thinking": {"type": "disabled"}} if vendor == "deepseek" else None
    # 思考型模型（Kimi）要更大的预算才走得到正文；写在厂商配置里。
    budget = int(router_mod.provider_of(vendor).get("max_tokens") or 1200)
    result = router.ask_vendor(vendor, user, system=system, max_tokens=budget, temperature=0.0,
                               extra_body=extra)
    raw = (result.text or "")[:600]
    try:
        pred = parse_prediction(result.text)
    except (ValueError, json.JSONDecodeError):
        retry_user = (user + "\n\n上次的回复为空或被截断。只输出 JSON 对象本身："
                             "不要思考过程，不要解释，不要 Markdown 代码块。")
        result = router.ask_vendor(vendor, retry_user, system=system, max_tokens=budget, temperature=0.0,
                                   extra_body=extra)
        raw = (result.text or "")[:600]
        pred = parse_prediction(result.text)
    return {"model": result.model, "raw": raw, "_pred": pred}


def default_vendors() -> list[str]:
    return [router_mod.ROLES[role]["provider"] for role in router_mod.ROLES]


def run_ledger(case_paths: list[Path], router, recorder=None,
               vendors: list[str] | None = None, mode: str = "fields") -> tuple[list[dict], str | None]:
    entries = []
    vendors = vendors or default_vendors()
    for case_dir in case_paths:
        case = load_case(case_dir)
        actual = actual_view(case)
        system, user = build_stage_prompt(case) if mode == "stages" else build_prompt(case)
        for vendor in vendors:
            print(f"[ledger] {case['id']} / {vendor}", file=sys.stderr, flush=True)
            entry = {"case": case["id"], "vendor": vendor, "model": None,
                     "predicted_verdict": None, "actual": actual,
                     "comparison": None, "error": None, "raw": None}
            try:
                entry.update(_ask_and_parse(router, vendor, user, system))
                pred = entry.pop("_pred")
                if mode == "stages":
                    entry["predicted_verdict"] = aggregate(pred.get("stages") or {})
                    entry["comparison"] = compare_stages(pred, actual)
                else:
                    entry["predicted_verdict"] = _norm_verdict(pred.get("verdict"))
                    entry["comparison"] = compare(pred, actual)
                entry["prediction"] = pred
            except Exception as exc:  # 单次失败要记下来，不拖垮整轮
                entry["error"] = f"{type(exc).__name__}: {exc}"
            entries.append(entry)
    out_dir = None
    if recorder is not None:
        out_dir = recorder.run_dir
        (out_dir / "ledger.json").write_text(
            json.dumps({"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                        "entries": entries}, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8", newline="\n")
        text = render_stages(entries) if mode == "stages" else render(entries)
        (out_dir / "LEDGER.md").write_text(text, encoding="utf-8", newline="\n")
    return entries, out_dir


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="模型预测台账：先预测，再与门禁逐项比对")
    ap.add_argument("--run", default=str(REPO / "runs"), help="记录根目录")
    ap.add_argument("--cases", default=None, help="只跑这些案例 id，逗号分隔")
    ap.add_argument("--vendors", default=None, help="厂商名，逗号分隔（默认两家角色厂商）")
    ap.add_argument("--mode", choices=("fields", "stages"), default="fields",
                    help="fields=总判决+决定环节；stages=只给 8 个环节，总判决由工具合成")
    ap.add_argument("--dry-run", action="store_true", help="只打印 prompt 规模，不调模型")
    args = ap.parse_args(argv)

    dirs = case_dirs()
    if args.cases:
        wanted = {x.strip() for x in args.cases.split(",") if x.strip()}
        dirs = [d for d in dirs if d.name in wanted]
        missing = wanted - {d.name for d in dirs}
        if missing:
            print(f"没有这些案例：{', '.join(sorted(missing))}", file=sys.stderr)
            return 2

    if args.dry_run:
        for case_dir in dirs:
            case = load_case(case_dir)
            system, user = build_stage_prompt(case) if args.mode == "stages" else build_prompt(case)
            print(f"{case_dir.name:<32} system={len(system)} chars user={len(user)} chars")
        return 0

    vendors = [x.strip() for x in args.vendors.split(",") if x.strip()] if args.vendors else None
    for vendor in vendors or default_vendors():
        router_mod.provider_of(vendor)  # 未配置就早点报错，别跑到一半才发现

    label = "predict-ledger-stages" if args.mode == "stages" else "predict-ledger"
    recorder = router_mod.RunRecorder.create(Path(args.run), label=label)
    router = router_mod.ModelRouter(recorder=recorder)
    entries, out_dir = run_ledger(dirs, router, recorder, vendors, args.mode)
    print(render_stages(entries) if args.mode == "stages" else render(entries))
    print(f"记录目录：{out_dir}")
    failed = [e for e in entries if e.get("error")]
    return 0 if len(failed) < len(entries) else 2


if __name__ == "__main__":
    sys.exit(main())
