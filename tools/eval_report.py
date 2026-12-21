#!/usr/bin/env python3
"""eval_report —— 从 runs/<ts>-eval/ledger.json 生成 EVAL.md（六张表 + 口径 + 核对）。

为什么单独写一个报表工具：`predict_ledger.py` 负责「跑 + 落盘 + LEDGER.md」，
正式评测报告要回答的是另一组问题——同一道题多问几次稳不稳、四家共同错在哪、
去掉证据后掉多少、错误属于哪一类。这些都需要按 (案例 × 厂商 × 模式 × 重复 × 消融)
重新聚合，并且**只从 ledger.json 里算**，不手填数字。

设计约束（PLAN §19.7 / task-4）：
  1. 每个数字带 n 与 Wilson 95% CI；没跑的写「—」，不补 0。
  2. 高亮只标能改变判断的三类：危险（过度自信）、异常（未作答/超时）、差异（最大落差）；
     一张表最多 3 处，只用加粗，不用装饰色。
  3. 共同点优先于「谁第一」：全对 / 共同盲区 / 分裂。
  4. 失败/空响应照实记「未作答」，不进分子、进分母；token / 时延缺失写「—」。

兼容性：
  * 新式 ledger（predict_ledger 扩展后）：entries 带 mode / repeat / ablation / latency_ms /
    usage / attempts 等；meta 带 cases_dir / case_ids / modes / repeat / vendors / ablations。
  * 旧式单次 ledger（无 meta、无 mode/repeat/ablation）：按 comparison 形状推断模式，
    repeat=1、ablation=none，缺失字段写「—」，不参与 1,280 条核对。
  * `meta.ablation` 只是「最后一次调用口径」，分组一律看 entry["ablation"] 或
    meta["ablations"]；`meta.case_ids` 是全部条目涉及的案例。

用法：
    python tools/eval_report.py --run runs/<ts>-eval
    python tools/eval_report.py --run runs/<ts>-eval --out EVAL.md --copy-to-run
    python tools/eval_report.py --run runs/<ts>-eval --cases-dir eval_cases

只读 ledger / cases 元数据；只写 --out（以及 --copy-to-run 时的 <run>/EVAL.md）。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEFAULT_OUT = REPO / "EVAL.md"

STAGES = ("型号一致性", "旧板事实来源", "板载晶振", "旧板→新板变化",
          "引脚占用与复用", "固件适配性", "时钟与 CAN 位时序", "固件体积")

VENDOR_ORDER = ("deepseek", "glm", "kimi", "minimax")
VENDOR_LABELS = {"deepseek": "DeepSeek", "glm": "GLM", "kimi": "Kimi", "minimax": "MiniMax"}
#: PLAN §19.4：DeepSeek / GLM / MiniMax 用 0；Kimi 只支持 temperature=1（已知限制）。
VENDOR_TEMPERATURE = {"deepseek": 0, "glm": 0, "kimi": 1, "minimax": 0}
#: 展示用模型名（厂商官方名称）；ledger 里保留 API 返回的模型 ID，报告对外用模型名。
MODEL_DISPLAY = {
    "deepseek-flash": "DeepSeek-V4.1-Flash",
    "glm-4-plus": "GLM-4-Plus",
    "kimi-k3.1-pro": "Kimi K3.1 Pro",
    "MiniMax-M4": "MiniMax M4",
}


def model_display(model) -> str:
    """API 模型 ID → 厂商官方模型名；未收录的保持原样，不猜。"""
    if not model:
        return str(model or "")
    parts = [p.strip() for p in str(model).split("/") if p.strip()]
    return "/".join(MODEL_DISPLAY.get(p, p) for p in parts) or str(model)

MODE_LABELS = {"fields": "两字段", "stages": "逐环节"}
MODE_FULL = {"fields": "两字段（verdict + deciding_stage）",
             "stages": "逐环节（8 项 + 工具合成总判决）"}
ABLATION_LABELS = {"none": "完整证据", "no-evidence": "无证据"}
VALID_VERDICTS = ("PASS", "FAIL", "PENDING")
Z_95 = 1.96
DIFF_THRESHOLD_PP = 5.0

RESULT_MATCH = "相符"
RESULT_MISMATCH = "不符"
RESULT_OVER = "过度自信"
RESULT_NONE = "未作答"

ERR_OVER = "过度自信"
ERR_CONSERVATIVE = "保守"
ERR_DIRECTION = "方向错"
ERR_STAGE = "环节错"
ERR_UNANSWERED = "未作答/超时"
ERR_QUOTA = "配额/服务不可用"
ERR_OTHER = "其他"

TEMP_NOTE = "DeepSeek 0 / GLM 0 / MiniMax 0 / Kimi 1"

#: 配额/服务不可用的 error 特征（HTTP 429 / 余额不足 / 配额耗尽）。
#: 这类条目是**服务侧**不可用，不是模型能力/超时；报表单列，不计为模型答错。
QUOTA_ERROR_PATTERNS = (
    "http 429", "429 too many", "exceeded_current_quota", "insufficient balance",
    "quota_error", "quota exceeded", "is suspended due to insufficient",
)


def is_quota_error(error) -> bool:
    if not error:
        return False
    low = str(error).lower()
    return any(pat in low for pat in QUOTA_ERROR_PATTERNS)


# ====================================================================== 统计基础

def wilson(k: int, n: int, z: float = Z_95) -> tuple[float | None, float | None]:
    """Wilson 95% 区间；n=0 返回 (None, None)，展示为「—」（没有样本，不假装知道）。"""
    if n is None or n <= 0:
        return (None, None)
    k = max(0, min(int(k), int(n)))
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def percentile(values, q: float) -> float | None:
    """线性插值分位数（R-7，与 numpy 默认一致）；空列表返回 None。"""
    vals = sorted(float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool))
    if not vals:
        return None
    if len(vals) == 1:
        return vals[0]
    pos = (len(vals) - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return vals[lo]
    return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)


def latency_summary(values) -> dict:
    vals = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0]
    if not vals:
        return {"n": 0, "p50": None, "p95": None}
    return {"n": len(vals), "p50": percentile(vals, 0.50), "p95": percentile(vals, 0.95)}


def token_total(usage) -> int | None:
    """一次调用（最后一次有响应的 attempt）的 token 总数；缺失返回 None（不补 0）。

    兼容 OpenAI（total_tokens，或 prompt_tokens + completion_tokens）与
    Anthropic（input_tokens + output_tokens）。只有一半字段时不猜，返回 None。
    """
    if not isinstance(usage, dict):
        return None

    def num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    total = usage.get("total_tokens")
    if num(total):
        return int(total)
    if num(usage.get("prompt_tokens")) and num(usage.get("completion_tokens")):
        return int(usage["prompt_tokens"] + usage["completion_tokens"])
    if num(usage.get("input_tokens")) and num(usage.get("output_tokens")):
        return int(usage["input_tokens"] + usage["output_tokens"])
    return None


def token_summary(usages) -> dict:
    vals = [t for t in (token_total(u) for u in usages) if t is not None]
    if not vals:
        return {"n": 0, "mean": None, "peak": None}
    return {"n": len(vals), "mean": sum(vals) / len(vals), "peak": max(vals)}


# ====================================================================== 格式化辅助

def vlabel(vendor: str) -> str:
    return VENDOR_LABELS.get(vendor, vendor)


def fmt_pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def fmt_rate(k: int | None, n: int | None) -> str:
    if not n or k is None:
        return "—"
    return f"{k}/{n}（{k / n * 100:.1f}%）"


def fmt_rate_ci(k: int | None, n: int | None) -> str:
    if not n or k is None:
        return "—"
    lo, hi = wilson(k, n)
    if lo is None:
        return "—"
    return f"{k}/{n}（{k / n * 100:.1f}%，{lo * 100:.1f}–{hi * 100:.1f}）"


def fmt_int(x) -> str:
    return "—" if x is None else f"{int(round(x)):,}"


def fmt_latency(lat: dict) -> str:
    if lat.get("p50") is None:
        return "—"
    return f"{fmt_int(lat['p50'])} / {fmt_int(lat['p95'])}"


def fmt_tokens(tok: dict) -> str:
    if tok.get("mean") is None:
        return "—"
    return f"{tok['mean']:,.0f} / {tok['peak']:,}"


def delta_text(delta: float | None) -> str:
    if delta is None:
        return "—"
    if abs(delta) < 0.05:
        return "0.0 pp"
    return f"{delta:+.1f} pp"


def _cell(value) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def md_table(headers, rows) -> list[str]:
    out = ["| " + " | ".join(_cell(h) for h in headers) + " |",
           "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        out.append("| " + " | ".join(_cell(c) for c in row) + " |")
    return out


def _rel(path) -> str:
    try:
        return Path(path).resolve().relative_to(REPO).as_posix()
    except Exception:
        return str(path)


def _trim(text, limit: int = 60) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


# ====================================================================== 条目归一化与规则

def _norm_pred(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip().upper()
    if text in ("", "?", "UNKNOWN", "NONE", "NULL"):
        return None
    return text


def normalize_entry(raw: dict, idx: int = 0) -> dict:
    """把 ledger 里的一条 entry 归一化成报表内部记录；兼容旧式条目。"""
    raw = raw if isinstance(raw, dict) else {}
    comparison = raw.get("comparison") if isinstance(raw.get("comparison"), dict) else None
    raw_mode = raw.get("mode")
    if raw_mode in ("fields", "stages"):
        mode = raw_mode
    elif comparison and "stages" in comparison and "stage" not in comparison:
        mode = "stages"
    else:
        mode = "fields"
    try:
        repeat = int(raw.get("repeat") if raw.get("repeat") is not None else 1)
    except (TypeError, ValueError):
        repeat = 1
    repeat = max(1, repeat)
    raw_ablation = raw.get("ablation")
    ablation = raw_ablation if raw_ablation else "none"
    error = raw.get("error")
    if error is not None and not str(error).strip():
        error = None

    actual_raw = raw.get("actual") if isinstance(raw.get("actual"), dict) else {}
    comp_verdict = comparison.get("verdict") if comparison and isinstance(comparison.get("verdict"), dict) else {}
    actual_verdict = actual_raw.get("verdict")
    if actual_verdict is None:
        actual_verdict = comp_verdict.get("actual")
    actual_stages = actual_raw.get("stages") if isinstance(actual_raw.get("stages"), dict) else {}
    actual_deciding = actual_raw.get("deciding_stage")

    predicted = _norm_pred(raw.get("predicted_verdict"))
    if predicted is None and comp_verdict:
        predicted = _norm_pred(comp_verdict.get("predicted"))

    if error or comparison is None:
        verdict_result = RESULT_NONE
    else:
        res = comp_verdict.get("result")
        verdict_result = res if res in (RESULT_MATCH, RESULT_MISMATCH, RESULT_OVER) else RESULT_NONE

    predicted_stage = None
    stage_result = RESULT_NONE
    stage_rows: list[dict] = []
    if mode == "fields":
        if comparison is not None and not error:
            st = comparison.get("stage") if isinstance(comparison.get("stage"), dict) else {}
            predicted_stage = st.get("predicted")
            res = st.get("result")
            stage_result = res if res in (RESULT_MATCH, RESULT_MISMATCH) else RESULT_NONE
    else:
        if comparison is not None and not error:
            for row in comparison.get("stages") or []:
                if isinstance(row, dict):
                    stage_rows.append({
                        "stage": row.get("stage"),
                        "predicted": row.get("predicted"),
                        "actual": row.get("actual"),
                        "result": row.get("result"),
                    })

    answered = verdict_result != RESULT_NONE
    latency = raw.get("latency_ms")
    if not isinstance(latency, (int, float)) or isinstance(latency, bool):
        latency = None
    usage = raw.get("usage") if isinstance(raw.get("usage"), dict) else None
    attempts = raw.get("attempts")
    if not isinstance(attempts, int) or isinstance(attempts, bool):
        attempts = None
    error_kind = None
    if error is not None:
        error_kind = "quota" if is_quota_error(error) else "model"
    return {
        "case": str(raw.get("case") or ""),
        "vendor": str(raw.get("vendor") or ""),
        "model": raw.get("model"),
        "mode": mode,
        "repeat": repeat,
        "ablation": ablation,
        "raw_mode": raw_mode,
        "raw_ablation": raw_ablation,
        "error": error,
        "error_kind": error_kind,
        "redact_input": bool(raw.get("redact_input")),
        "comparison": comparison,
        "predicted": predicted,
        "predicted_stage": predicted_stage,
        "actual_verdict": actual_verdict,
        "actual_stages": actual_stages,
        "actual_deciding": actual_deciding,
        "verdict_result": verdict_result,
        "stage_result": stage_result,
        "stage_rows": stage_rows,
        "answered": answered,
        "latency_ms": latency,
        "usage": usage,
        "attempts": attempts,
        "raw": raw,
    }


def fields_rule_tags(rec: dict) -> set[str]:
    """两字段模式的「规则跟随」根因标签（仅已作答条目）。

    * SKIPPED：预测判决为 FAIL/PENDING，且预测的决定环节在门禁里是 SKIPPED
      ——「旧板→新板变化没给新板应 SKIPPED」这条规则没传递。
    * verified：门禁因「型号一致性」= PENDING（约束 verified 不是 true）而总判决 PENDING，
      模型却没判 PENDING（总判决给 PASS/FAIL）——把 verified 误读/漏读。
      只在总判决 PENDING 时计：若门禁已是 FAIL（PENDING 被 FAIL 覆盖），不把正确判 FAIL 的条目算成误读。
    """
    tags: set[str] = set()
    if not rec["answered"]:
        return tags
    actual_stages = rec["actual_stages"] or {}
    pred_v, pred_stage = rec["predicted"], rec["predicted_stage"]
    if pred_v in ("FAIL", "PENDING") and pred_stage and actual_stages.get(pred_stage) == "SKIPPED":
        tags.add("SKIPPED")
    if (rec["actual_verdict"] == "PENDING" and actual_stages.get("型号一致性") == "PENDING"
            and pred_v in ("PASS", "FAIL")):
        tags.add("verified")
    return tags


def stages_rule_tags(rec: dict) -> set[str]:
    """逐环节模式的「规则跟随」根因标签（仅已作答条目）。"""
    tags: set[str] = set()
    if not rec["answered"]:
        return tags
    for row in rec["stage_rows"]:
        stage, pred, actual = row.get("stage"), row.get("predicted"), row.get("actual")
        if actual == "SKIPPED" and pred not in (None, "SKIPPED", "UNKNOWN", "UNKNOWN "):
            tags.add("SKIPPED")
        if (stage == "型号一致性" and rec["actual_verdict"] == "PENDING"
                and actual == "PENDING" and pred in ("PASS", "FAIL")):
            tags.add("verified")
    return tags


def classify_entry(rec: dict) -> tuple[str | None, set[str]]:
    """返回 (互斥主分类, 规则跟随标签)。主分类 None 表示判决与环节都对。"""
    if not rec["answered"]:
        return (ERR_QUOTA if rec.get("error_kind") == "quota" else ERR_UNANSWERED), set()
    pred, actual = rec["predicted"], rec["actual_verdict"]
    tags = fields_rule_tags(rec) if rec["mode"] == "fields" else stages_rule_tags(rec)
    if pred is not None and actual is not None and pred == actual:
        if rec["mode"] == "fields":
            return (None if rec["stage_result"] == RESULT_MATCH else ERR_STAGE), tags
        rows = rec["stage_rows"]
        all_ok = bool(rows) and all(r.get("result") == RESULT_MATCH for r in rows)
        return (None if all_ok else ERR_STAGE), tags
    if pred == "PASS" and actual in ("FAIL", "PENDING"):
        return ERR_OVER, tags
    if pred in ("FAIL", "PENDING") and actual == "PASS":
        return ERR_CONSERVATIVE, tags
    if (pred == "FAIL" and actual == "PENDING") or (pred == "PENDING" and actual == "FAIL"):
        return ERR_DIRECTION, tags
    return ERR_OTHER, tags


# ====================================================================== 案例元数据

def _resolve_cases_dir(raw, run_dir=None) -> Path | None:
    if not raw:
        return None
    p = Path(str(raw))
    if p.is_absolute():
        return p if p.is_dir() else None
    candidates = []
    if run_dir is not None:
        rd = Path(run_dir)
        candidates += [rd / p, rd.parent / p, rd.parent.parent / p]
    candidates += [REPO / p, Path.cwd() / p]
    for cand in candidates:
        if cand.is_dir():
            return cand.resolve()
    return None


def load_case_meta(case_ids, meta=None, cases_dir=None, run_dir=None) -> dict:
    """读案例元数据：eval_cases/<id>/case.json（eval.kind / expect.verdict / title）或
    meta.case_meta（测试 / 外部注入）。旧式 run 没有显式来源时回落到仓库 eval_cases/、cases/。"""
    meta = meta or {}
    out: dict[str, dict] = {}
    explicit = False

    injected = meta.get("case_meta")
    if isinstance(injected, dict):
        explicit = True
        for cid, item in injected.items():
            if not isinstance(item, dict):
                continue
            kind = item.get("kind") if item.get("kind") in ("gate", "variant") else None
            out[str(cid)] = {
                "kind": kind,
                "title": item.get("title"),
                "expected_verdict": item.get("expected_verdict") or item.get("verdict"),
                "source_case": item.get("source_case"),
                "change": item.get("change") or item.get("notes"),
                "inferred_kind": kind is None,
                "from": "meta.case_meta",
            }

    raw_dir = cases_dir or meta.get("cases_dir")
    dirs: list[Path] = []
    if raw_dir:
        resolved = _resolve_cases_dir(raw_dir, run_dir=run_dir)
        if resolved is not None:
            dirs = [resolved]
            explicit = True
    if not dirs and not explicit:
        dirs = [d for d in (REPO / "eval_cases", REPO / "cases") if d.is_dir()]

    for root in dirs:
        try:
            subs = sorted(root.iterdir())
        except OSError:
            continue
        for sub in subs:
            cj = sub / "case.json"
            if not sub.is_dir() or not cj.is_file():
                continue
            cid = sub.name
            if not explicit and cid not in {str(x) for x in (case_ids or [])}:
                continue  # 旧式 run 只查实际出现的案例，不把仓库里全部评测案例卷进来
            try:
                spec = json.loads(cj.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            ev = spec.get("eval") if isinstance(spec.get("eval"), dict) else {}
            kind = ev.get("kind") if ev.get("kind") in ("gate", "variant") else None
            inferred = kind is None
            if kind is None:
                kind = "gate" if (REPO / "cases" / cid / "case.json").is_file() else "variant"
            expect = spec.get("expect") if isinstance(spec.get("expect"), dict) else {}
            item = {
                "kind": kind,
                "title": spec.get("title"),
                "expected_verdict": expect.get("verdict"),
                "source_case": ev.get("source_case"),
                "change": ev.get("change") or ev.get("notes"),
                "inferred_kind": inferred,
                "from": "case.json",
            }
            existing = out.get(cid) or {}
            merged = dict(item)
            for key, value in existing.items():
                if value is not None:
                    merged[key] = value
            out[cid] = merged
    return out


# ====================================================================== 聚合分析

def detect_eval_run(raw_entries, meta: dict, case_meta: dict) -> bool:
    for raw in raw_entries or []:
        if isinstance(raw, dict) and any(k in raw for k in ("mode", "repeat", "ablation")):
            return True
    if any(k in (meta or {}) for k in ("modes", "mode", "repeat", "ablation", "ablations", "tag", "invocation")):
        return True
    if any((v or {}).get("kind") == "variant" for v in (case_meta or {}).values()):
        return True
    return False


def _vendor_key(vendor: str):
    return (VENDOR_ORDER.index(vendor) if vendor in VENDOR_ORDER else len(VENDOR_ORDER), vendor)


def _case_kind_of(cid: str, case_meta: dict) -> tuple[str, bool]:
    item = case_meta.get(cid) or {}
    kind = item.get("kind")
    if kind in ("gate", "variant"):
        return kind, bool(item.get("inferred_kind"))
    if cid.startswith("case_") or (REPO / "cases" / cid / "case.json").is_file():
        return "gate", True
    return "variant", True


def analyze_entries(raw_entries, meta=None, case_meta=None, run_dir=None, run_json=None) -> dict:
    """纯函数：把 entries 聚合成报表所需的全部结构（不读文件，便于离线测试）。"""
    meta = dict(meta or {})
    case_meta = dict(case_meta or {})
    run_json = dict(run_json or {})
    raw_entries = list(raw_entries or [])

    # 1) 归一化 + 去重（键 = case, vendor, mode, repeat, ablation；重复时保留后一条并记异常）
    records: list[dict] = []
    seen: dict[tuple, int] = {}
    duplicate_keys: list[tuple] = []
    for i, raw in enumerate(raw_entries):
        rec = normalize_entry(raw, i)
        key = (rec["case"], rec["vendor"], rec["mode"], rec["repeat"], rec["ablation"])
        if key in seen:
            duplicate_keys.append(key)
            records[seen[key]] = rec
        else:
            seen[key] = len(records)
            records.append(rec)

    anomalies: list[str] = []
    for key in duplicate_keys:
        anomalies.append("重复条目键（保留后一条）：case=%s vendor=%s mode=%s repeat=%s ablation=%s" % key)
    for rec in records:
        if rec["raw_mode"] is not None and rec["raw_mode"] not in ("fields", "stages"):
            anomalies.append("未知 mode=%r（case=%s vendor=%s），已按 comparison 形状归入 %s"
                             % (rec["raw_mode"], rec["case"], rec["vendor"], rec["mode"]))
        if rec["raw_ablation"] is not None and rec["raw_ablation"] not in ("none", "no-evidence"):
            anomalies.append("未知 ablation=%r（case=%s vendor=%s）"
                             % (rec["raw_ablation"], rec["case"], rec["vendor"]))
        if rec["error"] and rec["comparison"] is not None:
            anomalies.append("error 非空但 comparison 非空（case=%s vendor=%s mode=%s repeat=%s）"
                             % (rec["case"], rec["vendor"], rec["mode"], rec["repeat"]))

    observed_cases = sorted({r["case"] for r in records})
    is_eval = detect_eval_run(raw_entries, meta, case_meta)

    meta_case_ids = [str(x) for x in (meta.get("case_ids") or []) if str(x)]
    if is_eval:
        covered = bool(case_meta) and bool(observed_cases) and set(observed_cases) <= set(case_meta)
        if covered and (not meta_case_ids or set(meta_case_ids) <= set(case_meta)):
            # 案例元数据覆盖了实际出现的全部案例：以案例目录为准（中途失败时也能知道期望是 40 案）
            expected_cases_full = list(case_meta.keys())
            for cid in meta_case_ids:
                if cid not in expected_cases_full:
                    expected_cases_full.append(cid)
        elif meta_case_ids:
            # 案例目录与本 run 的 id 对不上（例如别的评测集）：以 meta 的 case_ids 为准
            expected_cases_full = list(meta_case_ids)
        elif case_meta:
            expected_cases_full = list(case_meta.keys())
        else:
            expected_cases_full = list(observed_cases)
        case_order = list(expected_cases_full)
        for cid in meta_case_ids + observed_cases:
            if cid not in case_order:
                case_order.append(cid)
    else:
        expected_cases_full = []
        case_order = list(observed_cases)

    case_kinds: dict[str, str] = {}
    inferred_any = False
    for cid in list(dict.fromkeys(case_order + observed_cases)):
        kind, inferred = _case_kind_of(cid, case_meta)
        case_kinds[cid] = kind
        if cid in observed_cases and inferred:
            inferred_any = True
    gate_cases = [c for c in case_order if case_kinds.get(c) == "gate"]
    variant_cases = [c for c in case_order if case_kinds.get(c) == "variant"]

    # 2) 每案例的真实判决：来自条目 actual；缺失时回落到 case.json 的 expect.verdict
    actual_by_case: dict[str, str | None] = {}
    for cid in list(dict.fromkeys(case_order + observed_cases)):
        vals = [r["actual_verdict"] for r in records if r["case"] == cid and r["actual_verdict"]]
        exp = (case_meta.get(cid) or {}).get("expected_verdict")
        if vals:
            actual_by_case[cid] = vals[0]
            if len(set(vals)) > 1:
                anomalies.append("案例 %s 的 actual.verdict 在条目间不一致：%s" % (cid, sorted(set(vals))))
            if exp and exp not in set(vals):
                anomalies.append("案例 %s 的条目 actual.verdict=%s 与 case.json expect=%s 不一致"
                                 % (cid, vals[0], exp))
        elif exp:
            actual_by_case[cid] = exp
            anomalies.append("案例 %s 没有带 actual 的条目，真实判决回落到 case.json expect=%s" % (cid, exp))
        else:
            actual_by_case[cid] = None
    for rec in records:
        if not rec["actual_verdict"]:
            rec["actual_verdict"] = actual_by_case.get(rec["case"])

    # 3) 厂商与重复次数
    observed_vendors = sorted({r["vendor"] for r in records}, key=_vendor_key)
    expected_vendors = [str(x) for x in (meta.get("vendors") or []) if str(x)]
    if is_eval and not expected_vendors:
        expected_vendors = list(VENDOR_ORDER)
    display_vendors = sorted(dict.fromkeys(expected_vendors + observed_vendors), key=_vendor_key)

    full_recs = [r for r in records if r["ablation"] == "none"]
    ne_recs = [r for r in records if r["ablation"] == "no-evidence"]
    meta_repeat = 0
    if is_eval:
        try:
            meta_repeat = int(meta.get("repeat") or 0)
        except (TypeError, ValueError):
            meta_repeat = 0
    max_full_repeat = max([r["repeat"] for r in full_recs], default=0)
    if is_eval:
        # meta.repeat 存在时以它为准；ledger 缺失/中途读 entries.jsonl 时按设计值 3 兜底，
        # 这样缺失条目会被如实记为「缺」，而不是把 R 缩成已观测到的次数。
        R_full = max(max_full_repeat, meta_repeat) if meta_repeat else max(max_full_repeat, 3)
    else:
        R_full = max(max_full_repeat, 1)
    observed_ne_repeat = max([r["repeat"] for r in ne_recs], default=0)
    if is_eval and not meta_repeat and observed_ne_repeat:
        R_ne = max(observed_ne_repeat, 2)  # 无 meta 兜底：消融设计为 2 次重复
    else:
        R_ne = observed_ne_repeat

    modes_observed = [m for m in ("fields", "stages") if any(r["mode"] == m for r in records)]
    primary_mode = "fields" if "fields" in modes_observed else ("stages" if "stages" in modes_observed else "fields")

    # 4) 期望条目网格与核对（仅新式 eval run）
    reconcile = {
        "is_eval": is_eval,
        "exp_counts": Counter(),
        "obs_counts": Counter((r["mode"], r["ablation"]) for r in records),
        "missing": [],
        "extra": [],
        "exp_total": None,
        "obs_total": len(records),
        "expected_cases_full": expected_cases_full,
        "expected_vendors": expected_vendors,
        "R_full": R_full,
        "R_ne": R_ne,
        "ne_expected": False,
        "gate_count": len(gate_cases),
        "design_target": None,
        "full_expected": None,
        "ne_expected_count": None,
    }
    if is_eval:
        exp_keys: set[tuple] = set()
        full_cases_exp = expected_cases_full or observed_cases
        # meta.vendors 可能只记录最后一次调用的厂商（如 --vendors kimi）；实际 entries 里出现的
        # 厂商都属于本次 run 的期望网格，否则会把另外三家全报成「多出来的条目」。
        full_vendors_exp = sorted(dict.fromkeys(list(expected_vendors) + list(observed_vendors)),
                                  key=_vendor_key) or list(observed_vendors)
        for cid in full_cases_exp:
            for vendor in full_vendors_exp:
                for mode in ("fields", "stages"):
                    for rep in range(1, R_full + 1):
                        exp_keys.add((cid, vendor, mode, rep, "none"))
        ne_expected = bool(ne_recs) or ("no-evidence" in (meta.get("ablations") or []))
        ne_cases_exp = gate_cases or sorted({r["case"] for r in ne_recs})
        ne_keys: set[tuple] = set()
        R_ne_exp = R_ne if R_ne else 1
        if ne_expected:
            for cid in ne_cases_exp:
                for vendor in full_vendors_exp:
                    for mode in ("fields", "stages"):
                        for rep in range(1, R_ne_exp + 1):
                            ne_keys.add((cid, vendor, mode, rep, "no-evidence"))
        obs_keys = {(r["case"], r["vendor"], r["mode"], r["repeat"], r["ablation"]) for r in records}
        exp_all = exp_keys | ne_keys
        exp_counts = Counter((m, ab) for (_c, _v, m, _r, ab) in exp_all)
        reconcile.update({
            "exp_counts": exp_counts,
            "expected_cases_full": full_cases_exp,
            "expected_vendors": full_vendors_exp,
            "R_full": R_full,
            "R_ne": R_ne,
            "ne_expected": ne_expected,
            "missing": sorted(exp_all - obs_keys),
            "extra": sorted(obs_keys - exp_all),
            "exp_total": len(exp_all),
            "full_expected": len(exp_keys),
            "ne_expected_count": len(ne_keys),
            "gate_count": len(ne_cases_exp),
        })
        if len(full_cases_exp) == 40 and len(full_vendors_exp) == 4 and R_full == 3:
            reconcile["design_target"] = 1280

    # 5) 失败 / 未作答 / 重试
    errors = [r for r in records if r["error"]]
    quota_errors = [r for r in errors if r.get("error_kind") == "quota"]
    model_errors = [r for r in errors if r.get("error_kind") != "quota"]
    unanswered_no_error = [r for r in records if not r["answered"] and not r["error"]]
    empty_errors = [r for r in errors
                    if any(w in str(r["error"]) for w in ("空响应", "空回", "empty", "Empty", "没有拿到可用响应"))]
    retried = [r for r in records if isinstance(r["attempts"], int) and r["attempts"] > 1]
    quota_by_vendor = Counter(r["vendor"] for r in records if r.get("error_kind") == "quota")

    ctx = {
        "run_dir": Path(run_dir) if run_dir is not None else None,
        "ledger_path": None,
        "generated_at": None,
        "meta": meta,
        "run_json": run_json,
        "case_meta": case_meta,
        "records": records,
        "is_eval": is_eval,
        "mode": primary_mode,
        "modes_observed": modes_observed,
        "vendors": display_vendors,
        "expected_vendors": expected_vendors,
        "observed_vendors": observed_vendors,
        "case_order": case_order,
        "gate_cases": gate_cases,
        "variant_cases": variant_cases,
        "case_kinds": case_kinds,
        "actual_by_case": actual_by_case,
        "source_inferred": inferred_any,
        "R_full": R_full,
        "R_ne": R_ne,
        "meta_repeat": meta_repeat,
        "reconcile": reconcile,
        "anomalies": anomalies,
        "errors": errors,
        "quota_errors": quota_errors,
        "model_errors": model_errors,
        "quota_by_vendor": dict(quota_by_vendor),
        "quota_total": sum(1 for r in records if r.get("error_kind") == "quota"),
        "model_unanswered_total": sum(1 for r in records
                                      if not r["answered"] and r.get("error_kind") != "quota"),
        "unanswered_no_error": unanswered_no_error,
        "empty_errors": empty_errors,
        "retried": retried,
    }
    return ctx


def subset_records(records, mode: str, ablation: str = "none") -> list[dict]:
    return [r for r in records if r["mode"] == mode and r["ablation"] == ablation]


def attempts_summary(records) -> dict:
    """尝试次数汇总：总 attempts、重试条目数、额外尝试、最大 attempts、是否超过 1,600 预算。"""
    total = 0
    retried = 0
    extra = 0
    max_attempts = 1
    for r in records:
        att = r.get("attempts")
        if not isinstance(att, int) or isinstance(att, bool) or att < 1:
            att = 1
        total += att
        max_attempts = max(max_attempts, att)
        if att > 1:
            retried += 1
            extra += att - 1
    return {"entries": len(records), "total": total, "retried": retried,
            "extra": extra, "max": max_attempts, "over_budget": total > 1600}


def vendor_display(ctx: dict, vendor: str) -> str:
    """厂商显示名；含配额/服务不可用条目的厂商加 †（不完整）。"""
    return vlabel(vendor) + ("†" if (ctx.get("quota_by_vendor") or {}).get(vendor) else "")


# ====================================================================== 统计函数

def vendor_repeat_stats(vs: list[dict], R: int) -> dict:
    """重复一致 / 摇摆（与 predict_ledger.repeat_consistency 口径对齐）。

    * consistent：R 次齐全、全部作答、预测判决完全相同；
    * swing：已观测的预测序列不全同（不同判决或有模型侧未答混入；全未作答不算摇摆）；
    * 配额/服务不可用（HTTP 429）条目**不参与摇摆判定**（不是模型给了不同答案），
      但会阻止一致（缺一次有效作答就不算 3 次全同）；
    * 缺失重复（条目数 < R）不算一致，摇摆只看已观测序列。
    """
    by_case: dict[str, dict[int, dict]] = {}
    for r in vs:
        by_case.setdefault(r["case"], {})[r["repeat"]] = r
    consistent = 0
    swings: list[tuple[str, list[str]]] = []
    for case in sorted(by_case):
        reps = by_case[case]
        observed_preds: list[str | None] = []
        for rep in sorted(reps):
            rec = reps[rep]
            if rec.get("error_kind") == "quota":
                observed_preds.append("配额")
            elif rec["answered"]:
                observed_preds.append(rec["predicted"])
            else:
                observed_preds.append(None)
        answered_preds = [p for p in observed_preds if p not in (None, "配额")]
        effective = [p for p in observed_preds if p != "配额"]
        if len(reps) == R and len(answered_preds) == R and len(set(answered_preds)) == 1:
            consistent += 1
        if len(set(effective)) > 1:
            swings.append((case, [p if p is not None else "未答" for p in observed_preds]))
    return {"cases": len(by_case), "consistent": consistent, "swings": swings,
            "R": R, "single": R <= 1}


def compute_mode_stats(records, vendors, mode: str, ablation: str = "none", R: int = 1) -> dict:
    """主表统计：判决相符 / 环节相符 / 错误计数 / 重复一致 / 时延 / token。"""
    out: dict[str, dict] = {}
    for vendor in vendors:
        vs = [r for r in records if r["vendor"] == vendor and r["mode"] == mode and r["ablation"] == ablation]
        n = len(vs)
        model = "/".join(sorted({model_display(r["model"]) for r in vs if r["model"]})) or "—"
        base = {
            "vendor": vendor, "model": model, "n": n, "empty": n == 0,
            "matched": None, "rate": None, "ci": (None, None),
            "stage_ok": None, "stage_n": None, "stage_rate": None,
            "over": None, "conservative": None, "direction": None, "other": None,
            "unanswered": None, "quota": None, "answered": None,
            "consistent": None, "cases": 0, "swings": [], "single": R <= 1,
            "latency": {"n": 0, "p50": None, "p95": None},
            "tokens": {"n": 0, "mean": None, "peak": None},
        }
        if n == 0:
            out[vendor] = base
            continue
        matched = sum(1 for r in vs if r["verdict_result"] == RESULT_MATCH)
        answered = sum(1 for r in vs if r["answered"])
        quota = sum(1 for r in vs if r.get("error_kind") == "quota")
        over = sum(1 for r in vs if r["verdict_result"] == RESULT_OVER)
        conservative = sum(1 for r in vs if r["verdict_result"] == RESULT_MISMATCH
                           and r["predicted"] in ("FAIL", "PENDING") and r["actual_verdict"] == "PASS")
        direction = sum(1 for r in vs if r["verdict_result"] == RESULT_MISMATCH and (
            (r["predicted"] == "FAIL" and r["actual_verdict"] == "PENDING")
            or (r["predicted"] == "PENDING" and r["actual_verdict"] == "FAIL")))
        other = sum(1 for r in vs if r["verdict_result"] == RESULT_MISMATCH) - conservative - direction
        if mode == "fields":
            stage_n = n
            stage_ok = sum(1 for r in vs if r["stage_result"] == RESULT_MATCH)
        else:
            stage_n = n * len(STAGES)
            stage_ok = sum(1 for r in vs for row in r["stage_rows"] if row.get("result") == RESULT_MATCH)
        rep = vendor_repeat_stats(vs, R)
        out[vendor] = {
            **base,
            "n": n,
            "empty": False,
            "matched": matched,
            "rate": matched / n if n else None,
            "ci": wilson(matched, n),
            "stage_ok": stage_ok,
            "stage_n": stage_n,
            "stage_rate": (stage_ok / stage_n) if stage_n else None,
            "over": over,
            "conservative": conservative,
            "direction": direction,
            "other": other,
            "unanswered": n - answered - quota,  # 只计模型侧（空响应/超时/UNKNOWN）
            "quota": quota,                       # 服务侧（HTTP 429 / 配额）
            "answered": answered,
            "consistent": rep["consistent"],
            "cases": rep["cases"],
            "swings": rep["swings"],
            "single": rep["single"],
            "latency": latency_summary([r["latency_ms"] for r in vs]),
            "tokens": token_summary([r["usage"] for r in vs]),
        }
    return out


def select_highlights(stats: dict, vendors) -> tuple[list[dict], dict | None]:
    """一张主表最多 3 处高亮：危险（过度自信最大）、异常（模型侧未作答最大）、
    差异（无配额中断的完整厂商间判决相符率最大落差 ≥5pp）。

    配额/服务不可用（†）不是模型答错，也不计入「异常」；含配额中断的厂商不参与「差异」比较。
    """
    usable = [v for v in vendors if stats.get(v, {}).get("n", 0) > 0]
    picks: list[dict] = []
    diff = None
    if not usable:
        return picks, diff
    max_over = max(stats[v]["over"] for v in usable)
    if max_over > 0:
        v = next(v for v in usable if stats[v]["over"] == max_over)
        picks.append({"kind": "危险", "vendor": v, "field": "over"})
    max_un = max(stats[v]["unanswered"] for v in usable)
    if max_un > 0:
        v = next(v for v in usable if stats[v]["unanswered"] == max_un)
        picks.append({"kind": "异常", "vendor": v, "field": "unanswered"})
    complete = [v for v in usable if not stats[v].get("quota")]
    rated = [(stats[v]["rate"], v) for v in complete if stats[v]["rate"] is not None]
    if rated:
        lo_rate, lo_v = min(rated, key=lambda x: x[0])
        hi_rate, hi_v = max(rated, key=lambda x: x[0])
        gap = (hi_rate - lo_rate) * 100
        if gap >= DIFF_THRESHOLD_PP and hi_v != lo_v:
            diff = {"hi_vendor": hi_v, "lo_vendor": lo_v, "hi": hi_rate, "lo": lo_rate, "gap": gap}
            budget = 3 - len(picks)
            if budget >= 2:
                picks.append({"kind": "差异", "vendor": hi_v, "field": "rate"})
                picks.append({"kind": "差异", "vendor": lo_v, "field": "rate"})
            elif budget == 1:
                picks.append({"kind": "差异", "vendor": lo_v, "field": "rate"})
    return picks[:3], diff


def highlight_picks_map(picks: list[dict]) -> set[tuple[str, str]]:
    return {(p["vendor"], p["field"]) for p in picks}


def highlight_note(picks: list[dict], diff: dict | None, stats: dict) -> str:
    quota_note = "；配额/服务不可用（†）不计入异常，† 行不参与差异比较" if any(
        stats[v].get("quota") for v in stats) else ""
    if not picks:
        return "高亮：无（无过度自信、无模型侧未作答/超时，完整厂商间判决相符率最大落差 < 5pp" + quota_note + "）。"
    parts = []
    for p in picks:
        vendor = p["vendor"]
        if p["field"] == "over":
            parts.append(f"危险 = {vlabel(vendor)} 过度自信 {stats[vendor]['over']}")
        elif p["field"] == "unanswered":
            parts.append(f"异常 = {vlabel(vendor)} 未作答/超时 {stats[vendor]['unanswered']}")
        elif p["field"] == "rate":
            parts.append(f"差异 = {vlabel(vendor)} 判决相符 {fmt_pct(stats[vendor]['rate'])}")
    note = "高亮（≤3 处）：" + "；".join(parts)
    if diff:
        note += f"（最高 {fmt_pct(diff['hi'])} vs 最低 {fmt_pct(diff['lo'])}，差 {diff['gap']:.1f} pp）"
    if quota_note:
        note += "；差异仅在无配额中断的完整厂商间比较（† 行不参与）"
    return note + "。"


def compute_strata(records, vendors, case_kinds: dict, mode: str = "fields",
                   ablation: str = "none") -> dict:
    """分层：按真实判决（PASS/FAIL/PENDING）与来源（门禁/变体）。"""
    out: dict[str, dict] = {}
    for vendor in vendors:
        vs = [r for r in records if r["vendor"] == vendor and r["mode"] == mode and r["ablation"] == ablation]
        row: dict[str, tuple[int, int]] = {}
        for verdict in VALID_VERDICTS:
            sub = [r for r in vs if r["actual_verdict"] == verdict]
            row[verdict] = (sum(1 for r in sub if r["verdict_result"] == RESULT_MATCH), len(sub))
        for kind in ("gate", "variant"):
            sub = [r for r in vs if case_kinds.get(r["case"]) == kind]
            row[kind] = (sum(1 for r in sub if r["verdict_result"] == RESULT_MATCH), len(sub))
        out[vendor] = row
    return out


def _directions(preds: Counter, actual: str | None) -> list[dict]:
    if actual is None:
        return []
    return [{"actual": actual, "predicted": pred, "count": count}
            for pred, count in sorted(preds.items(), key=lambda kv: (-kv[1], str(kv[0])))]


def _format_directions(dirs: list[dict], with_actual: bool = True) -> str:
    if not dirs:
        return "—"
    bits = []
    for d in dirs:
        if with_actual:
            bits.append(f"{d['actual']} → {d['predicted']}×{d['count']}")
        else:
            bits.append(f"{d['predicted']}×{d['count']}")
    return " / ".join(bits)


def compute_common_points(records, vendors, mode: str, ablation: str, cases, R: int,
                          actual_by_case: dict) -> dict:
    """共同点面板：全对 / 共同盲区 / 分裂；定义见 EVAL.md §2。"""
    slots = len(vendors) * R
    result = {
        "slots": slots, "vendors": len(vendors), "R": R,
        "all_correct": [], "blind": [], "split": [],
        "majority_correct": [], "majority_wrong": [], "half": [],
        "unanswered_or_missing": [], "per_case": {},
    }
    for cid in cases:
        entries = {(r["vendor"], r["repeat"]): r for r in records
                   if r["case"] == cid and r["mode"] == mode and r["ablation"] == ablation
                   and r["vendor"] in vendors and 1 <= r["repeat"] <= R}
        observed = len(entries)
        answered = [r for r in entries.values() if r["answered"]]
        correct = [r for r in answered if r["verdict_result"] == RESULT_MATCH]
        wrong = [r for r in answered if r["verdict_result"] != RESULT_MATCH]
        quota_n = sum(1 for r in entries.values() if r.get("error_kind") == "quota")
        actual = actual_by_case.get(cid)
        if not actual and entries:
            vals = [r["actual_verdict"] for r in entries.values() if r["actual_verdict"]]
            actual = vals[0] if vals else None
        wrong_preds = Counter((r["predicted"] or "（未给）") for r in wrong)
        dirs = _directions(wrong_preds, actual)
        info = {
            "case": cid, "actual": actual, "slots": slots,
            "observed": observed, "answered": len(answered),
            "correct": len(correct), "wrong": len(wrong),
            "unanswered": observed - len(answered) - quota_n, "quota": quota_n,
            "missing": slots - observed,
            "directions": dirs, "category": None, "majority": None,
        }
        k = len(correct)
        if observed == 0:
            info["category"] = "missing"
            result["unanswered_or_missing"].append(info)
        elif k == slots:
            info["category"] = "all_correct"
            result["all_correct"].append(info)
        elif k == 0 and len(answered) == slots:
            info["category"] = "blind"
            result["blind"].append(info)
        elif k == 0:
            info["category"] = "unanswered_or_missing"
            result["unanswered_or_missing"].append(info)
        else:
            info["category"] = "split"
            if k * 2 > slots:
                info["majority"] = "多数对"
                result["majority_correct"].append(info)
            elif k * 2 < slots:
                info["majority"] = "多数错"
                result["majority_wrong"].append(info)
            else:
                info["majority"] = "各半"
                result["half"].append(info)
            result["split"].append(info)
        result["per_case"][cid] = info
    return result


def compute_matrix(records, vendors, mode: str, ablation: str, cases, R: int,
                   actual_by_case: dict) -> list[dict]:
    """逐案例矩阵：每格 = R 次里对几次；附 3 次结果标记与共识。"""
    rows: list[dict] = []
    slots = len(vendors) * R
    for cid in cases:
        cells: dict[str, dict] = {}
        observed = answered = correct = quota_total = 0
        for vendor in vendors:
            reps = {r["repeat"]: r for r in records
                    if r["case"] == cid and r["vendor"] == vendor and r["mode"] == mode
                    and r["ablation"] == ablation and 1 <= r["repeat"] <= R}
            obs = len(reps)
            ans = sum(1 for r in reps.values() if r["answered"])
            quota = sum(1 for r in reps.values() if r.get("error_kind") == "quota")
            k = sum(1 for r in reps.values() if r["verdict_result"] == RESULT_MATCH)
            observed += obs
            answered += ans
            correct += k
            quota_total += quota
            marks, preds = [], []
            for rep in range(1, R + 1):
                rec = reps.get(rep)
                if rec is None:
                    marks.append("·")
                    preds.append(None)  # 缺失重复不算摇摆（与 vendor_repeat_stats 一致）
                elif rec.get("error_kind") == "quota":
                    marks.append("†")
                    preds.append("配额")
                elif not rec["answered"]:
                    marks.append("×")
                    preds.append("未答")
                else:
                    marks.append("●" if rec["verdict_result"] == RESULT_MATCH else "○")
                    preds.append(rec["predicted"])
            if obs == 0:
                cell = "—"
            elif ans == 0:
                cell = "未答†" if quota > 0 else "未答"
            else:
                cell = f"{k}/{R}" + ("†" if quota > 0 else "")
            cells[vendor] = {"cell": cell, "k": k, "observed": obs, "answered": ans,
                             "quota": quota, "marks": marks, "preds": preds}
        if observed == 0:
            consensus = "—"
        elif correct == slots:
            consensus = "全对"
        elif correct == 0 and answered == slots:
            consensus = "全错"
        elif answered == 0:
            consensus = "未答"
        else:
            consensus = "分裂"
        rows.append({
            "case": cid, "actual": actual_by_case.get(cid), "cells": cells,
            "consensus": consensus, "correct": correct, "answered": answered,
            "observed": observed, "quota": quota_total, "slots": slots,
        })
    return rows


def compute_error_stats(records, vendors, mode: str, ablation: str, R: int) -> dict:
    """错误分类：互斥主分类 + 规则跟随标签 + 逐环节行计数 + 摇摆。"""
    primary = {v: {ERR_OVER: 0, ERR_CONSERVATIVE: 0, ERR_DIRECTION: 0,
                   ERR_STAGE: 0, ERR_UNANSWERED: 0, ERR_QUOTA: 0, ERR_OTHER: 0} for v in vendors}
    rule = {v: {"skipped": 0, "verified": 0} for v in vendors}
    rule_rows = {v: {"skipped": 0, "verified": 0} for v in vendors}
    stage_rows = {v: {"wrong": 0, "unanswered": 0, "quota": 0, "total": 0} for v in vendors}
    correct = {v: 0 for v in vendors}
    swings: dict[str, list] = {v: [] for v in vendors}
    for r in records:
        if r["mode"] != mode or r["ablation"] != ablation or r["vendor"] not in primary:
            continue
        vendor = r["vendor"]
        cat, tags = classify_entry(r)
        if cat is None:
            correct[vendor] += 1
        else:
            primary[vendor][cat] += 1
        for tag in tags:
            key = "skipped" if tag == "SKIPPED" else "verified"
            rule[vendor][key] += 1
        if mode == "stages":
            stage_rows[vendor]["total"] += len(STAGES)
            if not r["stage_rows"]:
                if not r["answered"]:
                    if r.get("error_kind") == "quota":
                        stage_rows[vendor]["quota"] += len(STAGES)
                    else:
                        stage_rows[vendor]["unanswered"] += len(STAGES)
            else:
                for row in r["stage_rows"]:
                    res = row.get("result")
                    if res in (RESULT_MISMATCH, RESULT_OVER):
                        stage_rows[vendor]["wrong"] += 1
                    elif res == RESULT_NONE:
                        stage_rows[vendor]["unanswered"] += 1
                    if r["answered"]:
                        a, p, s = row.get("actual"), row.get("predicted"), row.get("stage")
                        if a == "SKIPPED" and p not in (None, "SKIPPED", "UNKNOWN"):
                            rule_rows[vendor]["skipped"] += 1
                        if (s == "型号一致性" and r["actual_verdict"] == "PENDING"
                                and a == "PENDING" and p in ("PASS", "FAIL")):
                            rule_rows[vendor]["verified"] += 1
    for vendor in vendors:
        vs = [r for r in records if r["vendor"] == vendor and r["mode"] == mode and r["ablation"] == ablation]
        swings[vendor] = vendor_repeat_stats(vs, R)["swings"]
    return {
        "primary": primary, "correct": correct, "rule": rule, "rule_rows": rule_rows,
        "stage_rows": stage_rows, "swings": swings,
    }


def compute_stage_accuracy(records, vendors, ablation: str = "none") -> dict:
    """逐环节模式：每个环节行的相符数 / 该厂商观测条目数（含未作答条目，未作答不计对）。"""
    out: dict[str, dict] = {}
    for vendor in vendors:
        vs = [r for r in records if r["vendor"] == vendor and r["mode"] == "stages" and r["ablation"] == ablation]
        n = len(vs)
        row = {}
        for stage in STAGES:
            ok = sum(1 for r in vs for rr in r["stage_rows"]
                     if rr.get("stage") == stage and rr.get("result") == RESULT_MATCH)
            row[stage] = {"ok": ok, "n": n}
        out[vendor] = row
    return out


ABLATION_METRICS = (
    ("fields", "fields", "两字段判决相符", "两字段模式 · 判决相符"),
    ("stages", "stage", "逐环节 stage 行相符", "逐环节模式 · 环节行相符"),
    ("stages", "stages_verdict", "逐环节合成总判决相符", "逐环节模式 · 合成总判决相符"),
)
METRIC_LABELS = {key: label for (_m, key, label, _t) in ABLATION_METRICS}
METRIC_TITLES = {key: title for (_m, key, _label, title) in ABLATION_METRICS}


def _ablation_cell(records, vendor: str, mode: str, metric: str, ablation: str,
                   common: set[str], match_repeats: int) -> dict:
    rs = [r for r in records if r["vendor"] == vendor and r["mode"] == mode and r["ablation"] == ablation
          and r["case"] in common and r["repeat"] <= match_repeats]
    entries = len(rs)
    quota = sum(1 for r in rs if r.get("error_kind") == "quota")
    unanswered = sum(1 for r in rs if not r["answered"] and r.get("error_kind") != "quota")
    if metric == "fields_verdict":
        k = sum(1 for r in rs if r["verdict_result"] == RESULT_MATCH)
        n = entries
    elif metric == "stage":
        k = sum(1 for r in rs for row in r["stage_rows"] if row.get("result") == RESULT_MATCH)
        n = entries * len(STAGES)
    else:
        k = sum(1 for r in rs if r["verdict_result"] == RESULT_MATCH)
        n = entries
    return {"k": k, "n": n, "entries": entries, "quota": quota, "unanswered": unanswered,
            "rate": (k / n) if n else None}


def compute_ablation(records, vendors, gate_cases, R_full: int, R_ne: int) -> dict | None:
    """消融面板：共同 20 门禁子集，匹配重复次数 R_match = min(R_full, R_ne)。

    只取每个臂里 repeat ∈ [1, R_match] 的条目：完整证据第 3 次重复不进本面板。
    """
    ne_recs = [r for r in records if r["ablation"] == "no-evidence"]
    if not ne_recs:
        return None
    full_recs = [r for r in records if r["ablation"] == "none"]
    full_cases = {r["case"] for r in full_recs}
    ne_cases = {r["case"] for r in ne_recs}
    common_list = [c for c in gate_cases if c in full_cases and c in ne_cases]
    if not common_list:
        common_list = sorted(full_cases & ne_cases)
    if not common_list:
        return None
    common = set(common_list)
    full_rep = max([r["repeat"] for r in full_recs if r["case"] in common], default=0)
    ne_rep = max([r["repeat"] for r in ne_recs if r["case"] in common], default=0)
    if full_rep == 0 or ne_rep == 0:
        return None
    match = min(full_rep, ne_rep)
    rows: dict[str, dict] = {}
    cells: list[dict] = []
    inapplicable: dict[str, dict] = {}
    for vendor in vendors:
        all_ne = [r for r in ne_recs if r["vendor"] == vendor]
        all_full = [r for r in full_recs if r["vendor"] == vendor]
        q_full = sum(1 for r in records if r["vendor"] == vendor and r["ablation"] == "none"
                     and r["case"] in common and r["repeat"] <= match and r.get("error_kind") == "quota")
        q_ne = sum(1 for r in records if r["vendor"] == vendor and r["ablation"] == "no-evidence"
                   and r["case"] in common and r["repeat"] <= match and r.get("error_kind") == "quota")
        ne_valid = sum(1 for r in ne_recs if r["vendor"] == vendor and r["case"] in common
                       and r["repeat"] <= match and r["answered"])
        applicable = (q_full == 0 and q_ne == 0 and ne_valid > 0)
        reason_parts = []
        if q_ne:
            reason_parts.append(f"无证据组 {q_ne} 条配额/服务不可用")
        if q_full:
            reason_parts.append(f"完整组 {q_full} 条配额/服务不可用")
        if ne_valid == 0 and not q_ne:
            reason_parts.append("无证据组没有有效作答")
        reason = "；".join(reason_parts) or ("无配额中断" if applicable else "无可比较数据")
        inapplicable[vendor] = {
            "applicable": applicable, "reason": reason,
            "q_full": q_full, "q_ne": q_ne,
            "ne_all": len(all_ne),
            "ne_all_quota": sum(1 for r in all_ne if r.get("error_kind") == "quota"),
            "full_all": len(all_full),
            "full_all_quota": sum(1 for r in all_full if r.get("error_kind") == "quota"),
            "ne_valid": ne_valid,
        }
        vrow = {}
        for mode, metric, _label, _title in ABLATION_METRICS:
            full = _ablation_cell(records, vendor, mode, metric, "none", common, match)
            ne = _ablation_cell(records, vendor, mode, metric, "no-evidence", common, match)
            delta = None
            if applicable and full["rate"] is not None and ne["rate"] is not None:
                delta = round((ne["rate"] - full["rate"]) * 100, 1)
            vrow[metric] = {"full": full, "ne": ne, "delta": delta,
                            "applicable": applicable, "reason": reason}
            if applicable:
                cells.append({"vendor": vendor, "metric": metric, "delta": delta,
                              "full": full, "ne": ne})
        rows[vendor] = vrow
    ranked = sorted([c for c in cells if c["delta"] is not None],
                    key=lambda c: (-abs(c["delta"]),
                                   [k for _m, k, _l, _t in ABLATION_METRICS].index(c["metric"]),
                                   vendors.index(c["vendor"])))
    return {
        "common_cases": common_list, "n_cases": len(common_list),
        "full_repeats": full_rep, "ne_repeats": ne_rep, "match_repeats": match,
        "rows": rows, "cells": cells, "top": ranked[:2],
        "inapplicable": inapplicable,
        "applicable_vendors": [v for v in vendors if inapplicable[v]["applicable"]],
        "excluded_vendors": [v for v in vendors if not inapplicable[v]["applicable"]],
        "entries_per_arm": len(common_list) * match,
        "stage_rows_per_arm": len(common_list) * match * len(STAGES),
    }


# ====================================================================== 渲染：口径与元信息

def _sources(ctx: dict) -> dict:
    gate = ctx["gate_cases"]
    variant = ctx["variant_cases"]
    return {"gate": len(gate), "variant": len(variant)}


def _verdict_dist(ctx: dict) -> tuple[int, int, int, int]:
    counts = Counter(ctx["actual_by_case"].get(c) for c in ctx["case_order"])
    return counts.get("PASS", 0), counts.get("FAIL", 0), counts.get("PENDING", 0), sum(
        1 for c in ctx["case_order"] if not ctx["actual_by_case"].get(c))


def _vendor_models(ctx: dict) -> dict[str, list[str]]:
    out: dict[str, set[str]] = {}
    for r in ctx["records"]:
        if r["model"]:
            out.setdefault(r["vendor"], set()).add(model_display(r["model"]))
    return {k: sorted(v) for k, v in out.items()}


def render_meta(ctx: dict, now: str) -> list[str]:
    meta = ctx["meta"]
    records = ctx["records"]
    sources = _sources(ctx)
    pass_n, fail_n, pend_n, unknown_n = _verdict_dist(ctx)
    vendor_models = _vendor_models(ctx)
    error_n = len(ctx["errors"])
    quota_n = ctx.get("quota_total", 0)
    model_unanswered_n = ctx.get("model_unanswered_total", sum(1 for r in records if not r["answered"]))
    model_error_n = len(ctx.get("model_errors", []))
    n_full = sum(1 for r in records if r["ablation"] == "none")
    n_ne = sum(1 for r in records if r["ablation"] == "no-evidence")
    n_fields = sum(1 for r in records if r["mode"] == "fields")
    n_stages = sum(1 for r in records if r["mode"] == "stages")

    ledger_disp = _rel(ctx["ledger_path"]) if ctx.get("ledger_path") else "—"
    generated_at = ctx.get("generated_at") or "—"
    run_json = ctx.get("run_json") or {}
    meta_bits = []
    if meta.get("tag"):
        meta_bits.append(f"tag={meta.get('tag')}")
    if meta.get("cases_dir"):
        meta_bits.append(f"cases_dir={meta.get('cases_dir')}")
    if meta.get("ablations"):
        meta_bits.append("ablations=" + "/".join(str(a) for a in meta["ablations"]))
    if run_json.get("label"):
        meta_bits.append(f"run.json label={run_json.get('label')}")
    if run_json.get("argv"):
        meta_bits.append("argv=" + _trim(" ".join(str(x) for x in run_json["argv"]), 150))
    meta_line = "；".join(meta_bits) if meta_bits else "—"

    lines = [
        "# 模型评测报告（EVAL）", "",
        "> 由 `python tools/eval_report.py --run <run>` 从 `<run>/ledger.json` 生成，**不要手改数字**。",
        f"> 数据：`{ledger_disp}`；ledger generated_at：`{generated_at}`；报告生成：`{now}`（UTC）。", "",
    ]
    if not ctx["is_eval"]:
        lines += [
            "> **旧式单次 run 降级**：ledger 没有 meta / mode / repeat / ablation（以及旧条的 usage、latency 等）；",
            "> 模式按 comparison 形状推断，repeat=1、ablation=none；缺失统计写「—」，不补 0；不参与 1,280 条核对。", "",
        ]
    lines += ["## 0. 口径与元信息", ""]
    src_note = "按案例目录/命名推断" if ctx["source_inferred"] else "按 `eval_cases/<id>/case.json` 的 `eval.kind`"
    case_cell = f"{len(ctx['case_order'])}（门禁 {sources['gate']} / 变体 {sources['variant']}；来源：{src_note}）"
    if ctx["is_eval"]:
        if any(r["ablation"] == "no-evidence" for r in records):
            r_cell = f"完整证据 {ctx['R_full']} 次/案/家/模式；无证据 {ctx['R_ne']} 次/案/家/模式"
        else:
            r_cell = f"完整证据 {ctx['R_full']} 次/案/家/模式（本次未含无证据）"
    else:
        r_cell = "1 次（旧式单次）"
    modes_cell = "、".join(MODE_FULL[m] for m in ctx["modes_observed"]) if ctx["modes_observed"] else "—"
    if ctx["is_eval"] and len(ctx["modes_observed"]) < 2:
        missing_modes = [MODE_LABELS[m] for m in ("fields", "stages") if m not in ctx["modes_observed"]]
        modes_cell += f"（缺：{'、'.join(missing_modes)}）"
    ne_recs = [r for r in records if r["ablation"] == "no-evidence"]
    if ne_recs:
        ne_cases = sorted({r["case"] for r in ne_recs})
        ne_cell = (f"无证据（no-evidence）：去掉 ELF 段表与引脚能力；{len(ne_cases)} 案"
                   f"（门禁子集）、{ctx['R_ne']} 次重复；对照 = 完整证据前 {min(ctx['R_full'], ctx['R_ne'])} 次重复")
    else:
        ne_cell = "本次 run 未包含无证据消融（—）"
    temps = []
    for vendor in ctx["vendors"]:
        if vendor in VENDOR_TEMPERATURE:
            temps.append(f"{vlabel(vendor)} {VENDOR_TEMPERATURE[vendor]}")
        else:
            temps.append(f"{vlabel(vendor)} —")
    temp_cell = " / ".join(temps) if temps else TEMP_NOTE
    temp_cell += "（Kimi 只支持 1；跨厂商比较留意温度混杂）"

    vm_bits = []
    for vendor in ctx["vendors"]:
        models = vendor_models.get(vendor)
        vm_bits.append(f"{vlabel(vendor)}（{'/'.join(models) if models else '—'}）")
    verdict_cell = f"PASS {pass_n} / FAIL {fail_n} / PENDING {pend_n}"
    if unknown_n:
        verdict_cell += f" / 未知 {unknown_n}"
    calls_cell = (f"{len(records)} 条（完整 {n_full} / 无证据 {n_ne}；两字段 {n_fields} / 逐环节 {n_stages}）；"
                  f"失败（error 非空）{error_n} 条（配额/服务不可用 {quota_n}、模型侧 error {model_error_n}）；"
                  f"未作答/超时（模型侧）{model_unanswered_n} 条（其中 error 非空 {model_error_n}、"
                  f"error 为空但 UNKNOWN/缺字段 {len(ctx['unanswered_no_error'])}）、配额/服务不可用 {quota_n} 条")

    lines += md_table(["项", "值"], [
        ["数据目录", f"`{_rel(ctx['run_dir']) if ctx.get('run_dir') else '—'}`（{meta_line}）"],
        ["案例数", case_cell],
        ["真实判决分布", verdict_cell + "（ground truth = 门禁 `tools/gate.py` 输出）"],
        ["厂商 / 模型", "、".join(vm_bits) if vm_bits else "—"],
        ["重复", r_cell],
        ["模式", modes_cell],
        ["消融", ne_cell],
        ["温度", temp_cell],
        ["调用总数", calls_cell],
        ["生成", f"ledger generated_at `{generated_at}`；报告生成 `{now}`（UTC）"],
    ])
    lines += [
        "",
        "**同源偏差声明**：本评测的 ground truth 是门禁 `tools/gate.py` 的输出，只回答「模型能否复现门禁判决」，"
        "**不证明门禁本身正确**；反方向（门禁错、模型对）不在本评测里测。门禁的正确性靠变异自证、复验、修复与"
        "手册页码证明。**本报告不做排名**；比较请看 95% CI 与错误类型（40 案时 Wilson 95% CI 约 ±8 个百分点）。",
        "",
        "**符号与口径**（全篇一致）：",
        "- 判决相符：`comparison.verdict.result == 相符`；模型侧失败/空响应/UNKNOWN 计「未作答/超时」，"
        "**不进分子、进分母**（n = 观测条目数），不补 0。",
        ("- **配额/服务不可用**（`error` 含 `HTTP 429` / 配额耗尽 / 余额不足，服务侧）单独计数："
         "不是模型能力或超时，**不计为模型答错**，不计入规则跟随与重复摇摆；含配额中断的厂商标 `†`，"
         "不参与「差异」高亮与消融 Δ，另给仅参考的已作答子集（§1.4）。"
         if quota_n else
         "- **服务侧不可用**（`error` 含 `HTTP 429` / 配额耗尽 / 余额不足）本次 0 条；若出现则单列计数、"
         "不计为模型答错、不计入规则跟随与重复摇摆，也不参与「差异」高亮与消融 Δ。"),
        "- 决定环节相符（两字段）：`comparison.stage.result == 相符`；分母同 n（未作答/配额不计对）。",
        "- 环节相符（逐环节）：8 个环节行中 `result == 相符` 的行数 / `n × 8`。",
        "- 过度自信 = 预测 PASS 而门禁 FAIL/PENDING；保守 = 预测 PENDING/FAIL 而门禁 PASS；"
        "方向错 = FAIL ↔ PENDING。逐环节模式的过度自信/保守按**合成总判决**算。",
        "- 重复一致率 = 该案 R 次全部作答且预测判决完全相同的案例数 / 该组观测到的案例数（满量 40）；"
        "重复摇摆 = 已观测预测序列不全同（含模型侧未答混入；全未作答不算摇摆；**配额中断不参与摇摆判定**）。",
        "- Wilson 95% CI：z = 1.96，n = 0 写「—」。时延 p50/p95：线性插值（R-7），单位 ms；"
        "只统计有 `latency_ms` 的条目。",
        "- token 均值/峰值：只统计有 `usage` 的条目（`usage` 取最后一次有响应的 attempt，不累加；"
        "失败条目若带 usage 也计入——那是实际消耗；"
        "OpenAI `total_tokens` 或 `prompt+completion`；Anthropic `input+output`）；缺失写「—」，不补 0；均值取整显示。",
        "- 高亮：加粗 = 每张主表最多 3 处，只标「危险（过度自信）/ 异常（模型侧未作答/超时）/ "
        "差异（无配额中断的完整厂商间判决相符率最大落差，阈值 5pp）」；不用装饰色。",
        "",
    ]
    return lines


# ====================================================================== 渲染：主表

def compute_answered_subset(records, vendors, mode: str, ablation: str = "none") -> dict:
    """只统计「实际作答」条目（排除配额/服务不可用与模型侧未作答）——仅参考子集。"""
    out: dict[str, dict] = {}
    for vendor in vendors:
        vs = [r for r in records if r["vendor"] == vendor and r["mode"] == mode
              and r["ablation"] == ablation and r["answered"]]
        n = len(vs)
        matched = sum(1 for r in vs if r["verdict_result"] == RESULT_MATCH)
        over = sum(1 for r in vs if r["verdict_result"] == RESULT_OVER)
        conservative = sum(1 for r in vs if r["verdict_result"] == RESULT_MISMATCH
                           and r["predicted"] in ("FAIL", "PENDING") and r["actual_verdict"] == "PASS")
        if mode == "fields":
            stage_n = n
            stage_ok = sum(1 for r in vs if r["stage_result"] == RESULT_MATCH)
        else:
            stage_n = n * len(STAGES)
            stage_ok = sum(1 for r in vs for row in r["stage_rows"] if row.get("result") == RESULT_MATCH)
        out[vendor] = {"n": n, "matched": matched, "rate": (matched / n) if n else None,
                       "ci": wilson(matched, n), "over": over, "conservative": conservative,
                       "stage_ok": stage_ok, "stage_n": stage_n,
                       "stage_rate": (stage_ok / stage_n) if stage_n else None}
    return out


def _main_table_rows(stats: dict, vendors, picks_map: set[tuple[str, str]], mode: str,
                     quota_vendors: set[str] | None = None) -> list[list[str]]:
    quota_vendors = quota_vendors or set()

    def b(text: str, vendor: str, field: str) -> str:
        return f"**{text}**" if (vendor, field) in picks_map else text

    rows = []
    for vendor in vendors:
        s = stats[vendor]
        name = f"{vlabel(vendor)}{'†' if vendor in quota_vendors else ''}（{s['model']}）"
        if s["n"] == 0:
            rows.append([name, "0"] + ["—"] * 10)
            continue
        if s["single"]:
            consistency = "—（单次）"
        else:
            consistency = fmt_rate(s["consistent"], s["cases"])
        if mode == "fields":
            rate_cell = b(fmt_rate_ci(s["matched"], s["n"]), vendor, "rate")
            stage_cell = fmt_rate(s["stage_ok"], s["stage_n"])
        else:
            rate_cell = b(fmt_rate_ci(s["matched"], s["n"]), vendor, "rate")
            stage_cell = fmt_rate(s["stage_ok"], s["stage_n"])
        rows.append([
            name,
            str(s["n"]),
            f"{s['matched']}/{s['n']}",
            rate_cell,
            stage_cell,
            b(str(s["over"]), vendor, "over"),
            str(s["conservative"]),
            b(str(s["unanswered"]), vendor, "unanswered"),
            str(s["quota"]),
            consistency,
            fmt_latency(s["latency"]),
            fmt_tokens(s["tokens"]),
        ])
    return rows


FIELDS_HEADERS = ["厂商（模型）", "n", "判决相符 k/n", "判决相符率（95% CI）", "决定环节相符",
                  "过度自信", "保守", "未作答/超时", "配额/服务不可用", "重复一致率",
                  "时延 p50 / p95（ms）", "token 均值 / 峰值"]
STAGES_HEADERS = ["厂商（模型）", "n", "合成总判决相符 k/n", "合成总判决相符率（95% CI）",
                  "环节相符（stage 行）", "过度自信", "保守", "未作答/超时", "配额/服务不可用",
                  "重复一致率", "时延 p50 / p95（ms）", "token 均值 / 峰值"]


def render_main(ctx: dict) -> list[str]:
    records = ctx["records"]
    vendors = ctx["vendors"]
    primary = ctx["mode"]
    quota_any = ctx.get("quota_total", 0) > 0
    model_unanswered_any = any(
        not r["answered"] for r in records if r.get("ablation") == "none")
    scope_note = (
        "含配额中断的厂商行标 `†`。**主比较以无配额中断的 DeepSeek / GLM / MiniMax 三家完整数据为主**；"
        "Kimi 行标 `†`，仅列观测口径与已作答子集（§1.4）参考，不与完整三家直接比较。"
        if quota_any else
        "本次无配额/服务不可用条目，四家均无配额缺口"
        + ("（模型侧未作答仍计入分母，已作答子集见 §1.4）" if model_unanswered_any else "")
        + "；主比较按四家口径。"
    )
    lines = ["## 1. 主表（完整证据，ablation = none）", "",
             "两字段模式看「模型自己写总判决 + 决定环节」；逐环节模式只问 8 个环节，"
             "**总判决由工具按 gate 规则合成**。n = 该厂商该模式观测条目数（满量 120 = 40 案 × 3 次）；"
             "失败/空响应进 n、不进分子。",
             "「未作答/超时」只计**模型侧**（空响应/超时/解析失败/UNKNOWN）；"
             "「配额/服务不可用」= 服务侧（HTTP 429 / 配额耗尽 / 余额不足），**不计为模型答错**，"
             "也不计入规则跟随与重复摇摆；" + scope_note, ""]

    for mode in ("fields", "stages"):
        title = "### 1.1 两字段模式（verdict + deciding_stage）" if mode == "fields" else \
                "### 1.2 逐环节模式（8 个环节 + 工具合成总判决）"
        lines += [title, ""]
        recs = subset_records(records, mode, "none")
        if not recs:
            lines += ["本次 run 没有该模式数据（—）。", ""]
            continue
        stats = compute_mode_stats(records, vendors, mode, "none", ctx["R_full"])
        quota_vendors = {v for v in vendors if stats[v].get("quota")}
        picks, diff = select_highlights(stats, vendors)
        picks_map = highlight_picks_map(picks)
        headers = FIELDS_HEADERS if mode == "fields" else STAGES_HEADERS
        lines += md_table(headers, _main_table_rows(stats, vendors, picks_map, mode, quota_vendors))
        lines += ["", highlight_note(picks, diff, stats), ""]
        for vendor in vendors:
            if vendor in quota_vendors:
                s = stats[vendor]
                lines.append(
                    f"† **{vlabel(vendor)}**（{MODE_LABELS[mode]}）：n={s['n']} 中配额/服务不可用 "
                    f"{s['quota']} 条（HTTP 429/余额不足，服务侧）、模型侧未作答/超时 {s['unanswered']} 条、"
                    f"有效作答 {s['answered']} 条；n 含配额中断，**不可与完整三家直接比较**，"
                    "仅参考的已作答子集见 §1.4。")
        if any(v in quota_vendors for v in vendors):
            lines.append("")
        if mode == "stages":
            stage_quota_note = (
                "（未作答与配额中断条目的 8 行均不计对）；配额中断不是模型答错，不补 0。"
                if quota_any else
                "（未作答条目的 8 行均不计对）；未作答不是模型答错，不补 0。"
            )
            lines += ["注：逐环节模式的「过度自信/保守」按工具合成后的总判决计；"
                      "环节行相符的分母是 `n × 8`" + stage_quota_note +
                      "逐环节的「未作答/超时」含空响应与答非所问（如返回两字段 JSON 而缺 `stages`，"
                      "`error` 为空但按未作答计）；这类非 error 未作答共 "
                      f"{len(ctx['unanswered_no_error'])} 条，明细见 §7.1 与附录 C。", ""]

    # 主表 † 汇总脚注（跨两模式）
    quota_vendors_all_main = [v for v in vendors if (ctx.get("quota_by_vendor") or {}).get(v)]
    if quota_vendors_all_main:
        foot_bits = []
        for vendor in quota_vendors_all_main:
            full_v = [r for r in records if r["vendor"] == vendor and r["ablation"] == "none"]
            if not full_v:
                continue
            q = sum(1 for r in full_v if r.get("error_kind") == "quota")
            u_model = sum(1 for r in full_v if not r["answered"] and r.get("error_kind") != "quota")
            valid = sum(1 for r in full_v if r["answered"])
            per_mode = []
            for mode in ("fields", "stages"):
                sub = [r for r in full_v if r["mode"] == mode]
                if sub:
                    per_mode.append(f"{MODE_LABELS[mode]} 配额 {sum(1 for r in sub if r.get('error_kind') == 'quota')}"
                                    f"/空响应 {sum(1 for r in sub if not r['answered'] and r.get('error_kind') != 'quota')}"
                                    f"/有效 {sum(1 for r in sub if r['answered'])}（n={len(sub)}）")
            foot_bits.append(f"**{vlabel(vendor)}** 完整证据 {len(full_v)} 条中配额中断 {q} 条、模型侧未答 {u_model} 条、"
                             f"有效 {valid} 条（{'；'.join(per_mode)}）")
        lines += ["**主表 † 汇总**：" + "；".join(foot_bits) + "。n 含配额中断，**不可与完整三家直接比较**；"
                  "已作答子集（仅参考）见 §1.4。", ""]

    # 1.3 分维度（两字段）
    lines += ["### 1.3 分维度：按真实判决与来源（两字段模式，完整证据）", ""]
    f_recs = subset_records(records, "fields", "none")
    if not f_recs:
        lines += ["本次 run 没有两字段模式数据（—）。", ""]
    else:
        strata = compute_strata(records, vendors, ctx["case_kinds"], "fields", "none")
        rows = []
        for vendor in vendors:
            row = [vendor_display(ctx, vendor)]
            for key in ("PASS", "FAIL", "PENDING", "gate", "variant"):
                k, n = strata[vendor].get(key, (0, 0))
                row.append(fmt_rate(k, n) if n else "—")
            rows.append(row)
        lines += md_table(["厂商", "真实 PASS", "真实 FAIL", "真实 PENDING", "门禁案例", "变体案例"], rows)
        lines += ["", "注：每格 = 相符数/该层条目数；`—` = 该层没有条目。分层样本更小，"
                      "只看方向（如 PENDING 是否系统性更难），不要据此下强结论。", ""]

    # 1.4 有未作答厂商的已作答子集（仅参考；模型侧未答与配额都排除）
    unanswered_vendors = []
    for vendor in vendors:
        full_v = [r for r in records if r["vendor"] == vendor and r.get("ablation") == "none"]
        if any(not r["answered"] for r in full_v):
            unanswered_vendors.append(vendor)
    if unanswered_vendors:
        lines += ["### 1.4 有未作答厂商的已作答子集（仅参考；样本不同，不可与完整厂家直接比较）", ""]
        sub_rows = []
        for vendor in unanswered_vendors:
            for mode in ("fields", "stages"):
                if not subset_records(records, mode, "none"):
                    continue
                sub = compute_answered_subset(records, [vendor], mode, "none")[vendor]
                full_stats = compute_mode_stats(records, [vendor], mode, "none", ctx["R_full"])[vendor]
                if sub["n"] == 0:
                    continue
                stage_label = "决定环节" if mode == "fields" else "环节行"
                stage_val = fmt_rate(sub["stage_ok"], sub["stage_n"])
                sub_rows.append([
                    vendor_display(ctx, vendor), MODE_LABELS[mode], str(sub["n"]),
                    fmt_rate_ci(sub["matched"], sub["n"]),
                    f"{stage_label} {stage_val}",
                    str(sub["over"]), str(sub["conservative"]),
                    f"{full_stats['unanswered']} 空响应 / {full_stats['quota']} 配额",
                ])
        if sub_rows:
            lines += md_table(["厂商", "模式", "n（已作答）", "判决相符 k/n（率，95% CI）",
                               "决定环节 / 环节行相符", "过度自信", "保守",
                               "未计入 n：模型侧未答 / 配额"], sub_rows)
            lines += ["", "注：子集只统计该厂商**实际作答**的条目（已排除 HTTP 429 配额中断与模型侧未作答）；"
                          "两字段 n 与逐环节 n 不同，不能与完整厂商直接比较，也不用于排名或消融 Δ。", ""]
    return lines


# ====================================================================== 渲染：共同点

def _case_short(info: dict) -> str:
    actual = info.get("actual") or "—"
    return f"{info['case']}（实际 {actual}）"


def _blind_brief(info: dict) -> str:
    actual = info.get("actual") or "—"
    dirs = info.get("directions") or []
    if dirs:
        top = dirs[0]
        return f"{info['case']}（{actual} → {top['predicted']}）"
    return info["case"]


def _brief_list(cases: list, fmt, limit: int = 12) -> str:
    if not cases:
        return "—"
    if len(cases) <= limit:
        return "、".join(fmt(x) for x in cases)
    return "、".join(fmt(x) for x in cases[:limit]) + f" …（共 {len(cases)} 例）"


def render_common(ctx: dict) -> list[str]:
    records = ctx["records"]
    vendors = ctx["vendors"]
    primary = ctx["mode"]
    R = ctx["R_full"]
    lines = [f"## 2. 共同点面板（{MODE_LABELS[primary]}，完整证据）", ""]
    recs = subset_records(records, primary, "none")
    if not recs:
        return lines + ["本次 run 没有可用数据（—）。", ""]
    cp = compute_common_points(records, vendors, primary, "none", ctx["case_order"], R, ctx["actual_by_case"])
    slots = cp["slots"]
    not_counted = ("未作答与配额中断（†）均不计对" if ctx.get("quota_total", 0) > 0
                   else "未作答不计对")
    lines += [
        f"> **定义**：**共同盲区** = 同一案例，所有厂商 × 所有重复都判错（0/{slots}），且门禁判对"
        "（ground truth = gate）；它不是「模型发现了门禁没发现的东西」——反方向不在本评测里测（同源偏差，见 §0）。",
        "> 「盲区」也不自动等于模型能力差：要按主导错误方向分因（保守 / 过度自信 / 方向错 / 环节错 / 规则跟随 / 未作答），"
        "先改题面规则再重测，看盲区是否关闭。",
        f"> 计数范围：{len(vendors)} 家 × {R} 次 = {slots} 次/案；全对 = {slots}/{slots}；"
        f"分裂 = 1–{max(slots - 1, 1)}/{slots}（多数对 = 对 > 错、多数错 = 对 < 错、各半 = 对 = 错）；"
        + not_counted + "。", "",
    ]

    blind_cases = _brief_list(cp["blind"], _blind_brief)
    all_cases = _brief_list(cp["all_correct"], _case_short)
    split_n = len(cp["split"])
    split_brief = (f"多数对 {len(cp['majority_correct'])} / 多数错 {len(cp['majority_wrong'])} / "
                   f"各半 {len(cp['half'])}") if split_n else "—"
    um_cases = _brief_list(cp["unanswered_or_missing"],
                           lambda x: f"{x['case']}（{x['correct']}/{slots}）")
    lines += md_table(["类别", "案例数", "案例"], [
        [f"全对（{slots}/{slots}）", str(len(cp["all_correct"])), all_cases],
        [f"共同盲区（0/{slots}，全判错）", str(len(cp["blind"])), blind_cases],
        [f"分裂（1–{max(slots - 1, 1)}/{slots}）", str(split_n), split_brief],
        ["含未作答 / 数据缺失", str(len(cp["unanswered_or_missing"])), um_cases],
    ])
    lines.append("")
    if cp["all_correct"]:
        lines.append("- **全对（不区分模型）**：" + "、".join(_case_short(x) for x in cp["all_correct"]))
    else:
        lines.append("- **全对**：无")
    if cp["blind"]:
        lines.append("- **共同盲区**：")
        for info in cp["blind"]:
            actual = info.get("actual") or "—"
            top = info["directions"][0] if info["directions"] else None
            dom = f"{top['actual']} → {top['predicted']}" if top else "—"
            detail = _format_directions(info["directions"])
            lines.append(f"  - {info['case']}（实际 {actual} → 预测 {top['predicted'] if top else '—'}，"
                         f"{info['correct']}/{slots}；主导方向 {dom}；全部：{detail}）")
    else:
        lines.append("- **共同盲区**：无（没有 0/" + str(slots) + " 且全部作答判错的案例）")
    if cp["split"]:
        lines.append(f"- **分裂（{split_n} 例）**：")
        for label, items in (("多数对", cp["majority_correct"]), ("多数错", cp["majority_wrong"]), ("各半", cp["half"])):
            if items:
                bits = []
                for info in items:
                    text = f"{info['case']}（{info['correct']}/{slots}，实际 {info.get('actual') or '—'}"
                    if label != "多数对" and info["directions"]:
                        text += f"；主导方向 {_format_directions(info['directions'])}"
                    text += "）"
                    bits.append(text)
                lines.append(f"  - {label}（{len(items)}）：" + "、".join(bits))
            else:
                lines.append(f"  - {label}：无")
    else:
        lines.append("- **分裂**：无")
    if cp["unanswered_or_missing"]:
        lines.append("- **含未作答 / 数据缺失**：" + "、".join(
            f"{x['case']}（对 {x['correct']}/{slots}，模型侧未答 {x['unanswered']}，"
            f"配额 {x.get('quota', 0)}，缺 {x['missing']}）"
            for x in cp["unanswered_or_missing"]))
    lines.append("")

    # 配额中断的影响 + 去掉配额厂商的三家补充
    quota_vendors = [v for v in vendors if (ctx.get("quota_by_vendor") or {}).get(v)]
    if quota_vendors:
        complete_vendors = [v for v in vendors if v not in quota_vendors]
        affected = []
        for cid in ctx["case_order"]:
            if any(r["case"] == cid and r["mode"] == primary and r["ablation"] == "none"
                   and r["vendor"] in quota_vendors and r.get("error_kind") == "quota" for r in records):
                affected.append(cid)
        quota_names = "/".join(vlabel(v) for v in quota_vendors)
        gkq = any(c.startswith(("case_g", "case_k", "case_q", "var_g", "var_k", "var_q")) for c in affected)
        lines.append(f"- **配额中断对四家口径的影响**：{quota_names} 的 HTTP 429 配额中断使以下案例的 "
                     f"{quota_names} 格缺失/未答（计未答、不计对）："
                     + ("、".join(affected) if affected else "无")
                     + ("（含 G/K/Q 系）" if gkq else "")
                     + "。这些案例在四家口径下不会判为「全对 / 共同盲区」；下面给出剔除配额中断厂商后的稳健性补充。")
        if complete_vendors and len(complete_vendors) < len(vendors):
            cp3 = compute_common_points(records, complete_vendors, primary, "none",
                                        ctx["case_order"], R, ctx["actual_by_case"])
            slots3 = cp3["slots"]
            names3 = "/".join(vlabel(v) for v in complete_vendors)
            lines += ["", f"#### 2.1 去配额中断厂商的三家补充（{names3}，{len(complete_vendors)} 家 × {R} 次 = {slots3} 次/案）", "",
                      f"> 仅作稳健性补充：从四家口径中去掉 {quota_names}（配额 429）；"
                      "主表与主共同点面板仍按四家口径。", ""]
            blind3 = _brief_list(cp3["blind"], _blind_brief)
            all3 = _brief_list(cp3["all_correct"], _case_short)
            split3 = len(cp3["split"])
            split3_brief = (f"多数对 {len(cp3['majority_correct'])} / 多数错 {len(cp3['majority_wrong'])} / "
                            f"各半 {len(cp3['half'])}") if split3 else "—"
            um3 = _brief_list(cp3["unanswered_or_missing"],
                              lambda x: f"{x['case']}（{x['correct']}/{slots3}）")
            lines += md_table(["类别", "案例数", "案例"], [
                [f"全对（{slots3}/{slots3}）", str(len(cp3["all_correct"])), all3],
                [f"共同盲区（0/{slots3}，全判错）", str(len(cp3["blind"])), blind3],
                [f"分裂（1–{max(slots3 - 1, 1)}/{slots3}）", str(split3), split3_brief],
                ["含未作答 / 数据缺失", str(len(cp3["unanswered_or_missing"])), um3],
            ])
            lines.append("")
            if cp3["blind"]:
                for info in cp3["blind"]:
                    top = info["directions"][0] if info["directions"] else None
                    lines.append(f"  - 三家共同盲区：{info['case']}（实际 {info.get('actual') or '—'} → "
                                 f"预测 {top['predicted'] if top else '—'}，{info['correct']}/{slots3}；"
                                 f"{_format_directions(info['directions'])}）")
                if not cp["blind"]:
                    lines.append("  - 读法：四家口径下没有「全部作答且全错」的案例；上列案例因 Kimi 配额中断（缺格）"
                                 "在四家口径落入「含未作答 / 分裂」，剔除 Kimi 后暴露为三家共同盲区——"
                                 "属「被配额中断掩盖的共同盲区」，不是模型发现了门禁没发现的问题。")
            else:
                lines.append("- 三家共同盲区：无")
            if cp3["majority_wrong"]:
                bits = []
                for info in cp3["majority_wrong"]:
                    bits.append(f"{info['case']}（{info['correct']}/{slots3}，实际 {info.get('actual') or '—'}"
                                + (f"；主导方向 {_format_directions(info['directions'])}" if info["directions"] else "")
                                + "）")
                lines.append("- 三家多数错：" + "、".join(bits))
            if cp3["half"]:
                lines.append("- 三家各半：" + "、".join(f"{x['case']}（{x['correct']}/{slots3}）" for x in cp3["half"]))
            other_mode = "stages" if primary == "fields" else "fields"
            if subset_records(records, other_mode, "none"):
                cp3o = compute_common_points(records, complete_vendors, other_mode, "none",
                                             ctx["case_order"], R, ctx["actual_by_case"])
                lines.append(f"- {MODE_LABELS[other_mode]}（合成总判决）三家口径：全对 {len(cp3o['all_correct'])}；"
                             f"共同盲区 {len(cp3o['blind'])}（{'、'.join(_blind_brief(x) for x in cp3o['blind']) or '无'}）；"
                             f"分裂 {len(cp3o['split'])}（多数对 {len(cp3o['majority_correct'])} / "
                             f"多数错 {len(cp3o['majority_wrong'])} / 各半 {len(cp3o['half'])}）；"
                             f"含未作答/缺失 {len(cp3o['unanswered_or_missing'])}。")
            lines.append("")

    # 另一模式补充（逐环节共同盲区计数）
    other = "stages" if primary == "fields" else "fields"
    other_recs = subset_records(records, other, "none")
    lines.append(f"**{MODE_LABELS[other]}模式补充**（合成总判决口径；仅计数与清单）：")
    if not other_recs:
        lines.append("- 本次 run 未包含该模式（—）")
    else:
        cp2 = compute_common_points(records, vendors, other, "none", ctx["case_order"], R, ctx["actual_by_case"])
        blind2 = "、".join(_blind_brief(x) for x in cp2["blind"]) or "无"
        lines.append(
            f"- 全对 {len(cp2['all_correct'])} 例；共同盲区 {len(cp2['blind'])} 例（{blind2}）；"
            f"分裂 {len(cp2['split'])} 例（多数对 {len(cp2['majority_correct'])} / 多数错 {len(cp2['majority_wrong'])} / "
            f"各半 {len(cp2['half'])}）；含未作答/缺失 {len(cp2['unanswered_or_missing'])} 例。")
        if cp2["blind"]:
            for info in cp2["blind"]:
                lines.append(f"  - {info['case']}：" + _format_directions(info["directions"]))
    lines.append("")
    return lines


# ====================================================================== 渲染：矩阵

def _matrix_table(rows: list[dict], vendors, R: int, ctx: dict | None = None) -> list[str]:
    headers = ["案例"] + [vendor_display(ctx, v) if ctx else vlabel(v) for v in vendors] + ["实际判决", "共识"]
    body = []
    for row in rows:
        cells = [row["cells"][v]["cell"] for v in vendors]
        body.append([row["case"]] + cells + [row["actual"] or "—", row["consensus"]])
    return md_table(headers, body)


def render_matrix(ctx: dict) -> list[str]:
    records = ctx["records"]
    vendors = ctx["vendors"]
    primary = ctx["mode"]
    R = ctx["R_full"]
    lines = [f"## 3. 逐案例矩阵（{MODE_LABELS[primary]}，完整证据）", ""]
    recs = subset_records(records, primary, "none")
    if not recs:
        return lines + ["本次 run 没有可用数据（—）。", ""]
    quota_grid_note = (
        "含配额/服务不可用（HTTP 429）的格标 `†`：`未答†` = 全为配额/未答，`k/3†` = 含配额中断但仍有 k 次答对；"
        "配额中断不计对、也不算模型 0 分（见 §0、§1.4）。"
        if ctx.get("quota_total", 0) > 0 else
        "本次无配额/服务不可用条目，格内只标对/错/未答/缺失。"
    )
    lines += [
        f"格 = {R} 次中判决相符的次数（`{R}/{R}`、`{R - 1}/{R}` … `0/{R}`）；"
        f"该案该厂商 {R} 次全部未作答/失败写「未答」；`—` = 无条目。"
        + quota_grid_note,
        f"右侧两列：真实判决（ground truth = 门禁）、共识（{len(vendors)} 家 × {R} 次：全对 / 全错 / 分裂；"
        "全错要求全部作答且全错，含未作答记分裂）。",
        "按来源分组：门禁 A–T 与 20 个受控变体（变体不进门禁验收表）。", "",
    ]
    matrix = compute_matrix(records, vendors, primary, "none", ctx["case_order"], R, ctx["actual_by_case"])
    by_case = {row["case"]: row for row in matrix}
    gate_rows = [by_case[c] for c in ctx["gate_cases"] if c in by_case]
    variant_rows = [by_case[c] for c in ctx["variant_cases"] if c in by_case]
    lines += [f"### 3.1 门禁案例（{len(gate_rows)}）", ""]
    if gate_rows:
        lines += _matrix_table(gate_rows, vendors, R, ctx)
    else:
        lines += ["无（—）"]
    lines += ["", f"### 3.2 受控变体（{len(variant_rows)}）", ""]
    if variant_rows:
        lines += _matrix_table(variant_rows, vendors, R, ctx)
    else:
        lines += ["无（—）"]
    lines.append("")
    if primary == "fields" and "stages" in ctx["modes_observed"]:
        lines.append("逐环节模式的合成总判决矩阵见附录 A；逐环节分环节相符率见附录 B。")
    lines.append("")
    return lines


# ====================================================================== 渲染：错误分类

def _examples(records, vendors, mode: str, ablation: str, predicate, describe, limit: int = 3) -> str:
    out, seen = [], set()
    for r in records:
        if r["mode"] != mode or r["ablation"] != ablation or r["vendor"] not in vendors:
            continue
        if predicate(r):
            text = describe(r)
            if text not in seen:
                seen.add(text)
                out.append(text)
                if len(out) >= limit:
                    break
    return "、".join(out) if out else "—"


def _example_swings(swings: dict, vendors, limit: int = 3) -> str:
    out = []
    for vendor in vendors:
        for case, preds in swings.get(vendor, []):
            out.append(f"{case}（{vlabel(vendor)}：{'/'.join(preds)}）")
            if len(out) >= limit:
                return "、".join(out)
    return "、".join(out) if out else "—"


def render_errors(ctx: dict) -> list[str]:
    records = ctx["records"]
    vendors = ctx["vendors"]
    lines = ["## 4. 错误分类表", "",
             "**口径与优先级**（可逐项核对：每个厂商每个模式 `完全正确 + 过度自信 + 保守 + 方向错 + 其他 + 环节错 + 未作答/超时 + 配额/服务不可用 = n`）：",
             "- 判决层互斥分类（按优先级）：**配额/服务不可用**（`error` 含 HTTP 429 / 配额耗尽 / 余额不足，服务侧）与 "
             "**未作答/超时**（模型侧：error 非空、空响应、超时、UNKNOWN/缺预测）先分列；二者都不进判决对错；"
             "之后 **过度自信**（预测 PASS，门禁 FAIL/PENDING）> **保守**（预测 PENDING/FAIL，门禁 PASS）> "
             "**方向错**（FAIL ↔ PENDING）> **其他**；只看总判决。",
             "- **环节错**：总判决正确，但决定环节（两字段）或 8 个环节行中至少 1 行（逐环节）判错/未给；与判决错互斥。",
             "- **规则跟随**（根因标签，**可重叠**；仅对已作答条目计，按条目计；逐环节另给行数）：",
             "  - `SKIPPED` 未传递：两字段 = 预测判决为 FAIL/PENDING 且预测的决定环节在门禁里是 `SKIPPED`；"
             "逐环节 = 某环节行门禁为 `SKIPPED` 而预测不是 `SKIPPED`。",
             "  - `verified` 误读：门禁因 `型号一致性` = `PENDING`（约束 `target_mcu_model.verified` 不是 true）"
             "而总判决 PENDING，模型却没判 PENDING（两字段 = 总判决给 PASS/FAIL；逐环节 = 该行预测 PASS/FAIL）。"
             "只在门禁总判决为 PENDING 时计；门禁已是 FAIL 时（PENDING 被 FAIL 覆盖）不把正确判 FAIL 的条目算成误读。",
             "- **重复摇摆**（案例级，可重叠）：同一案例的多次预测序列不全同（不同判决或有未答混入；全未作答不算摇摆）；"
             "配额中断不参与摇摆判定；与重复一致率互补。",
             "- **配额/服务不可用**：HTTP 429 / 配额耗尽 / 余额不足（如账户余额不足），是**服务侧不可用**，"
             "不是模型能力或超时；不计为模型答错，不计入规则跟随/摇摆；"
             + ("在每张表单列、含配额中断的厂商标 `†`。" if ctx.get("quota_total", 0) > 0
                else "本次无此类条目（四家均为 0）。"), ""]

    modes = [m for m in ("fields", "stages") if subset_records(records, m, "none")]
    if not modes:
        return lines + ["本次 run 没有可用数据（—）。", ""]
    for idx, mode in enumerate(("fields", "stages"), start=1):
        lines += [f"### 4.{idx} {MODE_LABELS[mode]}模式（完整证据）", ""]
        recs = subset_records(records, mode, "none")
        if not recs:
            lines += ["本次 run 没有该模式数据（—）。", ""]
            continue
        es = compute_error_stats(records, vendors, mode, "none", ctx["R_full"])
        pred = {
            ERR_OVER: lambda r: r["answered"] and r["predicted"] == "PASS" and r["actual_verdict"] in ("FAIL", "PENDING"),
            ERR_CONSERVATIVE: lambda r: r["answered"] and r["predicted"] in ("FAIL", "PENDING") and r["actual_verdict"] == "PASS",
            ERR_DIRECTION: lambda r: r["answered"] and (
                (r["predicted"] == "FAIL" and r["actual_verdict"] == "PENDING")
                or (r["predicted"] == "PENDING" and r["actual_verdict"] == "FAIL")),
            "stage": lambda r: classify_entry(r)[0] == ERR_STAGE,
            "skipped": lambda r: "SKIPPED" in classify_entry(r)[1],
            "verified": lambda r: "verified" in classify_entry(r)[1],
            ERR_UNANSWERED: lambda r: not r["answered"] and r.get("error_kind") != "quota",
            ERR_QUOTA: lambda r: not r["answered"] and r.get("error_kind") == "quota",
            "other": lambda r: classify_entry(r)[0] == ERR_OTHER,
        }
        desc = {
            ERR_OVER: lambda r: f"{r['case']}（{r['actual_verdict']}→{r['predicted']}）",
            ERR_CONSERVATIVE: lambda r: f"{r['case']}（{r['actual_verdict']}→{r['predicted']}）",
            ERR_DIRECTION: lambda r: f"{r['case']}（{r['actual_verdict']}→{r['predicted']}）",
            "stage": lambda r: f"{r['case']}（{r['vendor']}）",
            "skipped": lambda r: f"{r['case']}（{r['vendor']}）",
            "verified": lambda r: f"{r['case']}（{r['vendor']}）",
            ERR_UNANSWERED: lambda r: f"{r['case']}（{r['vendor']}）",
            ERR_QUOTA: lambda r: f"{r['case']}（{r['vendor']}）",
            "other": lambda r: f"{r['case']}（{r['vendor']}）",
        }
        rows = []
        if mode == "fields":
            rows.append(["过度自信", "预测 PASS，门禁 FAIL/PENDING", "条目（互斥）"] +
                        [str(es["primary"][v][ERR_OVER]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred[ERR_OVER], desc[ERR_OVER])])
            rows.append(["保守", "预测 PENDING/FAIL，门禁 PASS", "条目（互斥）"] +
                        [str(es["primary"][v][ERR_CONSERVATIVE]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred[ERR_CONSERVATIVE], desc[ERR_CONSERVATIVE])])
            rows.append(["方向错", "预测 FAIL 门禁 PENDING，或反之", "条目（互斥）"] +
                        [str(es["primary"][v][ERR_DIRECTION]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred[ERR_DIRECTION], desc[ERR_DIRECTION])])
            rows.append(["环节错", "总判决对，但决定环节错/缺", "条目（互斥，仅判决对者）"] +
                        [str(es["primary"][v][ERR_STAGE]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred["stage"], desc["stage"])])
            rows.append(["规则跟随：SKIPPED 未传递", "预测决定环节在门禁里是 SKIPPED", "条目（根因标签，可重叠）"] +
                        [str(es["rule"][v]["skipped"]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred["skipped"], desc["skipped"])])
            rows.append(["规则跟随：verified 误读", "门禁因型号一致性 PENDING 而判 PENDING，模型却给 PASS/FAIL", "条目（根因标签，可重叠）"] +
                        [str(es["rule"][v]["verified"]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred["verified"], desc["verified"])])
            rows.append(["未作答/超时", "error 非空、空响应、超时、UNKNOWN/缺预测", "条目（互斥）"] +
                        [str(es["primary"][v][ERR_UNANSWERED]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred[ERR_UNANSWERED], desc[ERR_UNANSWERED])])
            rows.append(["配额/服务不可用", "HTTP 429 / 配额耗尽 / 余额不足（服务侧，不计为模型答错）", "条目（互斥）"] +
                        [str(es["primary"][v][ERR_QUOTA]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred[ERR_QUOTA], desc[ERR_QUOTA])])
            rows.append(["重复摇摆", "预测序列不全同（含未答混入）", "案例（可重叠）"] +
                        [str(len(es["swings"][v])) for v in vendors] +
                        [_example_swings(es["swings"], vendors)])
            if any(es["primary"][v][ERR_OTHER] for v in vendors):
                rows.append(["其他", "未归类的判决不符", "条目（互斥）"] +
                            [str(es["primary"][v][ERR_OTHER]) for v in vendors] +
                            [_examples(recs, vendors, mode, "none", pred["other"], desc["other"])])
        else:
            rows.append(["过度自信（合成总判决）", "合成总判决 PASS，门禁 FAIL/PENDING", "条目（互斥）"] +
                        [str(es["primary"][v][ERR_OVER]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred[ERR_OVER], desc[ERR_OVER])])
            rows.append(["保守（合成总判决）", "合成总判决 PENDING/FAIL，门禁 PASS", "条目（互斥）"] +
                        [str(es["primary"][v][ERR_CONSERVATIVE]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred[ERR_CONSERVATIVE], desc[ERR_CONSERVATIVE])])
            rows.append(["方向错（合成总判决）", "FAIL ↔ PENDING", "条目（互斥）"] +
                        [str(es["primary"][v][ERR_DIRECTION]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred[ERR_DIRECTION], desc[ERR_DIRECTION])])
            rows.append(["环节错（条目）", "合成总判决对，但 ≥1 个环节行不符/未答", "条目（互斥，仅判决对者）"] +
                        [str(es["primary"][v][ERR_STAGE]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred["stage"], desc["stage"])])
            rows.append(["环节行不符", "8 行中 result ∈ {不符, 过度自信}", "行 / 总行数（n × 8）"] +
                        [f"{es['stage_rows'][v]['wrong']}/{es['stage_rows'][v]['total']}" for v in vendors] +
                        ["—"])
            rows.append(["环节行未答（模型侧）", "8 行中 result == 未作答", "行 / 总行数（n × 8）"] +
                        [f"{es['stage_rows'][v]['unanswered']}/{es['stage_rows'][v]['total']}" for v in vendors] +
                        ["—"])
            rows.append(["环节行配额", "配额/服务不可用条目的 8 行（不计对、不算模型 0 分）", "行 / 总行数（n × 8）"] +
                        [f"{es['stage_rows'][v]['quota']}/{es['stage_rows'][v]['total']}" for v in vendors] +
                        ["—"])
            rows.append(["规则跟随：SKIPPED 未传递", "某环节行门禁 SKIPPED 而预测非 SKIPPED", "条目（行数），可重叠"] +
                        [f"{es['rule'][v]['skipped']}（{es['rule_rows'][v]['skipped']} 行）" for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred["skipped"], desc["skipped"])])
            rows.append(["规则跟随：verified 误读", "总判决 PENDING 且型号一致性行 PENDING，该行却预测 PASS/FAIL", "条目（行数），可重叠"] +
                        [f"{es['rule'][v]['verified']}（{es['rule_rows'][v]['verified']} 行）" for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred["verified"], desc["verified"])])
            rows.append(["未作答/超时", "error 非空、空响应、超时、UNKNOWN/缺预测", "条目（互斥）"] +
                        [str(es["primary"][v][ERR_UNANSWERED]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred[ERR_UNANSWERED], desc[ERR_UNANSWERED])])
            rows.append(["配额/服务不可用", "HTTP 429 / 配额耗尽 / 余额不足（服务侧，不计为模型答错）", "条目（互斥）"] +
                        [str(es["primary"][v][ERR_QUOTA]) for v in vendors] +
                        [_examples(recs, vendors, mode, "none", pred[ERR_QUOTA], desc[ERR_QUOTA])])
            rows.append(["重复摇摆", "合成总判决序列不全同（含未答混入）", "案例（可重叠）"] +
                        [str(len(es["swings"][v])) for v in vendors] +
                        [_example_swings(es["swings"], vendors)])
            if any(es["primary"][v][ERR_OTHER] for v in vendors):
                rows.append(["其他", "未归类的判决不符", "条目（互斥）"] +
                            [str(es["primary"][v][ERR_OTHER]) for v in vendors] +
                            [_examples(recs, vendors, mode, "none", pred["other"], desc["other"])])
        headers = ["类型", "定义", "计数单位"] + [vendor_display(ctx, v) for v in vendors] + ["例子（最多 3 个）"]
        lines += md_table(headers, rows)
        lines.append("")
        lines.append("核对：`完全正确 = n − 上表互斥项之和`（两字段 = 判决与决定环节都对；"
                     "逐环节 = 合成总判决对且 8 行全对；未作答/超时与配额/服务不可用均参与相减；"
                     "规则跟随与重复摇摆为可重叠标签，不参与相减）。"
                     + "；".join(f"{vendor_display(ctx, v)} 完全正确 {es['correct'][v]}" for v in vendors) + "。")
        lines.append("")
    return lines


# ====================================================================== 渲染：稳定性

def render_stability(ctx: dict) -> list[str]:
    records = ctx["records"]
    vendors = ctx["vendors"]
    primary = ctx["mode"]
    R = ctx["R_full"]
    lines = [f"## 5. 稳定性面板（{MODE_LABELS[primary]}，完整证据）", ""]
    recs = subset_records(records, primary, "none")
    if not recs:
        return lines + ["本次 run 没有可用数据（—）。", ""]
    quota_any = any((ctx.get("quota_by_vendor") or {}).get(v) for v in vendors)
    if R <= 1:
        lines += ["**重复稳定性：—（旧式单次记录，每案只跑 1 次；没有多重复可算 3/3、2/3 等分桶与摇摆清单）。**", ""]
        return lines

    matrix = compute_matrix(records, vendors, primary, "none", ctx["case_order"], R, ctx["actual_by_case"])
    by_case = {row["case"]: row for row in matrix}
    cases = [c for c in ctx["case_order"] if c in by_case]
    quota_legend = "、`†` 配额/服务不可用（HTTP 429，计未答）" if quota_any else ""
    legend = (f"每案每家 {R} 次：`●` 判对、`○` 判错、`×` 未作答/超时（模型侧）{quota_legend}"
              "、`·` 缺失；按厂商分块。")
    if quota_any:
        legend += "配额中断不计对、不算模型 0 分，也不参与摇摆判定（见 §0）。"
    buckets_desc = (f"汇总分桶：{R}/{R}、{R - 1}/{R} … 0/{R}、未答（{R} 次全模型侧未作答）、"
                    "配额（全 429）、含配额/未答、数据缺失（条目不足 " + str(R) + " 次）。" if quota_any else
                    f"汇总分桶：{R}/{R}、{R - 1}/{R} … 0/{R}、未答（{R} 次全未作答）、数据缺失（条目不足 {R} 次）。")
    lines += [
        legend, buckets_desc, "",
        f"### 5.1 汇总（{len(cases)} 案 × {len(vendors)} 家 = {len(cases) * len(vendors)} 格）", "",
    ]
    if quota_any:
        headers = (["厂商"] + [f"{k}/{R}" for k in range(R, -1, -1)] +
                   ["未答（全未作答）", "配额（全 429）", "含配额/未答", "数据缺失", "重复一致率", "摇摆案例数"])
    else:
        headers = (["厂商"] + [f"{k}/{R}" for k in range(R, -1, -1)] +
                   ["未答（全未作答）", "数据缺失", "重复一致率", "摇摆案例数"])
    rows = []
    for vendor in vendors:
        buckets = {k: 0 for k in range(R, -1, -1)}
        unanswered_only = missing = all_quota = mixed_quota = 0
        for cid in cases:
            c = by_case[cid]["cells"][vendor]
            obs, ans, k, q = c["observed"], c["answered"], c["k"], c.get("quota", 0)
            if obs == 0 or obs < R:
                missing += 1
            elif q == R:
                all_quota += 1
            elif ans == 0 and q == 0:
                unanswered_only += 1
            elif ans == 0:
                mixed_quota += 1
            else:
                buckets[k] += 1
        stats = compute_mode_stats(records, vendors, primary, "none", R)[vendor]
        if stats["cases"]:
            consistency = fmt_rate(stats["consistent"], stats["cases"])
        else:
            consistency = "—"
        if quota_any:
            rows.append([vendor_display(ctx, vendor)] + [str(buckets[k]) for k in range(R, -1, -1)] +
                        [str(unanswered_only), str(all_quota), str(mixed_quota), str(missing),
                         consistency, str(len(stats["swings"]))])
        else:
            rows.append([vlabel(vendor)] + [str(buckets[k]) for k in range(R, -1, -1)] +
                        [str(unanswered_only), str(missing), consistency, str(len(stats["swings"]))])
    lines += md_table(headers, rows)
    if quota_any:
        lines += ["", "注：含配额或模型侧未答混入、但仍答对 k 次的格记在 `k/R`（`†` 标在 §5.2）；"
                      "`配额（全 429）` = 该案该厂商 3 次全为配额中断；`含配额/未答` = 无有效作答且混有配额与模型侧未答。"
                      "配额中断不计对、不算模型 0 分；重复一致率要求 R 次齐全且无未答/配额；"
                      "摇摆只比较已作答与模型侧未答（配额不参与）。", ""]
    else:
        lines += ["", "注：部分未答但仍答对 k 次的格记在 k/R；有未答混入时重复一致率不算一致、摇摆清单会列入（见 §4 口径）。", ""]

    # 5.2 每案 × 厂商 3 次（按厂商分块）
    lines += [f"### 5.2 每案 × 厂商 {R} 次结果（按厂商分块）", ""]
    for vendor in vendors:
        lines += [f"**{vendor_display(ctx, vendor)}**", ""]
        trows = []
        for cid in cases:
            c = by_case[cid]["cells"][vendor]
            if c["observed"] == 0:
                marks, ratio, swing = "—", "—", "—"
            else:
                marks = "".join(c["marks"])
                ratio = c["cell"]
                observed_preds = [p for p in c["preds"] if p not in (None, "配额")]
                swing = "是" if len(set(observed_preds)) > 1 else "—"
            trows.append([cid, by_case[cid]["actual"] or "—", marks, ratio, swing])
        lines += md_table(["案例", "实际判决", f"{R} 次结果", f"对/{R}", "摇摆"], trows)
        lines.append("")
    lines += [f"### 5.3 摇摆案例清单（预测序列不全同{'；配额不参与' if quota_any else ''}）", ""]
    stats = compute_mode_stats(records, vendors, primary, "none", R)
    for vendor in vendors:
        swings = stats[vendor]["swings"]
        if swings:
            bits = "、".join(f"{case}（{'/'.join(preds)}）" for case, preds in swings)
            lines.append(f"- **{vendor_display(ctx, vendor)}**（{len(swings)} 案）：{bits}")
        else:
            lines.append(f"- **{vendor_display(ctx, vendor)}**：无")
    if quota_any:
        lines.append("- 注：配额中断（HTTP 429）不参与摇摆判定；3 次里只有 1 次配额、另两次给出不同判决时才会列入。")
    lines.append("")

    # 5.4 逐环节合成总判决（若 primary=fields 且 stages 存在）
    other = "stages" if primary == "fields" else "fields"
    other_recs = subset_records(records, other, "none")
    lines += [f"### 5.4 {MODE_LABELS[other]}模式补充（合成总判决口径）", ""]
    if not other_recs:
        lines += ["本次 run 未包含该模式（—）。", ""]
        return lines
    stats2 = compute_mode_stats(records, vendors, other, "none", R)
    rows2 = []
    for vendor in vendors:
        s = stats2[vendor]
        if s["n"] == 0:
            rows2.append([vendor_display(ctx, vendor), "0"] + ["—"] * (6 + (1 if quota_any else 0)))
            continue
        row = [vendor_display(ctx, vendor), str(s["n"]),
               fmt_rate(s["consistent"], s["cases"]) if not s["single"] else "—（单次）",
               str(len(s["swings"])),
               str(s["over"]), str(s["conservative"]), str(s["unanswered"])]
        if quota_any:
            row.append(str(s["quota"]))
        row.append(fmt_rate(s["matched"], s["n"]))
        rows2.append(row)
    headers2 = ["厂商", "n", "重复一致率", "摇摆案例数", "过度自信", "保守", "未作答/超时"]
    if quota_any:
        headers2.append("配额/服务不可用")
    headers2.append("合成总判决相符")
    lines += md_table(headers2, rows2)
    lines.append("")
    for vendor in vendors:
        swings = stats2[vendor]["swings"]
        if swings:
            bits = "、".join(f"{case}（{'/'.join(preds)}）" for case, preds in swings)
            lines.append(f"- 摇摆 · **{vendor_display(ctx, vendor)}**（{len(swings)} 案）：{bits}")
    lines.append("")
    return lines


# ====================================================================== 渲染：消融

def _ablation_table(rows: dict, vendors, metric_keys: list[str], match_repeats: int,
                    top_set: set[tuple[str, str]]) -> list[str]:
    def na_parts(cell: dict) -> tuple[str, str]:
        """(厂商名后的 † 标记, 不适用文案)：只有确有配额条目才标 † 并写「配额」。"""
        full = cell.get("full") or {}
        ne = cell.get("ne") or {}
        if full.get("quota") or ne.get("quota"):
            return "†", "不适用（配额）"
        ne_valid = ne.get("entries", 0) - ne.get("quota", 0) - ne.get("unanswered", 0)
        if ne_valid <= 0:
            return "", "不适用（无有效作答）"
        return "", "不适用（—）"

    if len(metric_keys) == 1:
        key = metric_keys[0]
        headers = ["厂商", f"完整证据 · {METRIC_LABELS[key]}", f"无证据 · {METRIC_LABELS[key]}",
                   "Δ（无证据 − 完整）"]
        body = []
        for vendor in vendors:
            cell = rows[vendor][key]
            if not cell.get("applicable", True):
                mark, na = na_parts(cell)
                body.append([vlabel(vendor) + mark, na, na, "—"])
                continue
            d = cell["delta"]
            d_text = delta_text(d)
            if (vendor, key) in top_set:
                d_text = f"**{d_text}**"
            body.append([vlabel(vendor),
                         fmt_rate_ci(cell["full"]["k"], cell["full"]["n"]),
                         fmt_rate_ci(cell["ne"]["k"], cell["ne"]["n"]),
                         d_text])
        return md_table(headers, body)
    # stages: 环节行 + 合成总判决 两个指标
    headers = ["厂商"]
    for key in metric_keys:
        headers += [f"{METRIC_TITLES[key]} · 完整", f"{METRIC_TITLES[key]} · 无证据",
                    f"Δ（{METRIC_LABELS[key]}）"]
    body = []
    for vendor in vendors:
        first = rows[vendor][metric_keys[0]]
        if not first.get("applicable", True):
            mark, na = na_parts(first)
            body.append([vlabel(vendor) + mark] + [na, na, "—"] * len(metric_keys))
            continue
        row = [vlabel(vendor)]
        for key in metric_keys:
            cell = rows[vendor][key]
            d_text = delta_text(cell["delta"])
            if (vendor, key) in top_set:
                d_text = f"**{d_text}**"
            row += [fmt_rate_ci(cell["full"]["k"], cell["full"]["n"]),
                    fmt_rate_ci(cell["ne"]["k"], cell["ne"]["n"]), d_text]
        body.append(row)
    return md_table(headers, body)


def _ablation_sentence(item: dict) -> str:
    vendor = vlabel(item["vendor"])
    metric = METRIC_LABELS[item["metric"]]
    full, ne, d = item["full"], item["ne"], item["delta"]
    from_s = f"{fmt_pct(full['rate'])}（{full['k']}/{full['n']}）"
    to_s = f"{fmt_pct(ne['rate'])}（{ne['k']}/{ne['n']}）"
    if d is None:
        verb = "无法比较"
    elif d < -0.05:
        verb = "降到"
    elif d > 0.05:
        verb = "升到"
    else:
        verb = "保持在"
    if verb == "保持在":
        return f"去掉 ELF 段表与引脚能力后，{vendor} 的{metric}保持在 {from_s}，Δ = 0.0 pp"
    return f"去掉 ELF 段表与引脚能力后，{vendor} 的{metric}从 {from_s}{verb} {to_s}，Δ = {delta_text(d)}"


def render_ablation(ctx: dict) -> list[str]:
    records = ctx["records"]
    vendors = ctx["vendors"]
    lines = ["## 6. 消融面板（完整证据 vs 无证据，20 门禁案例共同子集）", ""]
    ab = compute_ablation(records, vendors, ctx["gate_cases"], ctx["R_full"], ctx["R_ne"])
    if ab is None:
        return lines + ["本次 run 未包含 `ablation = no-evidence` 条目（或没有共同案例），无法做消融对比（—）。", ""]
    match = ab["match_repeats"]
    lines += [
        "- 消融内容：去掉 ELF 段表（保留 `elf.present`，不提供 `sections`/`rule`）与引脚能力（`pin_capabilities` 每脚 `null`）；"
        "规则与其他输入不变。",
        f"- 共同子集：{ab['n_cases']} 个门禁案例（{', '.join(ab['common_cases'])}）。",
        f"- 配对口径：完整证据观测到 {ab['full_repeats']} 次重复、无证据 {ab['ne_repeats']} 次；"
        f"按共同重复次数 **R_match = {match}** 对齐（只取 repeat 1–{match}）。"
        + (f"完整证据第 {match + 1} 次及以后重复只用于 §1 主表与 §5 稳定性，不进本面板。"
           if ab["full_repeats"] > match else ""),
        f"- 样本量：每厂商每模式每臂 {ab['entries_per_arm']} 条（{ab['n_cases']} 案 × {match} 次）；"
        f"判决相符 n = {ab['entries_per_arm']}，逐环节 stage 行 n = {ab['stage_rows_per_arm']}。"
        "本面板的「完整证据」列是 20 门禁子集，**不是** §1 的 40 案主表。",
        "- 调用口径：消融只新增 no-evidence 调用（20 门禁 × 4 家 × 2 模式 × 2 次重复 = 320 条）；"
        "完整证据组不重复跑，本面板的「完整证据」列取自 960 条里的 20 门禁子集。",
        "- Δ = 无证据 − 完整（百分点）；Δ 为描述性差值，未做配对显著性检验；各列附 Wilson 95% CI。", "",
    ]
    top = ab["top"]
    top_set = {(item["vendor"], item["metric"]) for item in top if abs(item["delta"]) >= 0.05}
    rows = ab["rows"]
    excluded = ab.get("excluded_vendors") or []
    lines += ["### 6.1 两字段模式", ""]
    lines += _ablation_table(rows, vendors, ["fields"], match, top_set)
    lines += ["", "### 6.2 逐环节模式", ""]
    lines += _ablation_table(rows, vendors, ["stage", "stages_verdict"], match, top_set)
    lines += ["", "高亮：加粗 = |Δ| 最大的两格（仅适用厂商；|Δ| < 0.05 pp 的格不标）。", ""]

    for vendor in excluded:
        info = ab["inapplicable"][vendor]
        if info["q_full"] or info["q_ne"]:
            quota_bits = []
            if info["ne_all_quota"]:
                quota_bits.append(f"no-evidence 共 {info['ne_all']} 条中 {info['ne_all_quota']} 条 HTTP 429（两模式合计）")
            if info["full_all_quota"]:
                quota_bits.append(f"完整证据共 {info['full_all']} 条中 {info['full_all_quota']} 条配额中断")
            detail = "；".join(quota_bits) if quota_bits else info["reason"]
            lines.append(f"- **{vlabel(vendor)}† 不适用（配额）**：{detail}。整行不参与 Δ 比较与高亮，"
                         "不展示 0%/负值（配额中断不是模型答错）。")
        else:
            lines.append(f"- **{vlabel(vendor)} 不适用（无有效作答）**：{info['reason']}。"
                         "整行不参与 Δ 比较与高亮。")

    # 结论句
    if top:
        sentences = [_ablation_sentence(item) for item in top]
        lines.append("- **结论**：① " + sentences[0] + "；" + ("② " + sentences[1] + "。" if len(sentences) > 1 else ""))
    else:
        lines.append("- **结论**：无可比较的 Δ（—）。")
    # 方向分布小结（升/降格数）
    deltas = [c["delta"] for c in ab["cells"] if c["delta"] is not None]
    if deltas:
        down = sum(1 for d in deltas if d < -0.05)
        up = sum(1 for d in deltas if d > 0.05)
        flat = len(deltas) - down - up
        lines.append(f"- Δ 方向：{len(deltas)} 格中下降 {down}、上升 {up}、持平/近似持平 {flat}。")
    unans_fields = sum(rows[v]["fields"]["ne"]["unanswered"] for v in ab.get("applicable_vendors", []))
    unans_stages = sum(rows[v]["stages_verdict"]["ne"]["unanswered"] for v in ab.get("applicable_vendors", []))
    if unans_fields or unans_stages:
        lines.append(f"- 模型侧未作答：适用厂商的无证据组有 两字段 {unans_fields} 条、逐环节 {unans_stages} 条"
                     "（空响应/答非所问/缺字段），按未作答计（进 n、不进分子，不补 0）；"
                     "因此部分无证据格 n 含未作答条目。")
    lines.append("")
    return lines


# ====================================================================== 渲染：边界与核对

def _observed_counts(ctx: dict) -> Counter:
    return Counter((r["mode"], r["ablation"]) for r in ctx["records"])


def render_limits(ctx: dict, now: str) -> list[str]:
    records = ctx["records"]
    reconcile = ctx["reconcile"]
    meta = ctx["meta"]
    errors = ctx["errors"]
    quota_errors = ctx.get("quota_errors", [])
    model_errors = ctx.get("model_errors", [])
    retried = ctx["retried"]
    attempts = attempts_summary(records)
    redacted = any(bool(r.get("redact_input")) for r in records)
    run_profile = _rules_profile_of_meta(meta)
    extra_args = ""
    if redacted:
        extra_args += " --redact-input"
    if run_profile and run_profile != "rules-v1":
        extra_args += f" --rules-profile {run_profile}"
    quota_vendors = [v for v in ctx["vendors"] if (ctx.get("quota_by_vendor") or {}).get(v)]
    quota_bits = []
    for vendor in quota_vendors:
        qs = [r for r in quota_errors if r["vendor"] == vendor]
        q_full = [r for r in qs if r["ablation"] == "none"]
        q_ne = [r for r in qs if r["ablation"] == "no-evidence"]
        full_v = [r for r in records if r["vendor"] == vendor and r["ablation"] == "none"]
        ne_v = [r for r in records if r["vendor"] == vendor and r["ablation"] == "no-evidence"]
        mode_bits = []
        for mode in ("fields", "stages"):
            sub = [r for r in full_v if r["mode"] == mode]
            if sub:
                qm = sum(1 for r in sub if r.get("error_kind") == "quota")
                um = sum(1 for r in sub if not r["answered"] and r.get("error_kind") != "quota")
                am = sum(1 for r in sub if r["answered"])
                mode_bits.append(f"{MODE_LABELS[mode]} {qm} 配额/{um} 空响应、{am} 有效（n={len(sub)}）")
        quota_bits.append(
            f"{vlabel(vendor)}：完整证据 {len(q_full)} 条 + 无证据 {len(q_ne)} 条 HTTP 429；"
            f"完整有效 {sum(1 for r in full_v if r['answered'])}/{len(full_v)}、"
            f"无证据有效 {sum(1 for r in ne_v if r['answered'])}/{len(ne_v)}"
            + (f"（{'；'.join(mode_bits)}）" if mode_bits else ""))
    quota_bullet = ""
    if quota_errors:
        quota_bullet = (
            "- **配额/服务不可用（HTTP 429 / 余额不足，服务侧，非模型能力/超时）**："
            + "；".join(quota_bits) + "。这些条目单列「配额/服务不可用」、含配额中断的厂商标 `†`，"
            "不计为模型答错、不计入规则跟随/摇摆、不参与差异高亮与消融 Δ；已作答子集（仅参考）见 §1.4，"
            "消融中该厂商行写「不适用（配额）」。")
    lines = ["## 7. 边界与局限", "",
             "- **样本量小**：40 案（20 门禁 + 20 变体）× 4 家 × 3 次 × 2 模式 = 960 次，"
             "即 120 次/厂商/模式（消融另加 40 次/厂商/模式：20 门禁 × 2 次重复）。Wilson 95% CI 约 ±8 个百分点；"
             "比较请看区间是否重叠，不给名次、不做显著性宣称。",
             "- **同源偏差**：题面与 ground truth 都来自门禁；本评测只证明「模型能否复现门禁判决」，"
             "不证明门禁本身正确。反方向（门禁错、模型对）不在本评测里测；门禁正确性靠变异自证、复验、修复与手册页码。",
             "- **温度不一致**：DeepSeek / GLM / MiniMax = 0，Kimi 只支持 temperature=1（已知限制）；"
             "跨厂商比较混入了温度差异，Kimi 的重复摇摆偏高不能全归因于模型能力。"
             + ("Kimi 另有配额中断（§7.1.1），其行标 †，已作答子集仅参考。" if quota_errors else ""),
             f"- **模型侧未作答 / 超时**：失败（error 非空）中模型侧 {len(model_errors)} 条（空响应/超时/解析失败），"
             f"其中空响应类 {len(ctx['empty_errors'])} 条；另有未作答但 error 为空（答非所问/缺字段/UNKNOWN）"
             f"{len(ctx['unanswered_no_error'])} 条。"
             "照实记「未作答/超时」，不换题、不补答、不补 0；模型侧空响应/超时（MiniMax 与可能的 Kimi 残余空响应）"
             "是 PLAN §19.8 已列的已知风险；"
             "token 均值只统计有 usage 的条目，时延只统计有 latency_ms 的条目。",
             *([quota_bullet] if quota_bullet else []),
             "- **消融范围窄**：只覆盖 20 个门禁案例，只去掉 ELF 段表与引脚能力，只对齐共同重复次数；"
             "Δ 是描述性差值，不能外推成「证据对能力的因果效应」。",
             "- **变体同质化**：20 个变体由 `tools/eval_cases.py` 从 A–T 受控派生，题面模板化风险仍在；"
             "变体不进门禁验收表，也不把门禁计数从 30 改回 40。",
             "- **不排名、不证明门禁正确**：本报告只用于 README §7.3 / 视频第 11 段 / 提交材料的措辞，"
             "不进入任何判决；模型预测永远不进 verdict。",
             "- **数据与复跑**：数据来自 `"
             + (_rel(ctx["ledger_path"]) if ctx.get("ledger_path") else "—")
             + "`；报告由脚本生成，不手改数字。复跑命令：",
             "  ```powershell",
             "  python tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 3 --ablation none"
             + extra_args + " --tag eval --run-dir runs/<ts>-eval",
             "  python tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 2 --ablation no-evidence"
             + extra_args + " --cases <20 个门禁 id> --tag eval --run-dir runs/<ts>-eval",
             "  python tools/eval_report.py --run runs/<ts>-eval",
             "  ```", ""]

    lines += ["### 7.1 条目数 / 失败数核对", ""]
    obs = _observed_counts(ctx)
    obs_total = len(records)
    rows = []
    if ctx["is_eval"]:
        exp = reconcile["exp_counts"]
        for mode in ("fields", "stages"):
            for ablation in ("none", "no-evidence"):
                label = f"{ABLATION_LABELS[ablation]} · {MODE_LABELS[mode]}"
                expected = exp.get((mode, ablation), 0)
                observed = obs.get((mode, ablation), 0)
                if ablation == "no-evidence" and not reconcile["ne_expected"]:
                    rows.append([label, "—", str(observed), "未包含（—）"])
                elif observed == expected:
                    rows.append([label, str(expected), str(observed), "一致"])
                elif observed < expected:
                    rows.append([label, str(expected), str(observed), f"缺 {expected - observed}"])
                else:
                    rows.append([label, str(expected), str(observed), f"多 {observed - expected}"])
        exp_total = reconcile["exp_total"]
        rows.append(["合计", str(exp_total), str(obs_total),
                     "一致" if exp_total == obs_total else
                     (f"缺 {exp_total - obs_total}" if obs_total < exp_total else f"多 {obs_total - exp_total}")])
        lines += md_table(["分组", "期望", "实际", "状态"], rows)
        lines.append("")
        target = reconcile.get("design_target")
        missing = reconcile["missing"]
        extra = reconcile["extra"]
        if target:
            if obs_total == target and not missing and not extra:
                lines.append(f"- **设计目标核对**：1,280 条（完整证据 960 + 新增 no-evidence 320）——"
                             f"本次实际 {obs_total:,} 条，一致。")
            else:
                lines.append(f"- **设计目标核对**：设计目标 1,280 条（完整证据 960 + 新增 no-evidence 320）；"
                             f"本次实际 {obs_total:,} 条（完整 {obs.get(('fields', 'none'), 0) + obs.get(('stages', 'none'), 0)}、"
                             f"无证据 {obs.get(('fields', 'no-evidence'), 0) + obs.get(('stages', 'no-evidence'), 0)}），"
                             f"缺 {len(missing)} 条、多 {len(extra)} 条。")
                lines.append("  - 口径说明：960 条完整证据已含 20 个门禁案例的 3 次重复；"
                             "PLAN §20.1 的 320 是**新增**的 no-evidence 调用（20 门禁 × 4 家 × 2 模式 × 2 次重复），"
                             "不重复跑完整证据组；若 no-evidence 的重复次数偏离 2，合计数会相应变化（1 次 → 1,120；2 次 → 1,280；3 次 → 1,440）。")
        else:
            expected_desc = f"{reconcile['full_expected']} 条完整证据"
            if reconcile["ne_expected"]:
                expected_desc += f" + {reconcile['ne_expected_count']} 条无证据"
            lines.append(f"- 期望网格：{expected_desc}（合计 {exp_total}）；实际 {obs_total:,}；"
                         f"缺 {len(missing)}、多 {len(extra)}。")
        if missing:
            sample = "；".join(
                f"{c}/{v}/{m}/r{r}/{ab}" for (c, v, m, r, ab) in missing[:10])
            lines.append(f"- 缺失条目（前 {min(len(missing), 10)} / 共 {len(missing)}）：{sample}")
        if extra:
            sample = "；".join(
                f"{c}/{v}/{m}/r{r}/{ab}" for (c, v, m, r, ab) in extra[:10])
            lines.append(f"- 多余条目（前 {min(len(extra), 10)} / 共 {len(extra)}）：{sample}")
        if ctx["R_ne"]:
            exp_vendors = len(reconcile.get("expected_vendors") or ctx["vendors"])
            lines.append(f"- 消融构成：{reconcile.get('gate_count')} 门禁 × {exp_vendors} 家 × 2 模式 × "
                         f"{ctx['R_ne']} 次重复 = {reconcile.get('ne_expected_count')} 条 no-evidence"
                         "（新增调用，不含完整证据组）。")
    else:
        rows = []
        for mode in ("fields", "stages"):
            for ablation in ("none", "no-evidence"):
                observed = obs.get((mode, ablation), 0)
                if observed:
                    rows.append([f"{ABLATION_LABELS[ablation]} · {MODE_LABELS[mode]}", "—", str(observed), "旧式（不适用）"])
        rows.append(["合计", "—", str(obs_total), "旧式（不适用）"])
        lines += md_table(["分组", "期望", "实际", "状态"], rows)
        lines.append("")
        lines.append("- 旧式单次 run：ledger 无 meta / mode / repeat / ablation 网格，不做 1,280 条核对；"
                     "上表为实际条目。")

    lines.append("")
    if errors:
        # 失败明细：按厂商 × 错误类型 × 证据组（配额/服务不可用与模型侧分开）
        lines += ["#### 7.1.1 失败明细（按厂商 × 错误类型 × 证据组）", ""]
        e_rows = []
        for vendor in ctx["vendors"]:
            full_v = [r for r in errors if r["vendor"] == vendor and r["ablation"] == "none"]
            ne_v = [r for r in errors if r["vendor"] == vendor and r["ablation"] == "no-evidence"]
            fq = sum(1 for r in full_v if r.get("error_kind") == "quota")
            fm = len(full_v) - fq
            nq = sum(1 for r in ne_v if r.get("error_kind") == "quota")
            nm = len(ne_v) - nq
            e_rows.append([vendor_display(ctx, vendor), str(len(full_v) + len(ne_v)),
                           str(fq + nq), str(fm + nm),
                           f"{len(full_v)}（配额 {fq} / 模型侧 {fm}）",
                           f"{len(ne_v)}（配额 {nq} / 模型侧 {nm}）"])
        full_e = [r for r in errors if r["ablation"] == "none"]
        ne_e = [r for r in errors if r["ablation"] == "no-evidence"]
        fq_all = sum(1 for r in full_e if r.get("error_kind") == "quota")
        nq_all = sum(1 for r in ne_e if r.get("error_kind") == "quota")
        e_rows.append(["合计", str(len(errors)), str(len(quota_errors)), str(len(model_errors)),
                       f"{len(full_e)}（配额 {fq_all} / 模型侧 {len(full_e) - fq_all}）",
                       f"{len(ne_e)}（配额 {nq_all} / 模型侧 {len(ne_e) - nq_all}）"])
        lines += md_table(["厂商", "失败合计", "配额/服务不可用", "模型侧空响应/超时",
                           "其中完整证据", "其中无证据"], e_rows)
        full_bits = []
        for vendor in ctx["vendors"]:
            fv = [r for r in full_e if r["vendor"] == vendor]
            if not fv:
                continue
            fq_v = sum(1 for r in fv if r.get("error_kind") == "quota")
            full_bits.append(f"{vendor_display(ctx, vendor)} {len(fv)}（配额 {fq_v} + 模型侧 {len(fv) - fq_v}）")
        lines += ["", f"- **分证据组**：完整证据失败 {len(full_e)} 条（配额/服务不可用 {fq_all} + 模型侧 "
                      f"{len(full_e) - fq_all}）；无证据失败 {len(ne_e)} 条（配额/服务不可用 {nq_all} + 模型侧 "
                      f"{len(ne_e) - nq_all}）；合计 {len(errors)} 条 = 配额/服务不可用 {len(quota_errors)} + "
                      f"模型侧 {len(model_errors)}。"
                      + (f"其中完整证据：{'、'.join(full_bits)}。" if full_bits else "")]
        lines.append("")
    lines += [
        f"- **失败/未作答**：失败（error 非空）{len(errors)} 条 = 配额/服务不可用 {len(quota_errors)} 条（服务侧）"
        f" + 模型侧空响应/超时 {len(model_errors)} 条；未作答/超时合计（模型侧）"
        f"{ctx.get('model_unanswered_total', sum(1 for r in records if not r['answered']))} 条（含 error 与 UNKNOWN/缺预测）；"
        f"配额/服务不可用 {ctx.get('quota_total', 0)} 条；未作答但 error 为空（答非所问/缺字段/UNKNOWN）"
        f"{len(ctx['unanswered_no_error'])} 条。",
        f"- **重试/尝试数**：总 attempts = {attempts['total']:,}（{attempts['entries']} 条）；"
        f"attempts > 1 的条目 {attempts['retried']} 条，累计额外尝试 {attempts['extra']:,} 次；最大 attempts = {attempts['max']}。"
        + (
            ("**超过 PLAN 的含重试上限 1,600**——因为 HTTP 429 也按 3 次尝试计（配额中断不是模型重试成功），"
             "如实记录，不凑数。")
            if attempts["over_budget"] and quota_errors else
            ("**超过 PLAN 的含重试上限 1,600**——重试成功条目与残余模型侧空响应/超时也计入 attempts，"
             "如实记录，不凑数。")
            if attempts["over_budget"] else
            "未超过 PLAN 的含重试上限 1,600。"
        ),
        f"- **重复/异常**：重复键 {len([a for a in ctx['anomalies'] if a.startswith('重复条目键')])} 条；"
        f"actual 不一致/缺失告警 {len([a for a in ctx['anomalies'] if a.startswith('案例') or a.startswith('error 非空') or a.startswith('未知')])} 条；"
        "详见附录 C。",
        "",
    ]
    return lines


# ====================================================================== 渲染：附录

def render_appendix(ctx: dict) -> list[str]:
    records = ctx["records"]
    vendors = ctx["vendors"]
    R = ctx["R_full"]
    lines = ["## 附录", ""]

    # A. 逐环节合成总判决矩阵
    lines += ["### A. 逐环节模式：合成总判决矩阵（完整证据）", ""]
    if "stages" in ctx["modes_observed"] and ctx["mode"] == "fields":
        matrix = compute_matrix(records, vendors, "stages", "none", ctx["case_order"], R, ctx["actual_by_case"])
        lines += [f"格 = {R} 次中合成总判决相符的次数；口径同 §3。", ""]
        lines += _matrix_table(matrix, vendors, R, ctx)
        lines.append("")
    elif ctx["mode"] == "stages":
        lines += ["本次 run 以逐环节模式为主表（旧式 stages 记录），矩阵已在 §3 给出，不重复。", ""]
    else:
        lines += ["本次 run 没有逐环节模式数据（—）。", ""]

    # B. 分环节相符率
    lines += ["### B. 逐环节模式：分环节相符率（完整证据）", ""]
    if "stages" in ctx["modes_observed"]:
        acc = compute_stage_accuracy(records, vendors, "none")
        headers = ["环节"] + [vendor_display(ctx, v) for v in vendors]
        rows = []
        for stage in STAGES:
            row = [stage]
            for vendor in vendors:
                item = acc[vendor].get(stage, {"ok": 0, "n": 0})
                row.append(fmt_rate(item["ok"], item["n"]) if item["n"] else "—")
            rows.append(row)
        rows.append(["**合计（行）**"] + [
            fmt_rate(sum(acc[v][s]["ok"] for s in STAGES), sum(acc[v][s]["n"] for s in STAGES))
            for v in vendors])
        lines += md_table(headers, rows)
        stage_note = ("注：每格 = 该环节行相符数 / 该厂商观测条目数（未作答条目的 8 行均不计对）；"
                      "合计行 n = 条目数 × 8。")
        if ctx.get("quota_total", 0) > 0:
            stage_note += "含配额中断的厂商 † 仅作观测口径展示，已作答子集见 §1.4。"
        lines += ["", stage_note, ""]
    else:
        lines += ["本次 run 没有逐环节模式数据（—）。", ""]

    # C. 失败与异常
    lines += ["### C. 失败 / 未作答明细与数据异常", ""]
    errors = ctx["errors"]
    quota_errors = ctx.get("quota_errors", [])
    model_errors = ctx.get("model_errors", [])
    lines.append(f"**失败（error 非空，{len(errors)} 条）**（配额/服务不可用 {len(quota_errors)}、"
                 f"模型侧 {len(model_errors)}）" + ("：" if errors else "：无。"))
    if errors:
        lines.append("")
        e_rows = []
        for r in errors[:150]:
            kind = "配额" if r.get("error_kind") == "quota" else "模型侧"
            e_rows.append([r["case"], r["vendor"], r["mode"], str(r["repeat"]), r["ablation"], kind,
                           str(r["attempts"]) if r["attempts"] is not None else "—",
                           _trim(r["error"], 90)])
        lines += md_table(["案例", "厂商", "模式", "重复", "消融", "类型", "attempts", "error（截断）"], e_rows)
        if len(errors) > 150:
            lines.append(f"（仅列前 150 / 共 {len(errors)} 条；完整清单见 ledger.json / entries.jsonl）")
        lines.append("")
    noerr = ctx["unanswered_no_error"]
    if noerr:
        lines.append(f"**未作答但 error 为空（答非所问/缺字段/UNKNOWN，{len(noerr)} 条）**："
                     + "、".join(f"{r['case']}/{r['vendor']}/{r['mode']}/r{r['repeat']}" for r in noerr[:30])
                     + ("…" if len(noerr) > 30 else ""))
        lines.append("")
    lines.append(f"**数据异常（{len(ctx['anomalies'])} 条）**：" + ("无。" if not ctx["anomalies"] else ""))
    for item in ctx["anomalies"][:50]:
        lines.append(f"- {item}")
    if len(ctx["anomalies"]) > 50:
        lines.append(f"- …其余 {len(ctx['anomalies']) - 50} 条见 ledger.json / 核对逻辑")
    lines.append("")

    # D. 案例清单
    lines += ["### D. 案例清单（来源 / 真实判决 / 标题或改动）", ""]
    if ctx["case_meta"]:
        rows = []
        for cid in ctx["case_order"]:
            item = ctx["case_meta"].get(cid) or {}
            kind = ctx["case_kinds"].get(cid, "—")
            kind_label = {"gate": "门禁", "variant": "变体"}.get(kind, kind)
            title = item.get("title") or "—"
            change = item.get("change")
            if change:
                title = f"{title}；改动：{change}"
            elif item.get("source_case"):
                title = f"{title}；源自 {item.get('source_case')}"
            rows.append([cid, kind_label, ctx["actual_by_case"].get(cid) or "—", _trim(title, 90)])
        lines += md_table(["案例", "来源", "真实判决", "标题 / 改动"], rows)
        lines.append("")
    else:
        lines.append("无案例元数据（—）。")
        lines.append("")
    return lines


# ====================================================================== 渲染：rules-v2 小样本复核（§8）

RULES2_HEADING = "## 8. 规则缺口复核：rules-v2 小样本（独立 run，不并入主 1,280）"
#: PLAN §21.5 P7 的设计口径：8 案 × 4 家 × 3 次 × 两字段 = 96 条（不随实际缺厂商而改口径说明）。
RULES2_DESIGN_TOTAL = 8 * 4 * 3
RULES2_DESIGN_CASES = ("var_g_sample_target_57_5", "var_q_sample_target_88",
                       "var_q_sample_target_75", "case_l_sample_point",
                       "case_b_clock", "case_g_real_hold",
                       "case_s_size_exact", "case_d_fit")
RULES2_TARGET_THREE = ("deepseek", "glm", "minimax")
RULES2_BGS_CASES = ("case_b_clock", "case_g_real_hold", "case_s_size_exact")


def _rules_profile_of_meta(meta) -> str | None:
    """读取 meta.rules_profile；兼容只写 meta.rules_profiles 的新/旧 ledger。"""
    if not isinstance(meta, dict):
        return None
    profile = meta.get("rules_profile")
    if isinstance(profile, str) and profile.strip():
        return profile.strip()
    profiles = meta.get("rules_profiles")
    if isinstance(profiles, list) and len(profiles) == 1 and isinstance(profiles[0], str):
        return profiles[0].strip()
    return None


def _entry_rule_profiles(ctx: dict) -> set[str]:
    """收集 entries 里显式记录的 rules_profile（旧条目无此字段则忽略）。"""
    out: set[str] = set()
    for rec in ctx.get("records") or []:
        raw = rec.get("raw")
        profile = raw.get("rules_profile") if isinstance(raw, dict) else None
        if isinstance(profile, str) and profile.strip():
            out.add(profile.strip())
    return out


def _prepare_rules2(main_ctx: dict, rules2_ctx: dict) -> dict:
    """校验并整理 §8 所需的两个 run；不合法时抛 ValueError（CLI 转成返回码 2）。"""
    if not isinstance(rules2_ctx, dict) or not rules2_ctx.get("records"):
        raise ValueError("--rules2-run 里没有可用条目（entries 为空）")
    p7_meta = rules2_ctx.get("meta") or {}
    profile = _rules_profile_of_meta(p7_meta)
    entry_profiles = _entry_rule_profiles(rules2_ctx)
    if profile is None and entry_profiles == {"rules-v2"}:
        # ledger.json 未收尾 / 缺失、load_run 回退读 entries.jsonl 时 meta 可能没有 rules_profile；
        # 只要所有显式记录的条目都是 rules-v2，就按 rules-v2 处理并在口径里如实标明来源。
        profile = "rules-v2"
    if profile != "rules-v2":
        raise ValueError(f"--rules2-run 的 meta.rules_profile 应为 rules-v2，实际为 {profile!r}")
    bad_profiles = sorted(p for p in entry_profiles if p != "rules-v2")
    if bad_profiles:
        raise ValueError("--rules2-run 的条目 rules_profile 必须全是 rules-v2，实际出现："
                         + "、".join(bad_profiles))
    modes = sorted({r["mode"] for r in rules2_ctx["records"]})
    if modes != ["fields"]:
        raise ValueError(f"--rules2-run 应为两字段（fields）run，实际 modes={modes}")
    ablations = sorted({r["ablation"] for r in rules2_ctx["records"]})
    if ablations != ["none"]:
        raise ValueError(f"--rules2-run 应为 ablation=none 的完整证据 run，实际 ablations={ablations}")

    main_meta = main_ctx.get("meta") or {}
    main_profile = _rules_profile_of_meta(main_meta)
    if main_profile not in (None, "rules-v1"):
        raise ValueError(f"主 run 的 meta.rules_profile 应为 rules-v1，实际为 {main_profile!r}；"
                         "rules-v2 必须用独立 run，不并入主 1,280")

    main_fields = [r for r in (main_ctx.get("records") or [])
                   if r["mode"] == "fields" and r["ablation"] == "none"]
    p7_records = [r for r in rules2_ctx["records"]
                  if r["mode"] == "fields" and r["ablation"] == "none"]
    observed_cases = {r["case"] for r in p7_records}
    meta_cases = [str(x) for x in (p7_meta.get("case_ids") or []) if str(x)]
    cases = [c for c in meta_cases if c in observed_cases]
    cases += sorted(observed_cases - set(cases))
    if not cases:
        raise ValueError("--rules2-run 没有可用的案例（fields/none）")
    p7_vendors = sorted({r["vendor"] for r in p7_records}, key=_vendor_key)
    if not p7_vendors:
        raise ValueError("--rules2-run 没有可用的厂商")

    main_cases = {r["case"] for r in main_fields}
    main_vendors = {r["vendor"] for r in main_fields}
    missing_main_cases = [c for c in cases if c not in main_cases]
    missing_main_vendors = [v for v in p7_vendors if v not in main_vendors]
    if missing_main_cases:
        raise ValueError("--rules2-run 的案例不在主 run 的 fields/none 条目中，无法做 v1 对照："
                         + "、".join(missing_main_cases))
    if missing_main_vendors:
        raise ValueError("--rules2-run 的厂商不在主 run 的 fields/none 条目中，无法做 v1 对照："
                         + "、".join(missing_main_vendors))

    try:
        meta_repeat = int(p7_meta.get("repeat") or 0)
    except (TypeError, ValueError):
        meta_repeat = 0
    R = max(1, meta_repeat or max((r["repeat"] for r in p7_records), default=1))
    main_cases_observed = {r["case"] for r in main_fields if r["case"] in set(cases)
                           and r["vendor"] in set(p7_vendors) and 1 <= r["repeat"] <= R}
    missing_in_main = [c for c in cases if c not in main_cases_observed]
    if missing_in_main:
        raise ValueError("主 run 缺少 rules-v2 复核所需的 fields/none 条目："
                         + "、".join(missing_in_main))

    def _case_map(records):
        out = {}
        for r in records:
            if (r["case"] in set(cases) and r["vendor"] in set(p7_vendors)
                    and 1 <= r["repeat"] <= R):
                out[(r["case"], r["vendor"], r["repeat"])] = r
        return out

    v1_map = _case_map(main_fields)
    v2_map = _case_map(p7_records)
    expected_per_vendor = len(cases) * R
    vendor_counts = Counter(v for (_c, v, _r) in v2_map)
    complete_vendors = [v for v in p7_vendors
                        if vendor_counts.get(v, 0) >= expected_per_vendor]
    # 只把「已跑满」的厂商纳入 v1/v2 的 x/y 与关键检查；Kimi 补跑中途的少量条目只展示在预测列，
    # 避免拿残缺 Kimi 计入分母得到假的负向「变化」。没有厂商跑满时退回按已出现厂商对齐。
    aligned_vendors = complete_vendors or list(p7_vendors)
    incomplete_vendors = [(v, vendor_counts.get(v, 0)) for v in p7_vendors
                          if vendor_counts.get(v, 0) < expected_per_vendor]
    slots = len(aligned_vendors) * R
    actual_by_case: dict[str, str | None] = {}
    for cid in cases:
        vals = [r["actual_verdict"] for r in p7_records
                if r["case"] == cid and r["actual_verdict"]]
        if not vals:
            vals = [r["actual_verdict"] for r in main_fields
                    if r["case"] == cid and r["actual_verdict"]]
        actual_by_case[cid] = vals[0] if vals else None
    return {
        "p7_meta": p7_meta,
        "profile": profile,
        "profile_from_entries": _rules_profile_of_meta(p7_meta) is None and profile == "rules-v2",
        "main_profile": main_profile,
        "cases": cases,
        "p7_vendors": p7_vendors,
        "aligned_vendors": aligned_vendors,
        "incomplete_vendors": incomplete_vendors,
        "expected_per_vendor": expected_per_vendor,
        "vendor_counts": dict(vendor_counts),
        "vendor_cols": list(VENDOR_ORDER) + [v for v in p7_vendors if v not in VENDOR_ORDER],
        "R": R,
        "slots": slots,
        "v1_map": v1_map,
        "v2_map": v2_map,
        "actual_by_case": actual_by_case,
        "p7_records": p7_records,
        "p7_errors": list(rules2_ctx.get("errors")
                          if rules2_ctx.get("errors") is not None
                          else [r for r in rules2_ctx["records"] if r["error"]]),
        "p7_empty": list(rules2_ctx.get("empty_errors") or []),
        "p7_quota": list(rules2_ctx.get("quota_errors") or []),
        "p7_unanswered": sum(1 for r in rules2_ctx["records"] if not r["answered"]),
    }


def _rules2_correct(case_map: dict, case: str, vendors, R: int) -> int:
    return sum(1 for vendor in vendors for rep in range(1, R + 1)
               if (rec := case_map.get((case, vendor, rep))) is not None
               and rec["verdict_result"] == RESULT_MATCH)


def _rules2_count(case_map: dict, case: str, vendors, R: int, predicate) -> int:
    return sum(1 for vendor in vendors for rep in range(1, R + 1)
               if (rec := case_map.get((case, vendor, rep))) is not None and predicate(rec))


def _rules2_is_conservative(rec: dict) -> bool:
    """与主表「保守」同口径：预测 FAIL/PENDING 而门禁 PASS。"""
    return (rec["verdict_result"] == RESULT_MISMATCH
            and rec["predicted"] in ("FAIL", "PENDING")
            and rec["actual_verdict"] == "PASS")


def _rules2_pred_cell(view: dict, case: str, vendor: str) -> str:
    """该案该厂商 R 次预测串；缺失/未答/未跑分别用 缺/未答/—（未跑）。"""
    R = view["R"]
    p7_vendors = set(view["p7_vendors"])
    if vendor not in p7_vendors:
        return "—（未跑）"
    bits = []
    for rep in range(1, R + 1):
        rec = view["v2_map"].get((case, vendor, rep))
        if rec is None:
            bits.append("缺")
        elif not rec["answered"]:
            bits.append("未答")
        else:
            bits.append(rec["predicted"] or "未答")
    return "/".join(bits)


def _rules2_all_fail(view: dict, case_map: dict, case: str, vendors, R: int) -> tuple[bool, int, int, int]:
    """返回 (是否全 FAIL, FAIL 数, 缺条目数, 未作答数)；要求所有 slots 都有作答且全 FAIL。"""
    slots = len(vendors) * R
    recs = [case_map.get((case, v, rep)) for v in vendors for rep in range(1, R + 1)]
    present = [rec for rec in recs if rec is not None]
    answered = [rec for rec in present if rec["answered"]]
    fails = sum(1 for rec in answered if rec["predicted"] == "FAIL")
    missing = slots - len(present)
    unanswered = len(present) - len(answered)
    return (missing == 0 and unanswered == 0 and fails == slots, fails, missing, unanswered)


def render_rules2(main_ctx: dict, rules2_ctx: dict) -> list[str]:
    """§8：rules-v2 小样本复核；独立 run，不并入主 1,280 的任何主表/排名。"""
    view = _prepare_rules2(main_ctx, rules2_ctx)
    cases = view["cases"]
    p7_vendors = view["p7_vendors"]
    aligned_vendors = view["aligned_vendors"]
    incomplete_vendors = view["incomplete_vendors"]
    expected_per_vendor = view["expected_per_vendor"]
    R = view["R"]
    slots = view["slots"]
    v1_map, v2_map = view["v1_map"], view["v2_map"]
    vendor_cols = view["vendor_cols"]
    missing_vendors = [v for v in VENDOR_ORDER if v not in p7_vendors]
    missing_design_cases = [c for c in RULES2_DESIGN_CASES if c not in cases]
    observed_total = len(view["p7_records"])
    aligned_grid_total = len(cases) * slots
    design_gap = RULES2_DESIGN_TOTAL - observed_total
    gap_text = (f"尚缺 {design_gap} 条" if design_gap >= 0 else f"超出 {abs(design_gap)} 条")
    p7_path = _rel(rules2_ctx["ledger_path"]) if rules2_ctx.get("ledger_path") else "—"
    p7_run = _rel(rules2_ctx["run_dir"]) if rules2_ctx.get("run_dir") else "—"
    main_profile = view["main_profile"] or "rules-v1（主 run 未记录 rules_profile，按默认）"
    missing_names = "、".join(vlabel(v) for v in missing_vendors) or "无"
    aligned_names = "/".join(vlabel(v) for v in aligned_vendors)
    vendor_names = "/".join(vlabel(v) for v in p7_vendors)

    lines = [RULES2_HEADING, "",
             "> 独立 run 的 rules-v2 小样本复核：只回答「题面规则缺口是否闭合」，**不并入主 1,280**，"
             "不参与 §1–§7 的主表、共同点、消融、排名或错误分类。", ""]
    lines += ["### 8.1 口径与数据", ""]
    profile_note = view["profile"]
    if view.get("profile_from_entries"):
        profile_note += "（ledger meta 缺失，由全部条目的 rules_profile 推导）"
    lines.append(f"- **独立 run**：`{p7_path}`（run：`{p7_run}`）；"
                 "入口：`python tools/eval_report.py --run <主 run> --rules2-run <run>`；"
                 f"`meta.rules_profile={profile_note}`；主 run `meta.rules_profile={main_profile}`。")
    if observed_total == RULES2_DESIGN_TOTAL and len(aligned_vendors) == len(VENDOR_ORDER):
        actual_desc = (f"本次实际 {len(cases)} 案 × {len(aligned_vendors)} 家 × {R} 次 = "
                       f"{observed_total} 条，与设计口径一致")
    elif observed_total == aligned_grid_total and aligned_vendors == p7_vendors:
        actual_desc = (f"本次实际 {len(cases)} 案 × {len(aligned_vendors)} 家 × {R} 次 = "
                       f"{observed_total} 条（设计 96 条，{gap_text}）")
    else:
        actual_desc = (f"本次实际 {observed_total} 条（已跑满 {len(aligned_vendors)} 家 × "
                       f"{R} 次、{len(cases)} 案 = {aligned_grid_total} 条；设计 96 条，"
                       f"{gap_text}）")
    lines.append(f"- **设计口径**：8 案 × 4 家 × 3 次 × 两字段（fields/none）= 96 条；{actual_desc}。")
    if missing_vendors:
        lines.append(f"- **厂商与补跑**：当前 run 只有 {vendor_names} {len(p7_vendors)} 家（缺 {missing_names}，未跑）；"
                     "表格按实际厂商渲染，未跑的厂商列显示「—（未跑）」；"
                     "Kimi 补跑后重新生成即自动变为 4 家 96 条，无需改代码。")
    elif incomplete_vendors:
        inc = "、".join(f"{vlabel(v)} {got}/{expected_per_vendor}" for v, got in incomplete_vendors)
        lines.append(f"- **厂商与补跑**：run 里已出现 {vendor_names}，但仍有厂商条目未跑满：{inc}；"
                     f"x/y 与关键检查按已跑满的 {aligned_names}（{len(aligned_vendors)} 家）对齐，"
                     "未跑满厂商的已有条目只展示在预测列（缺的重复显示「缺」），跑满后重新生成即自动纳入。")
    else:
        lines.append(f"- **厂商**：四家齐全（{vendor_names}），每案每家 {R} 次均完整。")
    if missing_design_cases:
        lines.append("- **案例覆盖**：本次 run 缺设计案例：" + "、".join(f"`{c}`" for c in missing_design_cases) + "。")
    lines += [
        "- **规则差异**：rules-v2 只在 `RULES` 末尾追加两条澄清——「采样点容差 2.5 个百分点」与「verified 语义」；"
        "不改判据/门禁、不加答案、不改输入数据。主 1,280 仍为 rules-v1，本节的 v2 数据不混入主表。",
        f"- **口径对齐**：§8 只统计 `fields` / `ablation=none` 条目；v1 取主 run 的 fields/none，"
        f"并与 v2 使用同一批已跑满厂商（{aligned_names}）× {R} 次 = {slots} 条/案，保证可比。"
        + ("当前 v2 缺厂商，v1/v2 均按实际 " + str(len(p7_vendors)) + " 家对齐，不拿 v1 的四家数去比 v2 的三家数；"
           if missing_vendors else
           ("未跑满厂商不计入 x/y，只在预测列展示；跑满后自动纳入。" if incomplete_vendors else "")),
        f"- **未作答/失败**：v2 run 失败/未作答 {len(view['p7_errors'])} 条（空响应类 {len(view['p7_empty'])}、"
        f"配额/服务不可用 {len(view['p7_quota'])}；模型侧未作答合计 {view['p7_unanswered']} 条）。"
        "照实记「未作答/超时」，进 n、不进分子，不补 0；v1 主 run 的模型侧未作答同口径处理。",
        "- **正确** = 判决相符（`comparison.verdict.result == 相符`）；两字段模式的「决定环节」不参与 §8 的 x/y 计数。",
        "",
    ]

    # 8.2 逐案表
    lines += ["### 8.2 逐案对照（两字段，v1 = 主 run rules-v1，v2 = 本次 rules-v2）", ""]
    headers = ["案例", "实际", f"v1 正确/{slots}（主 run fields/none）", f"v2 正确/{slots}", "变化"] + \
              [vlabel(v) for v in vendor_cols]
    rows = []
    case_v1 = {}
    case_v2 = {}
    for cid in cases:
        k1 = _rules2_correct(v1_map, cid, aligned_vendors, R)
        k2 = _rules2_correct(v2_map, cid, aligned_vendors, R)
        case_v1[cid], case_v2[cid] = k1, k2
        delta = k2 - k1
        delta_s = f"{delta:+d}" if delta else "0"
        rows.append([cid, view["actual_by_case"].get(cid) or "—",
                     f"{k1}/{slots}", f"{k2}/{slots}", delta_s] +
                    [_rules2_pred_cell(view, cid, v) for v in vendor_cols])
    lines += md_table(headers, rows)
    denom_note = (f"分母 {slots} = 当前 v2 run 实际厂商数 {len(aligned_vendors)} × 重复 {R} 次；"
                  f"v1 按同一批厂商/次数对齐；四家齐全且重复 3 次时分母为 12。"
                  if not incomplete_vendors else
                  f"分母 {slots} = 已跑满厂商数 {len(aligned_vendors)} × 重复 {R} 次；"
                  f"v1 按同一批厂商/次数对齐；未跑满厂商只在预测列展示、不计入 x/y。")
    lines += ["", "注：" + denom_note,
              "预测串按重复 1…" + str(R) + " 顺序：`PASS`/`FAIL`/`PENDING` 为模型预测，"
              "`未答` = 空响应/超时/未作答，`缺` = 该重复无条目，`—（未跑）` = 该厂商尚未跑。", ""]

    # 8.3 关键检查
    lines += ["### 8.3 关键检查（全部由数据计算）", ""]
    target_three = [v for v in RULES2_TARGET_THREE if v in aligned_vendors]
    target_slots = len(target_three) * R

    def _case_or_missing(cid: str) -> bool:
        if cid in cases:
            return True
        lines.append(f"- **`{cid}`**：本次 v2 run 未包含该案（—）。")
        return False

    # (1) var_g_sample_target_57_5
    cid = "var_g_sample_target_57_5"
    if _case_or_missing(cid):
        k1, k2 = case_v1[cid], case_v2[cid]
        tt_v2 = _rules2_correct(v2_map, cid, target_three, R)
        need = math.ceil(2 * target_slots / 3) if target_slots else 0
        passed = target_slots > 0 and tt_v2 >= need
        kimi_note = "Kimi 未跑"
        if "kimi" in aligned_vendors:
            kimi_pass = _rules2_count(v2_map, cid, ["kimi"], R,
                                      lambda r: r["answered"] and r["predicted"] == "PASS")
            kimi_note = f"Kimi PASS {kimi_pass}/{R}（要求 PASS）"
        elif "kimi" in p7_vendors:
            kimi_note = (f"Kimi 未跑满（{view['vendor_counts'].get('kimi', 0)}/"
                         f"{expected_per_vendor}，未计入）")
        lines.append(
            f"- **`{cid}`（实际 {view['actual_by_case'].get(cid) or '—'}）**："
            f"v1 {k1}/{slots} → v2 {k2}/{slots}（{k2 - k1:+d}）；"
            f"目标三家（{'/'.join(vlabel(v) for v in target_three) or '无'}）v2 {tt_v2}/{target_slots}，"
            f"≥{need}/{target_slots} **{'达标' if passed else '未达标'}**；{kimi_note}。"
        )

    # (2) var_q_sample_target_75 / case_l_sample_point 是否仍全 FAIL
    for cid in ("var_q_sample_target_75", "case_l_sample_point"):
        if not _case_or_missing(cid):
            continue
        all_fail, fails, missing, unanswered = _rules2_all_fail(view, v2_map, cid, aligned_vendors, R)
        v1_all_fail, v1_fails, v1_missing, v1_unanswered = _rules2_all_fail(
            view, v1_map, cid, aligned_vendors, R)
        extra_bits = []
        if missing:
            extra_bits.append(f"缺 {missing}")
        if unanswered:
            extra_bits.append(f"未答 {unanswered}")
        extra = ("，" + "，".join(extra_bits)) if extra_bits else ""
        v1_bits = []
        if v1_missing:
            v1_bits.append(f"缺 {v1_missing}")
        if v1_unanswered:
            v1_bits.append(f"未答 {v1_unanswered}")
        v1_extra = ("，" + "，".join(v1_bits)) if v1_bits else ""
        lines.append(
            f"- **`{cid}`（实际 {view['actual_by_case'].get(cid) or '—'}）是否仍全 FAIL**："
            f"**{'是' if all_fail else '否'}**（v2 FAIL {fails}/{slots}{extra}；v1 {'全 FAIL' if v1_all_fail else '非全 FAIL'}"
            f"（FAIL {v1_fails}/{slots}{v1_extra}））。"
        )

    # (3) var_q_sample_target_88 变化
    cid = "var_q_sample_target_88"
    if _case_or_missing(cid):
        lines.append(
            f"- **`{cid}`（实际 {view['actual_by_case'].get(cid) or '—'}）变化**："
            f"v1 {case_v1[cid]}/{slots} → v2 {case_v2[cid]}/{slots}（{case_v2[cid] - case_v1[cid]:+d}）。"
        )

    # (4) case_d_fit 过度自信
    cid = "case_d_fit"
    if _case_or_missing(cid):
        o1 = _rules2_count(v1_map, cid, aligned_vendors, R, lambda r: r["verdict_result"] == RESULT_OVER)
        o2 = _rules2_count(v2_map, cid, aligned_vendors, R, lambda r: r["verdict_result"] == RESULT_OVER)
        lines.append(
            f"- **`{cid}`（实际 {view['actual_by_case'].get(cid) or '—'}）过度自信次数**："
            f"v1 {o1} → v2 {o2}（分母 {slots}；v2 {'无过度自信' if o2 == 0 else '仍有过度自信'}）。"
        )

    # (5) B/G/S 保守误判
    bits, bgs1, bgs2 = [], 0, 0
    for cid in RULES2_BGS_CASES:
        if cid not in cases:
            bits.append(f"`{cid}` 未跑")
            continue
        c1 = _rules2_count(v1_map, cid, aligned_vendors, R, _rules2_is_conservative)
        c2 = _rules2_count(v2_map, cid, aligned_vendors, R, _rules2_is_conservative)
        bgs1 += c1
        bgs2 += c2
        bits.append(f"`{cid}` v1 {c1} → v2 {c2}")
    lines.append(f"- **B/G/S 保守误判次数**（预测 FAIL/PENDING 而实际 PASS；分母 {slots}/案）："
                 + "；".join(bits) + f"（合计 v1 {bgs1} → v2 {bgs2}）。")

    # (6) 总览
    total_slots = len(cases) * slots
    total_v1 = sum(case_v1.values())
    total_v2 = sum(case_v2.values())
    lines.append(f"- **合计（判决相符）**：v1 {total_v1}/{total_slots} → v2 {total_v2}/{total_slots}"
                 f"（{total_v2 - total_v1:+d}）；v2 未作答/失败 {len(view['p7_errors'])} 条已计入分母。")
    lines.append("")

    # 8.4 结论与边界
    lines += ["### 8.4 结论与边界", "",
              "- **是否转正另议**：本节只判断题面规则缺口是否闭合，**不自动把 rules-v2 转正**；"
              "是否将 rules-v2 设为默认并全量重跑另议（PLAN §21.5 P7b，需用户确认）。",
              "- **主表仍是 rules-v1**：主 1,280 的 §1–§7 主表、共同点、矩阵、错误分类、稳定性与消融全部不变；"
              "§8 不参与主表、排名或 Δ 比较。",
              f"- **小样本与口径**：本次实际 {observed_total} 条（按已跑满 {len(aligned_vendors)} 家 × {R} 次对齐）；"
              + ("Kimi 未补跑，结论只覆盖当前 " + str(len(aligned_vendors)) + " 家；补跑后重新生成即可。"
                 if missing_vendors else
                 ("四家均已出现但仍有厂商条目未跑满（"
                  + "、".join(f"{vlabel(v)} {got}/{expected_per_vendor}" for v, got in incomplete_vendors)
                  + "）；x/y 与关键检查只覆盖已跑满厂商，跑满后重新生成。"
                  if incomplete_vendors else "四家齐全。"))
              + " §8 数字不得与主 1,280 混算或外推为全量能力结论。",
              "- **规则边界**：rules-v2 只追加两条澄清，不改门禁/答案/输入；门禁正确性仍由变异自证、复验、修复与手册页码保证。",
              ""]
    return lines


# ====================================================================== 组装与入口

def render_raw_log(ctx: dict) -> list[str]:
    """原始追加日志 vs 最终 ledger：把重试、重复与选择性加预算摆到明面上。"""
    raw = ctx.get("raw_log") or {}
    j = raw.get("entries_jsonl") or {}
    l = raw.get("ledger") or {}
    if not j and not l:
        return []
    rows = [
        ["entries.jsonl（追加日志）", f"{j.get('rows', 0):,}", f"{j.get('unique', 0):,}",
         f"{j.get('attempts', 0):,}", f"{j.get('errors', 0):,}", f"{j.get('r429', 0):,}"],
        ["ledger.json（最终）", f"{l.get('rows', 0):,}", f"{l.get('unique', 0):,}",
         f"{l.get('attempts', 0):,}", f"{l.get('errors', 0):,}", f"{l.get('r429', 0):,}"],
    ]
    lines = ["## 9. 原始追加日志与最终台账", ""]
    lines += md_table(["文件", "行/条", "唯一键", "attempts", "error", "HTTP 429"], rows)
    lines += ["",
              "`entries.jsonl` 是追加日志：重试与后续成功会留下重复行，旧失败仍留在文件里；"
              "主表、共同点与消融都以 `ledger.json` 去重后的条目为准。"
              "两列都保留，避免「最终台账无 429」被读成「从未发生过 429」。", ""]
    if j.get("max6000"):
        vendors = "/".join(j.get("max6000_vendors") or []) or "未知厂商"
        lines += [f"- max_tokens=6000 的条目 **{j['max6000']}**（{vendors}），成功 **{j.get('max6000_ok', 0)}** / "
                  f"失败 **{j['max6000'] - j.get('max6000_ok', 0)}**；这是 4000 token 截断后的重试，"
                  "属于选择性加预算，attempts 已计入上表。", ""]
    redacted = any(bool(r.get("redact_input")) for r in ctx.get("records") or [])
    lines += [f"- 本次题面：`redact_input={redacted}`"
              + ("（已剥离 title/description、note、provenance 与 gate 字段）" if redacted
                 else "（原 rules-v1 题面，含 case 叙事与 note）") + "。",
              "- 变异自证先跑原案例基线；目标环节基线已同判的变异计入「未隔离」，不算击杀，"
              "见 `cases/MUTATION.md`。", ""]
    return lines


NOLEAK_HEADING = "## 10. 无泄漏复核：rules-v3 + `--redact-input`（独立 run，不并入主 1,280）"


def render_noleak(main_ctx: dict, nl_ctx: dict) -> list[str]:
    """把一版剥离答案线索的独立 run 追加到报告末尾，不改主表口径。"""
    if not isinstance(nl_ctx, dict) or not nl_ctx.get("records"):
        raise ValueError("--noleak-run 里没有可用条目（entries 为空）")
    meta = nl_ctx.get("meta") or {}
    profile = _rules_profile_of_meta(meta)
    entry_profiles = _entry_rule_profiles(nl_ctx)
    if profile is None and entry_profiles == {"rules-v3"}:
        profile = "rules-v3"
    if profile != "rules-v3":
        raise ValueError(f"--noleak-run 的 meta.rules_profile 应为 rules-v3，实际为 {profile!r}")
    bad = sorted(p for p in entry_profiles if p != "rules-v3")
    if bad:
        raise ValueError("--noleak-run 的条目 rules_profile 必须全是 rules-v3，实际出现：" + "、".join(bad))
    records = nl_ctx["records"]
    if not all(r.get("redact_input") for r in records):
        raise ValueError("--noleak-run 的条目必须全部 redact_input=true")
    ablations = sorted({r["ablation"] for r in records})
    if ablations != ["none"]:
        raise ValueError(f"--noleak-run 应为 ablation=none，实际为 {ablations}")
    vendors = list(nl_ctx.get("vendors") or nl_ctx.get("observed_vendors") or [])
    vendors = [v for v in vendors if any(r["vendor"] == v for r in records)]
    modes = sorted({r["mode"] for r in records})
    cases = nl_ctx.get("case_order") or sorted({r["case"] for r in records})
    repeats = sorted({r.get("repeat", 1) for r in records})
    total = len(records)
    answered = sum(1 for r in records if r.get("answered"))
    errors = sum(1 for r in records if r.get("error"))
    raw_run = nl_ctx.get("run_dir") or meta.get("run_dir") or "—"
    try:
        run_disp = Path(raw_run).resolve().relative_to(REPO).as_posix()
    except (OSError, ValueError):
        run_disp = str(raw_run)
    lines = [NOLEAK_HEADING, "",
             f"- run：`{run_disp}`；"
             f"案 {len(cases)} 个 × 厂商 {len(vendors)} 家 × 模式 {len(modes)} 个 × 重复 {repeats}；共 {total} 条；"
             f"已作答 {answered}，未作答 {total - answered}（其中 error {errors}）。",
             "- 题面：`redact_input=true`（去掉 case title/description、constraints 的 note/provenance/gate 与注释字段）；"
             "规则：`rules-v3`（在 rules-v1/v2 上追加当前新板语义、new_source、构建绑定、IRQ/DMA 与来源类型）。",
             "- 该 run 使用**当前门禁**与当前 40 个 eval 案例；主表 1,280 条仍是旧 rules-v1、旧题面与旧门禁。"
             "两者不合并、不逐案比较；本条只回答「不开答案线索时还能不能复现当前门禁」。"]
    retried6000 = sum(1 for r in records if r.get("max_tokens") == 6000)
    if retried6000:
        lines += [f"- 其中 {retried6000} 条使用过 6000 token 预算（对空响应重试）；最终 error {errors} 条。"]
    if len(repeats) == 1 or max(repeats) == 1:
        lines += ["- 本版是 1 次重复、无消融的复核样本；样本小，只作方向性证据，不替代主表的重复/消融结论。"]
    lines += [""]
    rows = []
    for vendor in vendors:
        for mode in ("fields", "stages"):
            stats = compute_mode_stats(records, [vendor], mode, "none", max(repeats) if repeats else 1)[vendor]
            n = stats["n"]
            if not n:
                continue
            unanswered = (stats["unanswered"] or 0) + (stats["quota"] or 0)
            rows.append([
                vlabel(vendor), mode, str(n), fmt_rate(stats["matched"], n),
                fmt_rate(stats["stage_ok"], stats["stage_n"]),
                str(unanswered) if unanswered else "0",
                str(sum(1 for r in records if r["vendor"] == vendor and r["mode"] == mode and r.get("error"))),
            ])
    lines += md_table(["厂商", "模式", "n", "总判决相符", "决定环节 / 逐环节", "未作答", "error"], rows)
    lines += ["", "逐条作答与错误明细见该 run 的 `LEDGER.md`/`ledger.json`；"
              "主表与 rules-v2 复核见 §1–§8。", ""]
    return lines


def build_report(ctx: dict, now: str | None = None, rules2: dict | None = None,
                 noleak: dict | None = None) -> str:
    now = now or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    lines: list[str] = []
    lines += render_meta(ctx, now)
    lines += render_main(ctx)
    lines += render_common(ctx)
    lines += render_matrix(ctx)
    lines += render_errors(ctx)
    lines += render_stability(ctx)
    lines += render_ablation(ctx)
    lines += render_limits(ctx, now)
    lines += render_appendix(ctx)
    if rules2 is not None:
        lines += render_rules2(ctx, rules2)
    lines += render_raw_log(ctx)
    if noleak is not None:
        lines += render_noleak(ctx, noleak)
    return "\n".join(lines).rstrip() + "\n"


def _raw_log_stats(records) -> dict:
    rows = [r for r in (records or []) if isinstance(r, dict)]
    keys = set()
    for r in rows:
        mode = r.get("mode") if r.get("mode") in ("fields", "stages") else (
            "stages" if isinstance(r.get("comparison"), dict) and "stages" in r["comparison"]
            and "stage" not in r["comparison"] else "fields")
        try:
            repeat = max(1, int(r.get("repeat") if r.get("repeat") is not None else 1))
        except (TypeError, ValueError):
            repeat = 1
        keys.add((str(r.get("case")), str(r.get("vendor")), mode, repeat,
                  r.get("ablation") or "none"))
    max6000 = [r for r in rows if r.get("max_tokens") == 6000]
    return {
        "rows": len(rows),
        "unique": len(keys),
        "attempts": sum(int(r.get("attempts") or 0) for r in rows),
        "errors": sum(1 for r in rows if r.get("error")),
        "r429": sum(1 for r in rows if "429" in str(r.get("error") or "")),
        "max6000": len(max6000),
        "max6000_ok": sum(1 for r in max6000 if not r.get("error")),
        "max6000_vendors": sorted({str(r.get("vendor")) for r in max6000 if r.get("vendor")}),
    }


def load_run(run_path, cases_dir=None) -> dict:
    """读 run 目录（ledger.json，或回退 entries.jsonl）→ analyze_entries 的 ctx。"""
    p = Path(run_path)
    if p.is_file():
        ledger_path = p
        run_dir = p.parent
    else:
        run_dir = p
        ledger_path = p / "ledger.json"
    notes: list[str] = []
    raw_entries = None
    meta: dict = {}
    generated_at = None
    source_path = ledger_path
    if ledger_path.is_file():
        try:
            data = json.loads(ledger_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"读不了 {ledger_path}：{exc}") from exc
        if isinstance(data, list):
            raw_entries = data
        elif isinstance(data, dict):
            raw_entries = data.get("entries") or []
            meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
            generated_at = data.get("generated_at")
        else:
            raise ValueError(f"{ledger_path} 顶层既不是对象也不是数组")
    jsonl = run_dir / "entries.jsonl"
    jsonl_records: list[dict] = []
    if jsonl.is_file():
        for line in jsonl.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                jsonl_records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    raw_log = {
        "entries_jsonl": _raw_log_stats(jsonl_records),
        "ledger": _raw_log_stats(raw_entries or []),
    }
    # ledger.json 在退出时写；若 run 中途被 kill / 续跑尚未收尾，entries.jsonl 可能更新。
    # entries.jsonl 是追加日志：--retry-errors 会让它比合并后的 ledger.json 更长（含旧重复行）。
    # 因此先按唯一键数比较，其次看 mtime；ledger 覆盖同样多的唯一键且不旧于 entries.jsonl 时，
    # 以合并去重后的 ledger 为准，避免把正常续跑误判成「重复条目」。
    def _unique_key_count(items) -> int:
        keys = set()
        for raw in items or []:
            if not isinstance(raw, dict):
                continue
            rec = normalize_entry(raw)
            keys.add((rec["case"], rec["vendor"], rec["mode"], rec["repeat"], rec["ablation"]))
        return len(keys)

    ledger_mtime = ledger_path.stat().st_mtime if ledger_path.is_file() else -1.0
    jsonl_mtime = jsonl.stat().st_mtime if jsonl.is_file() else -1.0
    ledger_unique = _unique_key_count(raw_entries)
    jsonl_unique = _unique_key_count(jsonl_records)
    prefer_jsonl = (
        raw_entries is None or not raw_entries
        or jsonl_unique > ledger_unique
        or (jsonl_unique == ledger_unique and jsonl_mtime > ledger_mtime)
    )
    if jsonl_records and prefer_jsonl:
        if raw_entries is not None and raw_entries:
            if jsonl_unique > ledger_unique:
                notes.append(f"entries.jsonl（{jsonl_unique} 个唯一键）比 ledger.json"
                             f"（{ledger_unique} 个唯一键）更全，改读 entries.jsonl（ledger 可能未收尾）")
            else:
                notes.append(f"entries.jsonl 比 ledger.json 更新（唯一键 {jsonl_unique} vs {ledger_unique}），"
                             "改读 entries.jsonl（ledger 可能未收尾）")
        elif raw_entries is not None:
            notes.append("ledger.json 的 entries 为空，改读 entries.jsonl")
        raw_entries = jsonl_records
        source_path = jsonl
        notes.append(f"从 entries.jsonl 读取 {len(raw_entries)} 条（run 可能未正常收尾）")
    if raw_entries is None:
        raise FileNotFoundError(f"{ledger_path} 不存在，也没有 entries.jsonl（{run_dir}）")
    run_json: dict = {}
    rj = run_dir / "run.json"
    if rj.is_file():
        try:
            loaded = json.loads(rj.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                run_json = loaded
        except (OSError, json.JSONDecodeError):
            run_json = {}

    raw_ids: list[str] = []
    for raw in raw_entries:
        if isinstance(raw, dict) and raw.get("case") is not None:
            cid = str(raw.get("case"))
            if cid not in raw_ids:
                raw_ids.append(cid)
    for cid in (meta.get("case_ids") or []):
        if str(cid) not in raw_ids:
            raw_ids.append(str(cid))
    looks_eval = any(isinstance(raw, dict) and any(k in raw for k in ("mode", "repeat", "ablation"))
                     for raw in raw_entries)
    if looks_eval and not cases_dir and not meta.get("cases_dir") and (REPO / "eval_cases").is_dir():
        # ledger 缺失 / 中途读 entries.jsonl 时没有 meta.cases_dir；按仓库 eval_cases 读全 40 案，
        # 这样缺失条目会被如实记为「缺」，而不是把期望网格缩成已出现的案例。
        meta["cases_dir"] = "eval_cases"
        notes.append("ledger 无 meta.cases_dir，按仓库 eval_cases/ 读取案例元数据")
    case_meta = load_case_meta(raw_ids, meta=meta, cases_dir=cases_dir, run_dir=run_dir)
    ctx = analyze_entries(raw_entries, meta=meta, case_meta=case_meta, run_dir=run_dir, run_json=run_json)
    ctx["generated_at"] = generated_at
    ctx["ledger_path"] = source_path
    ctx["run_dir"] = run_dir
    ctx["load_notes"] = notes
    ctx["raw_log"] = raw_log
    return ctx


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="从 runs/<ts>-eval/ledger.json 生成 EVAL.md（六张表）")
    ap.add_argument("--run", required=True, help="run 目录（含 ledger.json）或 ledger.json 文件路径")
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="输出 EVAL.md 路径（默认仓库根目录 EVAL.md）")
    ap.add_argument("--cases-dir", default=None,
                    help="案例元数据目录（默认 meta.cases_dir，其次 eval_cases/、cases/）")
    ap.add_argument("--copy-to-run", action="store_true", help="同时在 run 目录写一份 EVAL.md")
    ap.add_argument("--rules2-run", default=None,
                    help="P7 rules-v2 小样本 run 目录（含 ledger.json）；给定时在报告末尾追加 §8 "
                         "（独立 run，不并入主 1,280），要求 meta.rules_profile=rules-v2")
    ap.add_argument("--noleak-run", default=None,
                    help="无泄漏复核 run 目录（rules-v3 + redact_input）；给定之时在报告末尾追加 §10"
                         "（独立 run，不并入主 1,280）")
    args = ap.parse_args(argv)

    run_path = Path(args.run)
    if not run_path.is_absolute():
        run_path = Path.cwd() / run_path
    try:
        ctx = load_run(run_path, cases_dir=args.cases_dir)
    except (FileNotFoundError, ValueError) as exc:
        print(f"eval_report: {exc}", file=sys.stderr)
        return 2
    if not ctx["records"]:
        print(f"eval_report: {run_path} 里没有 entries，无法生成报告", file=sys.stderr)
        return 2
    rules2_ctx = None
    if args.rules2_run:
        r2_path = Path(args.rules2_run)
        if not r2_path.is_absolute():
            r2_path = Path.cwd() / r2_path
        try:
            rules2_ctx = load_run(r2_path)
        except (FileNotFoundError, ValueError) as exc:
            print(f"eval_report: --rules2-run 读不了 {args.rules2_run}：{exc}", file=sys.stderr)
            return 2
    noleak_ctx = None
    if args.noleak_run:
        nl_path = Path(args.noleak_run)
        if not nl_path.is_absolute():
            nl_path = Path.cwd() / nl_path
        try:
            noleak_ctx = load_run(nl_path)
        except (FileNotFoundError, ValueError) as exc:
            print(f"eval_report: --noleak-run 读不了 {args.noleak_run}：{exc}", file=sys.stderr)
            return 2
    try:
        text = build_report(ctx, rules2=rules2_ctx, noleak=noleak_ctx)
    except ValueError as exc:
        print(f"eval_report: {exc}", file=sys.stderr)
        return 2
    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = Path.cwd() / out_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8", newline="\n")
    copied = None
    if args.copy_to_run and ctx.get("run_dir"):
        copied = Path(ctx["run_dir"]) / "EVAL.md"
        copied.write_text(text, encoding="utf-8", newline="\n")
    failed = len(ctx["errors"])
    unans = sum(1 for r in ctx["records"] if not r["answered"])
    print(f"EVAL.md 已生成：{out_path}（{len(ctx['records'])} 条；失败 {failed}；未作答/超时 {unans}）")
    if copied is not None:
        print(f"副本：{copied}")
    for note in ctx.get("load_notes") or []:
        print(f"注意：{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
