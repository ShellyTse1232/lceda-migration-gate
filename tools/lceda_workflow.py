#!/usr/bin/env python3
"""lceda_workflow —— 从真实的立创 EDA 工程（.eprj3）一路走到门禁判决。

链路全部用仓库现有工具，不新造轮子：

    lceda-pro open --path X.eprj3 --headless true      # 客户端打开工程，拿 session
      → tools/netlist_check.py export --session ...    # 客户端导出网表 .enet
      → tools/enet_facts.py ... --provenance project   # 网表 → 板级事实 old_device.json / new_board.json
      → [可选] tools/gate.py 判决
    最后自动关闭 session。

用法：

    # 1) 只导出事实 + 约束模板（给自己的工程用）
    python tools/lceda_workflow.py --project path/to/MyBoard.eprj3 --out runs/work/MyBoard

    # 2) 改版前后 + 直接判决（EPOCH-20 例子）
    python tools/lceda_workflow.py ^
        --project runs/eprj3/EPOCH-20/EPOCH-20.eprj3 ^
        --new-project runs/eprj3/EPOCH-20-rev2/EPOCH-20-rev2.eprj3 ^
        --constraints cases/case_k_real_rev2_declared/constraints.json ^
        --elf hardware/epoch20/firmware/epoch_main.elf ^
        --out runs/work/EPOCH-20-live

    # 3) 已经导出过 .enet 时离线跑（不开客户端）
    python tools/lceda_workflow.py --from-enet a.enet --new-enet b.enet --out runs/work/x

产物：out/old.enet、out/old_device.json、out/constraints.template.json，
改版时另有 out/new.enet、out/new_board.json。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
LCEDA_PRO = Path("D:/lceda-pro/lceda-pro.exe")
sys.path.insert(0, str(TOOLS))

import gate as gate_mod  # noqa: E402


class WorkflowError(RuntimeError):
    pass


# ---------------------------------------------------------------- 外部命令

def parse_cli_env(raw: str) -> dict:
    """把 lceda-pro 的 stdout（一个 JSON 信封）解成 value；失败抛 WorkflowError。"""
    text = (raw or "").strip()
    if not text:
        raise WorkflowError("CLI 没有输出；确认 lceda-pro 在 PATH 或传 --lceda")
    try:
        env = json.loads(text)
    except json.JSONDecodeError as exc:
        raise WorkflowError(f"CLI 输出不是 JSON：{text[:200]}") from exc
    if not env.get("ok"):
        raise WorkflowError(json.dumps(env.get("error"), ensure_ascii=False))
    return env.get("value") or {}


def run_cli(argv: list[str], timeout: int = 240) -> dict:
    cp = subprocess.run(argv, capture_output=True, timeout=timeout)
    raw = (cp.stdout or b"").decode("utf-8", errors="replace")
    if cp.returncode != 0 and not raw.strip():
        err = (cp.stderr or b"").decode("utf-8", errors="replace")[:300]
        raise WorkflowError(f"CLI 退出码 {cp.returncode}：{err}")
    return parse_cli_env(raw)


def open_project(exe: Path, project: Path, headless: bool = True, timeout: int = 180) -> str:
    value = run_cli([str(exe), "open", "--path", str(project),
                     "--headless", "true" if headless else "false"], timeout=timeout)
    sid = value.get("sessionId")
    if not sid:
        raise WorkflowError(f"客户端没有返回 sessionId：{value}")
    return sid


def close_session(exe: Path, sid: str, timeout: int = 60) -> None:
    try:
        run_cli([str(exe), "session", "close", "--session", sid], timeout=timeout)
    except Exception as exc:  # 关不掉不影响结果，但要说出来
        print(f"[warn] 关闭会话失败：{exc}", file=sys.stderr)


def export_netlist(sid: str, out: Path, timeout: int = 240,
                   attempts: int = 12, delay: float = 3.0) -> None:
    """导出网表；工程是异步加载的，页面没出来时 getNetlistFile 报 no schematic pages。

    实测：open 之后约 19 秒才可导出（FORMAT-NOTES §十 坑 3 的同一现象，换路径也会遇到）。
    所以这里带重试；第一次导出成功通常在第 7 次尝试左右（0–21 s）。
    """
    last = ""
    for _ in range(attempts):
        cp = subprocess.run([sys.executable, str(TOOLS / "netlist_check.py"), "export",
                             "--session", sid, "--out", str(out)],
                            capture_output=True, timeout=timeout + 60)
        if cp.returncode == 0 and out.is_file():
            return
        last = (cp.stderr or b"").decode("utf-8", errors="replace").strip()[-300:]
        if "no schematic pages" not in last and "openDocument" not in last:
            break
        time.sleep(delay)
    raise WorkflowError(f"网表导出失败（重试 {attempts} 次）：{last}")


def facts_from_enet(enet: Path, out: Path, provenance: str = "project") -> None:
    cp = subprocess.run([sys.executable, str(TOOLS / "enet_facts.py"), str(enet),
                         "--out", str(out), "--provenance", provenance],
                        capture_output=True, timeout=120)
    if cp.returncode != 0 or not out.is_file():
        msg = ((cp.stderr or b"") + (cp.stdout or b"")).decode("utf-8", errors="replace")[-300:]
        raise WorkflowError(f"网表转事实失败（exit {cp.returncode}）：{msg}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(Path(path).read_bytes())
    return h.hexdigest()


# ---------------------------------------------------------------- 事实 → 约束模板

def infer_device(part_number: str | None) -> Path | None:
    """按订货码前缀匹配 devices/ 里的器件文件（STM32F407VET6TR → stm32f407vet6.json）。"""
    pn = (part_number or "").upper()
    if not pn:
        return None
    best: tuple[int, Path] | None = None
    for path in sorted((REPO / "devices").glob("*.json")):
        try:
            dev = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        name = (dev.get("device") or "").upper()
        if name and pn.startswith(name) and (best is None or len(name) > best[0]):
            best = (len(name), path)
    return best[1] if best else None


def build_constraints_template(old: dict, project_name: str,
                               new: dict | None = None) -> dict:
    """把导出的板级事实变成一份可填的约束模板。

    board_pins / old_source 从旧板填；给了新板（has --new）时，
    目标主控、目标晶振、引脚表与 new_source 都取新板——迁移的目标是新板，
    不能拿旧板的型号/晶振当默认值。
    """
    board = new if new is not None else old
    mcu = board.get("mcu") or {}
    crystals = board.get("crystals") or []
    mhz = [gate_mod._hz_of(c.get("value")) for c in crystals]
    mhz = [x for x in mhz if x and x >= 1_000_000]
    hse = mhz[0] if len(mhz) == 1 else None
    prov = old.get("_provenance") or {}
    note = ("由 .eprj3 导出的板级事实生成：board_pins 与 old_source 已填；"
            "target_mcu_model / pins_mapping / clock_requirements / firmware 要自己填。")
    if new is not None:
        note += ("已给新板：target_mcu_model / clock_requirements.hse_hz / board_pins / "
                 "new_source 取新板事实；pins_mapping 仍要按改动自己填。")
    tpl = {
        "schema_version": "1.0.0",
        "case_id": project_name,
        "generated_by": "tools/lceda_workflow.py",
        "note": note,
        "target_mcu_model": {
            "part_number": mcu.get("part_number"),
            "vendor": mcu.get("vendor"),
            "package": mcu.get("package"),
            "verified": False,
            "note": ("默认取新板主控" if new is not None else "默认取旧板主控")
                    + "；目标型号改动后按手册核实再改 verified=true",
        },
        "pins_mapping": [],
        "clock_requirements": {
            "sysclk_hz": None,
            "hse_hz": hse,
            "hsi_hz": None,
            "pll": {"source": "HSE" if hse else None, "m": None, "n": None,
                    "p": None, "q": None, "resulting_sysclk_hz": None},
            "ahb_prescaler": 1,
            "apb1_prescaler": 4,
            "apb2_prescaler": 2,
            "can_bit_timing": {"baudrate_bps": None, "prescaler": None, "bs1_tq": None,
                               "bs2_tq": None, "sjw_tq": None, "sample_point_pct": None},
            "verified": False,
            "note": "hse_hz 只在板上恰好一颗 MHz 晶振时自动填；多颗/没有则留空（PENDING）。",
        },
        "memory_budget": {
            "flash_bytes": {"capacity": None, "used": None, "headroom": None},
            "ram_bytes": {"capacity": None, "used": None, "headroom": None},
            "verified": False,
        },
        "gate": {"verdict": None, "blocking_reasons": [], "evaluated_by": None, "evaluated_at": None},
        "old_source": {
            "kind": prov.get("kind") or "project",
            "project": project_name,
            "enet_sha256": prov.get("enet_sha256"),
            "note": "由导出网表的 sha256 写入；重导/换工程后要同步。",
        },
        "board_pins": board.get("board_pins") or [],
        "firmware": {
            "pins": None,
            "mcu": mcu.get("part_number"),
            "note": ".ioc 或 C 源；填上后固件才参与核对。",
        },
        "build": {
            "manifest": None,
            "note": "构建清单 JSON（build 脚本的 --manifest 产出）；给了 ELF 与固件后，缺清单会让固件适配性 PENDING。",
        },
    }
    if new is not None:
        new_prov = new.get("_provenance") or {}
        tpl["new_source"] = {
            "kind": new_prov.get("kind") or "project",
            "project": f"{project_name}（改版后）",
            "enet_sha256": new_prov.get("enet_sha256"),
            "note": "由导出网表的 sha256 写入；重导/换工程后要同步。",
        }
    return tpl


# ---------------------------------------------------------------- 主流程

def run_workflow(args: argparse.Namespace) -> dict:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    exe = Path(args.lceda)
    old_project = Path(args.project).resolve() if args.project else None
    new_project = Path(args.new_project).resolve() if args.new_project else None
    summary: dict = {"out": str(out), "steps": []}

    if not args.project and not args.from_enet:
        raise WorkflowError("要么给 --project（用客户端导出），要么给 --from-enet（已有网表）")
    if args.project and not exe.is_file():
        raise WorkflowError(f"找不到立创 EDA 客户端：{exe}（用 --lceda 指定）")
    if old_project and not old_project.is_file():
        raise WorkflowError(f"工程不存在：{args.project}")

    old_enet = out / "old.enet"
    if old_project:
        # 必须传绝对路径：相对路径会被客户端按它自己的工作目录解析（实测：拿不到页面、导出恒报 no schematic pages）
        sid = open_project(exe, old_project, headless=not args.headed, timeout=args.timeout)
        try:
            export_netlist(sid, old_enet, timeout=args.timeout)
        finally:
            close_session(exe, sid)
        summary["steps"].append("open → export（old）")
    else:
        old_enet = Path(args.from_enet)
        if not old_enet.is_file():
            raise WorkflowError(f"网表不存在：{old_enet}")

    old_facts = out / "old_device.json"
    facts_from_enet(old_enet, old_facts, provenance="project")
    old = json.loads(old_facts.read_text(encoding="utf-8"))
    summary["old"] = {"enet": str(old_enet), "sha256": sha256(old_enet),
                      "facts": str(old_facts), "mcu": (old.get("mcu") or {}).get("part_number"),
                      "pins": len(old.get("board_pins") or [])}

    new_facts: Path | None = None
    new_data: dict | None = None
    if args.new_project or args.new_enet:
        new_enet = out / "new.enet"
        if new_project:
            if not new_project.is_file():
                raise WorkflowError(f"改版后工程不存在：{args.new_project}")
            sid = open_project(exe, new_project, headless=not args.headed, timeout=args.timeout)
            try:
                export_netlist(sid, new_enet, timeout=args.timeout)
            finally:
                close_session(exe, sid)
            summary["steps"].append("open → export（new）")
        else:
            new_enet = Path(args.new_enet)
            if not new_enet.is_file():
                raise WorkflowError(f"网表不存在：{new_enet}")
        new_facts = out / "new_board.json"
        facts_from_enet(new_enet, new_facts, provenance="project")
        nb = json.loads(new_facts.read_text(encoding="utf-8"))
        new_data = nb
        summary["new"] = {"enet": str(new_enet), "sha256": sha256(new_enet), "facts": str(new_facts),
                          "pins": len(nb.get("board_pins") or [])}

    if not args.no_template:
        tpl = out / "constraints.template.json"
        tpl.write_text(json.dumps(build_constraints_template(
                                      old, Path(args.project or old_enet).stem, new_data),
                                  ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        summary["template"] = str(tpl)

    if args.constraints:
        target_pn = None
        try:
            target_pn = ((json.loads(Path(args.constraints).read_text(encoding="utf-8"))
                          .get("target_mcu_model") or {}).get("part_number"))
        except (OSError, json.JSONDecodeError):
            pass
        device = Path(args.device) if args.device else (
            infer_device(target_pn) or infer_device((old.get("mcu") or {}).get("part_number")))
        if device is None:
            raise WorkflowError("没给 --device，且按主控订货码在 devices/ 里找不到对应器件文件")
        report = gate_mod.run(Path(args.constraints), old_facts,
                              Path(args.elf) if args.elf else None,
                              device, new_facts)
        summary["verdict"] = report["verdict"]
        summary["device"] = str(device)
        print(gate_mod.render(report, brief=True))
        print()
        print(f"判决：{report['verdict']}（事实来自 {old_enet.name}" +
              (" / " + Path(args.new_project or args.new_enet).name if (args.new_project or args.new_enet) else "") + "）")
        print(f"产出：{out}")
        return summary

    print(f"[ok] 事实已导出：{old_facts}")
    if new_facts:
        print(f"[ok] 新板事实：{new_facts}")
    if not args.no_template:
        print(f"[ok] 约束模板：{out / 'constraints.template.json'}")
    target_mcu = ((new_data or old).get("mcu") or {}).get("part_number")
    print("下一步：填模板里的 target / pins_mapping / clock / firmware，再跑 "
          f"python tools/gate.py --constraints <你填的.json> --old {old_facts} "
          + (f"--new {new_facts} " if new_facts else "")
          + f"--elf <固件> --device {infer_device(target_mcu) or 'devices/<器件>.json'}")
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="从立创 EDA 工程（.eprj3）走到门禁判决")
    ap.add_argument("--project", help="改版前（旧板）工程：.eprj3")
    ap.add_argument("--new-project", help="改版后（新板）工程：.eprj3")
    ap.add_argument("--from-enet", help="已有旧板网表 .enet（不开客户端）")
    ap.add_argument("--new-enet", help="已有新板网表 .enet")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--constraints", help="已填好的约束文件；给了就直接跑门禁")
    ap.add_argument("--elf", help="固件 ELF（体积判据用）")
    ap.add_argument("--device", help="器件文件；不给就按主控订货码匹配 devices/")
    ap.add_argument("--lceda", default=str(LCEDA_PRO), help="lceda-pro 可执行文件")
    ap.add_argument("--headed", action="store_true", help="打开可见窗口（默认 headless）")
    ap.add_argument("--no-template", action="store_true", help="不生成 constraints.template.json")
    ap.add_argument("--json", action="store_true", help="把摘要打成 JSON")
    ap.add_argument("--timeout", type=int, default=240, help="单步超时（秒），默认 240")
    args = ap.parse_args(argv)

    try:
        summary = run_workflow(args)
    except WorkflowError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    if "verdict" in summary:
        return gate_mod.EXIT[summary["verdict"]]
    return 0


if __name__ == "__main__":
    sys.exit(main())
