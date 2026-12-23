#!/usr/bin/env python3
"""签核资格层 —— 独立于三态「检查结论」的放行门槛。

这一层不产生第四种事实状态，也不修改 gate 的 PASS / FAIL / PENDING。
它只回答：这次检查有没有资格交给授权的人签那一种固定意见。

  检查结论（gate）：只汇总已执行、且输入齐全的八类检查。
  签核资格（本模块）：是否带新板、范围是否完整、约束合同是否有人批准、
                      变更类型是否与事实一致、输入是否可追溯、证据是否齐全。

默认 CLI 不改变 32 个案例的期望。加 `--signoff` 才启用签核模式：
可签核退出 0；检查 FAIL 退出 1；PENDING 退出 2；检查 PASS 但不可签核退出 3。
资格不是放行，更不是签名；放行由有名字、能承担责任的人作出。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import enet_facts as enet_mod
import fw_pins as fw_mod
import gate as gate_mod

CHARTER_ID = "constraint-consistency-v1"
POLICY_VERSION = "signoff-policy-1.0.0"
LAYER = "signoff_eligibility"

ELIGIBLE = "可签核"
NOT_ELIGIBLE = "不可签核"

# 第一版只签这一段意见，不接受调用者自定义意见文本或扩大范围。
OPINION = (
    "对这份已批准的板级快照、约束合同、固件源码与构建产物，"
    "本门禁规定的八类约束关系已全部检查，且没有未解决的不一致。"
    "本意见不包括电气兼容、原理图/PCB/DRC、实机行为、烧录一致性、EMC 或安全合规。"
)
INCLUDED = [
    "八类确定性判据的全部环节（型号、旧板来源、板载晶振、旧板→新板变化、引脚、固件适配、时钟/CAN、体积）",
    "给定约束合同所声明的目标、映射和限制",
    "约束合同、旧/新板事实、固件源码/构建清单/ELF 的摘要绑定",
]
EXCLUDED = [
    "约束合同是否漏掉真实设计意图（批准合同是人的前置责任）",
    "电气兼容、电源/信号完整性、热、EMC、安全合规",
    "原理图/PCB/DRC、封装、生产文件、可制造性",
    "实机行为、烧录一致性、烧进板子的固件就是这份 ELF",
    "最终放行决定（只能由被授权且有名字的人签署）",
]
INVALID_IF = [
    "任一输入文件字节变化，或失败证据包完整性校验",
    "规则/门禁/资格层代码的 SHA-256 发生变化",
    "旧板或新板快照、约束合同、固件源码、ELF 改变，需重新出报告",
    "发现可复现假 PASS，或撤销该规则版本的签核资格",
    "证据包不完整、复跑结果与报告不一致或超出固定意见范围",
]

STAGES = [
    "型号一致性", "旧板事实来源", "板载晶振", "旧板→新板变化",
    "引脚占用与复用", "固件适配性", "时钟与 CAN 位时序", "固件体积",
]
CHANGE_LABELS = {
    "mcu_replacement": "换主控",
    "pin_or_net_change": "挪引脚/网络对调",
    "crystal_change": "换晶振",
    "firmware_rebuild": "只重编固件",
}
CHANGE_TYPES = tuple(CHANGE_LABELS)
SIGNOFF_FIELDS = {"charter_id", "change_types", "contract_approval", "fixture_only"}
APPROVAL_FIELDS = {"approver", "role", "approved_at", "reference", "evidence_level"}
SOURCE_SUFFIXES = {".c", ".cc", ".cpp", ".s", ".S"}
PIN_COUNT_RE = re.compile(r"(\d+)\s*-\s*pin", re.I)


def _issue(code: str, message: str) -> dict:
    return {"code": code, "message": message}


def _string(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _load_json(path) -> dict | None:
    try:
        obj = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return obj if isinstance(obj, dict) else None


def _norm_path(p: Path) -> str:
    try:
        return p.resolve().as_posix().casefold()
    except OSError:
        return p.as_posix().casefold()


def _source_level(obj: dict | None) -> str:
    kind = ((obj or {}).get("_provenance") or {}).get("kind")
    return {
        "project": "project_export_facts",
        "project_modified": "project_derived_modified",
        "synthetic": "synthetic_fixture",
        "kicad": "kicad_import",
    }.get(kind, f"unknown:{kind or '<missing>'}")


def _raw_snapshot(obj: dict | None, label: str) -> tuple[dict | None, list[dict]]:
    """验证 project 快照的原始网表链：原始 .enet → enet_facts → 输入事实。

    这不证明网表来自真实厂商或未被伪造；SHA-256 只证明本次包内字节一致。
    """
    prov = (obj or {}).get("_provenance") or {}
    if prov.get("kind") != "project":
        return None, []
    src = (obj or {}).get("_source") or {}
    rel = _string(src.get("enet"))
    errs: list[dict] = []
    if not rel:
        return None, [_issue("raw_netlist_missing", f"{label} 声明为 project，但没有 _source.enet 原始网表路径")]
    raw = Path(rel)
    if not raw.is_absolute():
        raw = REPO / raw
    if not raw.is_file():
        return None, [_issue("raw_netlist_missing", f"{label} 的原始网表不存在：{raw}")]
    try:
        nl = enet_mod.load(raw)
        content_sha = enet_mod.content_sha256(nl)
        facts = enet_mod.facts(raw, nl)
    except Exception as exc:  # 输入坏了是资格证据不足，不是事实判据
        return None, [_issue("raw_netlist_unreadable", f"{label} 的原始网表无法解析：{exc}")]
    declared = _string(prov.get("enet_sha256"))
    if not declared or content_sha != declared or _string(src.get("sha256")) != content_sha:
        errs.append(_issue("raw_netlist_hash_mismatch",
                           f"{label} 的原始网表内容摘要与 _provenance/_source 不一致"))
    for field in ("mcu", "crystals", "board_pins"):
        if facts.get(field) != obj.get(field):
            errs.append(_issue("raw_netlist_derivation_mismatch",
                               f"{label}.{field} 与从原始网表重新导出的事实不一致（快照被截断或改动）"))
    return {
        "side": label,
        "raw_enet": raw.as_posix(),
        "raw_file_sha256": _sha256(raw),
        "content_sha256": content_sha,
        "facts_derived_by": "tools/enet_facts.py",
        "derived_fields_match": not errs,
    }, errs


def _sha256(path) -> str | None:
    try:
        import hashlib
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def _manifest_path(constraints_path: Path, constraints: dict) -> Path | None:
    build = constraints.get("build")
    if not isinstance(build, dict) or not build.get("manifest"):
        return None
    return gate_mod._resolve_build_path(constraints_path, str(build["manifest"]))


def check_manifest_source_set(constraints_path: Path, constraints: dict) -> tuple[bool, list[str], dict]:
    """检查构建清单列出的源码集合是否能支撑「源码也绑定了」这句话。

    gate 只核清单中列出的文件摘要。清单若只列了 .ioc 与 linker，它仍可能 PASS——
    却没有绑定任何 C/汇编编译单元。签核层补这条：编译命令里的源码（或清单明确给出
    compile_units）必须都出现在 sources，固件配置也必须在 sources 里。
    """
    path = _manifest_path(constraints_path, constraints)
    if path is None or not path.is_file():
        return False, ["构建清单不存在，无法检查源码集合完整性"], {}
    manifest = _load_json(path)
    if manifest is None:
        return False, ["构建清单无法解析"], {}
    items = manifest.get("sources")
    if not isinstance(items, list) or not items:
        return False, ["构建清单 sources 为空"], {}
    by_path: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict) or not _string(item.get("path")):
            return False, ["manifest.sources 条目缺 path"], {}
        p = Path(item["path"])
        if not p.is_absolute():
            p = gate_mod.REPO / p
        by_path[_norm_path(p)] = item
    fw = constraints.get("firmware") or {}
    fw_rel = _string(fw.get("pins"))
    if fw_rel:
        fw_path = Path(fw_rel)
        if not fw_path.is_absolute():
            fw_path = constraints_path.parent / fw_path
        if _norm_path(fw_path) not in by_path:
            return False, ["固件配置/引脚来源不在 manifest.sources 中"], {"manifest": str(path)}

    declared_units: list[str] = []
    units = manifest.get("compile_units")
    if isinstance(units, list) and units:
        for item in units:
            raw = item.get("path") if isinstance(item, dict) else item
            if not _string(raw):
                return False, ["manifest.compile_units 条目缺 path"], {"manifest": str(path)}
            declared_units.append(str(raw))
    else:
        for token in manifest.get("command") or []:
            if not isinstance(token, str) or token.startswith("-"):
                continue
            cleaned = token.strip('"\'')
            if Path(cleaned).suffix in SOURCE_SUFFIXES:
                declared_units.append(cleaned)
    if not declared_units:
        return False, ["构建清单未绑定 C/汇编编译单元（只有 .ioc/linker 不算完整源码）"], {
            "manifest": str(path), "sources": len(items)}

    missing: list[str] = []
    compile_count = 0
    for raw in declared_units:
        p = Path(raw)
        if not p.is_absolute():
            # manifest 的源码路径按仓库根解析；编译命令里的绝对路径也已存在。
            p = gate_mod.REPO / p
        key = _norm_path(p)
        if key not in by_path:
            missing.append(raw)
        if p.suffix in SOURCE_SUFFIXES:
            compile_count += 1
    if missing:
        return False, ["编译单元未被 manifest.sources 绑定：" + "、".join(missing[:6])], {
            "manifest": str(path), "sources": len(items)}
    if compile_count == 0:
        return False, ["compile_units 没有任何 .c/.s 编译单元"], {"manifest": str(path)}
    return True, [], {"manifest": str(path), "sources": len(items),
                      "compile_units": compile_count}


def _observed_changes(report: dict, old_device: dict, new_board: dict,
                      constraints: dict) -> tuple[list[str], list[str]]:
    """从输入事实推导变更类型；声明少了不行，声明与事实不符也不行。"""
    observed: list[str] = []
    old_mcu = ((old_device.get("mcu") or {}).get("part_number") or "").strip()
    new_mcu = ((new_board.get("mcu") or {}).get("part_number") or "").strip()
    if old_mcu and new_mcu and fw_mod.normalize_mcu(old_mcu) != fw_mod.normalize_mcu(new_mcu):
        observed.append("mcu_replacement")
    if report.get("board_change"):
        observed.append("pin_or_net_change")
    else:
        for item in constraints.get("pins_mapping") or []:
            if item.get("previous_pin") and item.get("previous_pin") != item.get("target_pin"):
                observed.append("pin_or_net_change")
                break
    old_hse = gate_mod.board_hse(old_device).get("hz")
    new_hse = gate_mod.board_hse(new_board).get("hz")
    if old_hse and new_hse and old_hse != new_hse:
        observed.append("crystal_change")
    return observed, [old_hse, new_hse]


def assess(report: dict) -> dict:
    """对一个已由 gate.run 产生的报告评估签核资格（只读、纯函数）。"""
    reasons: list[dict] = []
    checks: list[dict] = []

    def check(check_id: str, ok: bool, message: str) -> bool:
        checks.append({"id": check_id, "ok": bool(ok), "message": message})
        if not ok:
            reasons.append(_issue(check_id, message))
        return bool(ok)

    verdict = report.get("verdict")
    check("check_verdict_pass", verdict == gate_mod.PASS,
          f"检查结论为 {verdict}；只有全部已执行判据 PASS 才可能可签核")

    new_path = _string(report.get("new_board"))
    new_board = _load_json(new_path) if new_path else None
    old_path = _string(report.get("old_device"))
    old_device = _load_json(old_path) if old_path else None
    constraints_path = _string(report.get("constraints"))
    constraints = _load_json(constraints_path) if constraints_path else None
    device_path = _string(report.get("device_file"))
    device = _load_json(device_path) if device_path else None

    # 先检查是否真的执行了完整的新板迁移范围。G 的检查 PASS 仍在这里被拦住。
    has_new = new_path is not None and Path(new_path).is_file() and new_board is not None
    migration = report.get("migration") or {}
    check("migration_not_established", has_new and migration.get("verdict") == gate_mod.PASS,
          "只验约束方案：未提供可读的新板网表（--new）或迁移结论非 PASS，不构成迁移签核范围；"
          + str(migration.get("reason") or ""))

    stages = {s.get("stage"): s for s in report.get("stages") or []
              if isinstance(s, dict) and s.get("stage")}
    missing_stage = False
    for name in STAGES:
        if name == "旧板→新板变化" and not has_new:
            continue
        stage = stages.get(name)
        ok = bool(stage) and not stage.get("skipped") and stage.get("verdict") == gate_mod.PASS
        if not check(f"criterion_not_passed:{name}", ok,
                     f"强制判据未执行或未 PASS：{name}"):
            missing_stage = True
    check("all_required_criteria_executed", not missing_stage,
          "八类强制判据必须全部真实执行且 PASS；跳过或缺失不能由其余 PASS 补足")
    check("old_device_present", old_device is not None and Path(old_path or "").is_file(),
          "没有可读的旧板事实（--old）")

    # 原始网表 → enet_facts → 输入事实；project 必须有原始链，不接受只拿摘要口头声明。
    chain = []
    if old_device is not None:
        raw, errs = _raw_snapshot(old_device, "old_device")
        reasons.extend(errs)
        if raw:
            chain.append(raw)
        elif ((old_device.get("_provenance") or {}).get("kind") != "project"):
            reasons.append(_issue("source_level_not_signable",
                                  f"旧板事实来源级别为 {_source_level(old_device)}；本版只签 project 原始网表链"))
    if new_board is not None:
        raw, errs = _raw_snapshot(new_board, "new_board")
        reasons.extend(errs)
        if raw:
            chain.append(raw)
        elif new_board.get("_provenance", {}).get("kind") != "project":
            reasons.append(_issue("source_level_not_signable",
                                  f"新板事实来源级别为 {_source_level(new_board)}；本版只签 project 原始网表链"))

    if constraints is not None and constraints_path:
        ok, msgs, manifest_info = check_manifest_source_set(Path(constraints_path), constraints)
        check("source_set_complete", ok, "；".join(msgs) if msgs else "构建清单绑定了编译单元与固件配置")
    else:
        manifest_info = {}

    # 器件证据齐全：目标器件核实与容量核实是换主控时最容易被「总 PASS」掩盖的前置条件。
    if device is not None:
        verified = bool(((device.get("source") or {}).get("verified")))
        capacity = bool(((device.get("memory") or {}).get("capacity_verified")))
        check("device_evidence_verified", verified and capacity,
              "目标器件的时钟/引脚证据或容量证据未核实")
    else:
        check("device_evidence_verified", False, "没有可读的器件证据文件（--device）")

    # 变更范围：不能缺字段；声明与观察到的硬件事实必须一致。
    sig = constraints.get("signoff") if isinstance(constraints, dict) else None
    declared: list[str] = []
    approval: dict = {}
    fixture_only = False
    if not isinstance(sig, dict):
        reasons.append(_issue("signoff_block_missing",
                              "constraints.signoff 缺失：没有固定意见的章程标识、变更类型或约束合同批准人"))
        check("signoff_scope_valid", False, "没有签核范围声明")
    else:
        extra = sorted(set(sig) - SIGNOFF_FIELDS)
        if extra:
            reasons.append(_issue("signoff_scope_overreach",
                                  "signoff 含章程不支持的字段，可能试图扩写意见范围：" + "、".join(extra)))
        if sig.get("charter_id") != CHARTER_ID:
            reasons.append(_issue("charter_id_missing",
                                  f"签核章程必须是 {CHARTER_ID}，不接受自定义意见版本"))
        raw_types = sig.get("change_types")
        if not isinstance(raw_types, list) or not raw_types or any(not isinstance(x, str) for x in raw_types):
            reasons.append(_issue("change_types_missing", "signoff.change_types 缺失或为空"))
        else:
            declared = list(dict.fromkeys(raw_types))
            unknown = sorted(set(declared) - set(CHANGE_TYPES))
            if unknown:
                reasons.append(_issue("change_type_unknown", "未知变更类型：" + "、".join(unknown)))
        fixture_only = sig.get("fixture_only") is True
        appr = sig.get("contract_approval")
        if not isinstance(appr, dict):
            reasons.append(_issue("contract_approval_missing", "缺少约束合同批准记录（谁批准了这份合同）"))
        else:
            extra_a = sorted(set(appr) - APPROVAL_FIELDS)
            if extra_a:
                reasons.append(_issue("contract_approval_unknown_field",
                                      "contract_approval 含不支持字段：" + "、".join(extra_a)))
            for field in ("approver", "role", "approved_at", "reference"):
                if not _string(appr.get(field)):
                    reasons.append(_issue("contract_approval_incomplete",
                                          f"contract_approval.{field} 缺失"))
            if appr.get("evidence_level") != "self_asserted":
                reasons.append(_issue("contract_approval_evidence_level",
                                      "本版只接受 evidence_level=self_asserted；自述不能冒充外部证明"))
            approval = {
                "approver": _string(appr.get("approver")),
                "role": _string(appr.get("role")),
                "approved_at": _string(appr.get("approved_at")),
                "reference": _string(appr.get("reference")),
                "evidence_level": "self_asserted",
            }

    observed: list[str] = []
    if old_device is not None and new_board is not None and isinstance(constraints, dict):
        observed, hses = _observed_changes(report, old_device, new_board, constraints)
        expected = set(observed) if observed else {"firmware_rebuild"}
        missing_types = sorted(expected - set(declared))
        extra_types = sorted(set(declared) - expected)
        if missing_types:
            reasons.append(_issue("change_type_underdeclared",
                                  "事实显示变更类型未被声明：" + "、".join(CHANGE_LABELS.get(x, x) for x in missing_types)))
        if extra_types:
            reasons.append(_issue("change_type_mismatch",
                                  "声明了事实不支持的类型：" + "、".join(CHANGE_LABELS.get(x, x) for x in extra_types)))
        if "pin_or_net_change" in observed and not (constraints.get("pins_mapping") or []):
            reasons.append(_issue("pin_mapping_missing", "发生引脚/网络变化但 constraints.pins_mapping 为空"))
        if "mcu_replacement" in observed:
            target = _string((constraints.get("target_mcu_model") or {}).get("part_number"))
            devname = _string((device or {}).get("device"))
            if not target or not devname or fw_mod.normalize_mcu(target) != fw_mod.normalize_mcu(devname):
                reasons.append(_issue("target_device_mismatch", "目标型号与所给器件证据不是同一颗"))
        if "crystal_change" in expected:
            if not hses[0] or not hses[1]:
                reasons.append(_issue("crystal_baseline_or_target_missing",
                                      "换晶振需要旧板与新板各自无歧义的 HSE 晶振事实"))
        if "firmware_rebuild" in expected:
            old_hash = _string(((old_device.get("_provenance") or {}).get("enet_sha256")))
            new_hash = _string(((new_board.get("_provenance") or {}).get("enet_sha256")))
            if not old_hash or old_hash != new_hash:
                reasons.append(_issue("firmware_rebuild_board_changed",
                                      "只重编固件要求旧板与新板是同一网表快照（摘要相等）"))

    # 去重但保留第一次出现的顺序。
    dedup: list[dict] = []
    seen = set()
    for r in reasons:
        key = (r["code"], r["message"])
        if key not in seen:
            seen.add(key)
            dedup.append(r)
    reasons = dedup
    eligible = not reasons

    scope = {"included": INCLUDED, "excluded": EXCLUDED}
    return {
        "layer": LAYER,
        "charter_id": CHARTER_ID,
        "policy_version": POLICY_VERSION,
        "gate_version": getattr(gate_mod, "GATE_VERSION", "unknown"),
        "eligible": eligible,
        "label": ELIGIBLE if eligible else NOT_ELIGIBLE,
        "reason_codes": list(dict.fromkeys(r["code"] for r in reasons)),
        "reasons": reasons,
        "change_types": declared,
        "observed_hardware_changes": observed,
        "criteria": [{"stage": n,
                      "verdict": (stages.get(n) or {}).get("verdict"),
                      "executed": bool(stages.get(n)) and not (stages.get(n) or {}).get("skipped")}
                     for n in STAGES],
        "scope": scope,
        "opinion": OPINION,
        "approval": approval,
        "source_levels": {
            "old_board": _source_level(old_device),
            "new_board": _source_level(new_board),
            "contract_approval": "self_asserted" if approval else "missing",
            "hashes": "仅防误改，不证明来源真实或外部授权",
        },
        "derivation_chain": chain,
        "manifest_source_set": manifest_info,
        "fixture_only": fixture_only,
        "binding_effect": "none_fixture_only" if fixture_only else "human_signoff_only",
        "approval_authenticated": False,
        "evidence_limit": "可签核只是程序资格判断；不是放行、不是签名，批准人身份仅为自述，未经外部认证。",
        "invalid_if": INVALID_IF,
        "checks": checks,
    }


def render(qual: dict, brief: bool = False) -> str:
    L = ["=" * 58,
         f"  检查结论：{qual.get('check_verdict') or '见上（三态检查）'}",
         f"  签核资格：{qual['label']}",
         "=" * 58]
    if qual.get("fixture_only"):
        L.append("  注意：仅测试夹具；可签核只用于验证机制，不产生真实签核，也不得作为放行依据。")
    if qual["reasons"]:
        L.append("  原因（按顺序；完整列表见 JSON）：")
        for r in qual["reasons"][: (3 if brief else len(qual["reasons"]))]:
            L.append(f"    · [{r['code']}] {r['message']}")
        if brief and len(qual["reasons"]) > 3:
            L.append(f"    … 另有 {len(qual['reasons']) - 3} 条，用 --json 看全部")
    else:
        L.append("  固定意见：")
        L.append("    " + qual["opinion"])
        L.append("  不包括：")
        for x in qual["scope"]["excluded"]:
            L.append("    - " + x)
        L.append("  签核资格不是最终放行；合同批准记录为自述，身份未经外部认证。")
    return "\n".join(L)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="签核资格层（独立于三态检查结论）")
    ap.add_argument("--constraints", required=True)
    ap.add_argument("--old", default=None)
    ap.add_argument("--new", default=None)
    ap.add_argument("--elf", default=None)
    ap.add_argument("--device", default=str(REPO / "devices" / "stm32f407vgt6.json"))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--brief", action="store_true")
    args = ap.parse_args(argv)
    report = gate_mod.run(Path(args.constraints), Path(args.old) if args.old else None,
                          Path(args.elf) if args.elf else None, Path(args.device),
                          Path(args.new) if args.new else None)
    qual = assess(report)
    qual["check_verdict"] = report["verdict"]
    if args.json:
        print(json.dumps({"check": {"verdict": report["verdict"], "stages": report["stages"],
                                    "migration": report["migration"]},
                          "signoff": qual}, ensure_ascii=False, indent=2))
    else:
        print(render(qual, brief=args.brief))
    if qual["eligible"]:
        return 0
    return gate_mod.EXIT.get(report["verdict"], 3) if report["verdict"] != gate_mod.PASS else 3


if __name__ == "__main__":
    sys.exit(main())
