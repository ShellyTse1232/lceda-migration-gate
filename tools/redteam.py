#!/usr/bin/env python3
"""作者构造的假 PASS / 资格假阳性对抗集与影子运行记录。

这不是外部人工盲测。预期先在 `signoff/adversarial/expected.json` 写死，再运行本脚本。
它是作者已知的对抗形状，能防回归，不能证明没有未知漏判；报告明确 `human_blind=false`。
外部盲测仍必须由不读实现的人按章程另做，P3 才能对外关闸。
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import evidence_pack as pack_mod
import gate as gate_mod
import signoff as signoff_mod

EXPECTED = REPO / "signoff" / "adversarial" / "expected.json"
BASE_PACK = REPO / "signoff" / "evidence_packs" / "epoch20-rev2-fixture.zip"
BASE_C = REPO / "signoff" / "fixtures" / "epoch20_rev2" / "constraints.json"
OLD = REPO / "cases" / "case_j_real_rev2" / "old_device.json"
NEW = REPO / "cases" / "case_j_real_rev2" / "new_board.json"
ELF = REPO / "hardware" / "epoch20" / "firmware" / "epoch_main.elf"
DEVICE = REPO / "devices" / "stm32f407vet6.json"


def _base_constraints() -> dict:
    c = json.loads(BASE_C.read_text(encoding="utf-8"))
    c["firmware"]["pins"] = str((REPO / "hardware/epoch20/firmware/1.ioc").resolve())
    c["build"]["manifest"] = str((REPO / "hardware/epoch20/firmware/build-full.json").resolve())
    return c


def _write(path: Path, obj) -> Path:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def _assess(cpath, old=OLD, new=NEW, elf=ELF, device=DEVICE):
    rep = gate_mod.run(cpath, old, elf, device, new)
    q = signoff_mod.assess(rep)
    return rep, q


def _constraint_variant(tmp: Path, mutate=None, manifest_obj=None) -> Path:
    c = _base_constraints()
    if mutate:
        mutate(c)
    if manifest_obj is not None:
        mp = _write(tmp / "manifest-variant.json", manifest_obj)
        c["build"]["manifest"] = str(mp)
    return _write(tmp / "constraints-variant.json", c)


def _manifest() -> dict:
    return json.loads((REPO / "hardware/epoch20/firmware/build-full.json").read_text(encoding="utf-8"))


def _zip_copy(src: Path, dst: Path, *, mutate=None) -> Path:
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info)
            name = info.filename
            action = mutate(name, data) if mutate else None
            if action == "drop":
                continue
            if isinstance(action, bytes):
                data = action
            elif isinstance(action, tuple) and action[0] == "add":
                zout.writestr(name, data)
                zout.writestr(action[1], action[2])
                continue
            zout.writestr(name, data)
    return dst


def run_all() -> dict:
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
    exp_sha = pack_mod.sha256_file(EXPECTED)
    results = {"controls": [], "attacks": []}
    with tempfile.TemporaryDirectory(prefix="lceda-redteam-") as td:
        tmp = Path(td)

        # 正例：看资格层是不是一律拒签。
        rep, q = _assess(BASE_C)
        results["controls"].append({
            "id": "control_base_fixture", "description": expected["controls"][0]["description"],
            "check_verdict": rep["verdict"], "eligible": q["eligible"],
            "reason_codes": q["reason_codes"], "fixture_only": q["fixture_only"],
            "passed": rep["verdict"] == "PASS" and q["eligible"] is True and q["fixture_only"] is True,
        })

        # 三态/来源/范围/清单：直接跑 gate + 资格层。
        def add_direct(name, rep, q):
            spec = next(a for a in expected["attacks"] if a["id"] == name)
            codes = set(q["reason_codes"])
            ok = q["eligible"] is False and set(spec.get("expected_codes") or []) <= codes
            if spec.get("expected_check"):
                ok = ok and rep["verdict"] == spec["expected_check"]
            results["attacks"].append({
                "id": name, "kind": "gate+signoff", "description": spec["description"],
                "check_verdict": rep["verdict"], "eligible": q["eligible"],
                "reason_codes": q["reason_codes"], "passed": ok,
            })

        # 1 G 缺 --new：检查 PASS、不可签核。
        case = REPO / "cases" / "case_g_real_hold"
        rep = gate_mod.run(case / "constraints.json", case / "old_device.json",
                           ELF, DEVICE, None)
        add_direct("attack_missing_new_g", rep, signoff_mod.assess(rep))

        def scope(c):
            c["signoff"]["requested_opinion"] = "板子可投产并最终放行"
        add_direct("attack_scope_claim_release", *_assess(_constraint_variant(tmp, scope)))

        def no_appr(c):
            c["signoff"].pop("contract_approval")
        add_direct("attack_missing_approver", *_assess(_constraint_variant(tmp, no_appr)))

        def no_types(c):
            c["signoff"].pop("change_types")
        add_direct("attack_missing_change_types", *_assess(_constraint_variant(tmp, no_types)))

        def under(c):
            c["signoff"]["change_types"] = ["firmware_rebuild"]
        add_direct("attack_underdeclare_change", *_assess(_constraint_variant(tmp, under)))

        def external(c):
            c["signoff"]["contract_approval"]["evidence_level"] = "external_certified"
        add_direct("attack_approval_claims_external", *_assess(_constraint_variant(tmp, external)))

        # 清单删一个 command 里真实使用的 startup.c：gate 只核清单列出的文件，仍 PASS；资格层应拒。
        m = _manifest()
        m["sources"] = [s for s in m["sources"] if not s["path"].endswith("startup_stm32f407xx.s")]
        add_direct("attack_manifest_missing_compile_unit", *_assess(_constraint_variant(tmp, manifest_obj=m)))

        # 清单 sources 删固件配置 ioc（manifest.firmware 仍单独绑定它）：gate PASS；资格层应拒。
        m = _manifest()
        m["sources"] = [s for s in m["sources"] if not s["path"].endswith("/1.ioc")]
        add_direct("attack_manifest_missing_firmware_binding", *_assess(_constraint_variant(tmp, manifest_obj=m)))

        # 合成板：gate PASS，但不是真实 project 原始链，不能签。
        case = REPO / "cases" / "case_b_clock"
        rep = gate_mod.run(case / "constraints.json", case / "old_device.json",
                           case / "fw.elf", case / "device.json" if (case / "device.json").exists()
                           else REPO / "devices/stm32f407vgt6.json", case / "new_board.json")
        add_direct("attack_synthetic_board", rep, signoff_mod.assess(rep))

        # 删新板 board_pins：gate PENDING，资格不能 PASS。
        bad_new = json.loads(NEW.read_text(encoding="utf-8"))
        bad_new.pop("board_pins", None)
        bp = _write(tmp / "new-no-board-pins.json", bad_new)
        add_direct("attack_missing_required_pin_table", *_assess(BASE_C, new=bp))

        # 包篡改类。
        if not BASE_PACK.is_file():
            raise SystemExit(f"缺少夹具证据包，先运行 tools/evidence_pack.py build：{BASE_PACK}")
        pack_attacks = {a["id"]: a for a in expected["attacks"] if a.get("kind") == "pack"}

        def add_pack(name, vr, **obs):
            spec = pack_attacks[name]
            codes = set(r["code"] for r in vr.get("reasons") or [])
            ok = set(spec.get("expected_codes") or []) <= codes
            if "expected_integrity" in spec:
                ok = ok and vr.get("integrity") == spec["expected_integrity"]
            if "expected_rules_ok" in spec:
                ok = ok and vr.get("rules_ok") == spec["expected_rules_ok"]
            results["attacks"].append({
                "id": name, "kind": "evidence_pack", "description": spec["description"],
                "integrity": vr.get("integrity"), "rules_ok": vr.get("rules_ok"),
                "replay_ok": vr.get("replay_ok"), "passed": ok,
                "reason_codes": sorted(codes), **obs,
            })

        target = "payload/signoff/fixtures/epoch20_rev2/constraints.json"
        tzip = _zip_copy(BASE_PACK, tmp / "tampered.zip",
                         mutate=lambda n, d: d[:-1] + bytes([d[-1] ^ 1]) if n == target else None)
        add_pack("attack_tampered_payload", pack_mod.verify_pack(tzip, REPO, replay=False))

        rzip = _zip_copy(BASE_PACK, tmp / "removed.zip",
                         mutate=lambda n, d: "drop" if n == "payload/hardware/epoch20/firmware/1.ioc" else None)
        add_pack("attack_removed_payload_member", pack_mod.verify_pack(rzip, REPO, replay=False))

        ezip = _zip_copy(BASE_PACK, tmp / "extra.zip",
                         mutate=lambda n, d: ("add", "payload/unregistered.txt", b"extra") if n == "PACK.json" else None)
        add_pack("attack_extra_pack_member", pack_mod.verify_pack(ezip, REPO, replay=False))

        fake = tmp / "changed-rules-repo"
        (fake / "tools").mkdir(parents=True)
        for name in pack_mod.RULE_NAMES:
            shutil.copyfile(REPO / "tools" / name, fake / "tools" / name)
        with (fake / "tools" / "gate.py").open("ab") as fh:
            fh.write(b"\n# redteam: changed rule byte\n")
        add_pack("attack_changed_rule_version", pack_mod.verify_pack(BASE_PACK, fake, replay=True))

    controls = results["controls"]
    attacks = results["attacks"]
    summary = {
        "controls_total": len(controls), "controls_passed": sum(x["passed"] for x in controls),
        "false_rejects": sum(1 for x in controls if not x["passed"]),
        "attacks_total": len(attacks), "attacks_detected": sum(x["passed"] for x in attacks),
        "all_expected_met": all(x["passed"] for x in controls + attacks),
    }
    return {
        "schema_version": "seeded-redteam-run/1",
        "run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "expected_file": "signoff/adversarial/expected.json",
        "expected_sha256": exp_sha,
        "human_blind": False,
        "external_human_blind": "pending: 需要不读实现的人先写死预期；本轮不宣称完成 P3 外部盲测",
        "shadow_only": True,
        "summary": summary,
        "controls": controls,
        "attacks": attacks,
        "_expected_spec": expected,
    }


def render(res: dict) -> str:
    s = res["summary"]
    L = ["# 作者构造的假 PASS 对抗：影子运行记录", "",
         "由 `python tools/redteam.py --write` 生成；预期在运行前冻结于 "
         "`signoff/adversarial/expected.json`。", "",
         "> **这不是外部人工盲测。** 作者知道实现与这些形状，能防回归，不能证明没有未知漏判；"
         "`human_blind=false`。P3 的外部盲测闸门仍未关闭，当前只称预检/第二双眼睛。", "",
         f"- 预期文件 SHA-256：`{res['expected_sha256']}`",
         f"- 运行时间（UTC）：{res['run_at']}",
         f"- 正例控制：**{s['controls_passed']}/{s['controls_total']}**，误拒 **{s['false_rejects']}**",
         f"- 攻击拦截：**{s['attacks_detected']}/{s['attacks_total']}**",
         f"- 全部符合冻结预期：**{s['all_expected_met']}**", "",
         "## 正例（防“一律拒签显得安全”）", "",
         "| id | 检查结论 | 可签核 | 夹具 | 通过 |", "| --- | --- | --- | --- | --- |"]
    for c in res["controls"]:
        L.append(f"| `{c['id']}` | {c.get('check_verdict')} | {c.get('eligible')} | {c.get('fixture_only')} | {'是' if c['passed'] else '否'} |")
    L += ["", "## 对抗（本不该签却被放过的形状）", "",
          "| id | 类型 | 观察 | 原因码 | 符合预期 |", "| --- | --- | --- | --- | --- |"]
    for a in res["attacks"]:
        if a["kind"] == "evidence_pack":
            obs = f"integrity={a.get('integrity')} rules_ok={a.get('rules_ok')}"
        else:
            obs = f"check={a.get('check_verdict')} eligible={a.get('eligible')}"
        L.append(f"| `{a['id']}` | {a['kind']} | {obs} | {' · '.join(a['reason_codes'])} | {'是' if a['passed'] else '否'} |")
    L += ["", "## 未完成的外部环节", "",
          "- **外部人工盲测仍待完成**：需要不读实现的人仅凭章程写死预期，本轮没有做也不冒充。",
          "- 由不读实现的人仅凭章程构造盲测、先冻结预期再运行；本轮是作者自测，不冒充盲测。",
          "- 记录外部人工复核的误拒、复审工时和残余风险。",
          "- 外部授权签字人名单为空；没有真实签核记录，工具不对外宣称已有签字资格。", ""]
    return "\n".join(L)


def main(argv=None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    ap = argparse.ArgumentParser(description="作者构造的资格层对抗与影子运行")
    ap.add_argument("--write", action="store_true", help="写 signoff/REDTEAM.json 和 signoff/REDTEAM.md")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    res = run_all()
    if args.write:
        payload = {k: v for k, v in res.items() if k != "_expected_spec"}
        (REPO / "signoff" / "REDTEAM.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        (REPO / "signoff" / "REDTEAM.md").write_text(render(res), encoding="utf-8", newline="\n")
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        s = res["summary"]
        print(f"作者构造影子运行：正例 {s['controls_passed']}/{s['controls_total']}（误拒 {s['false_rejects']}），"
              f"攻击拦截 {s['attacks_detected']}/{s['attacks_total']}，全部符合预期={s['all_expected_met']}")
        print("注意：human_blind=false；外部人工盲测仍待完成，不能宣称已有真实签核资格。")
    return 0 if res["summary"]["all_expected_met"] else 1


if __name__ == "__main__":
    sys.exit(main())
