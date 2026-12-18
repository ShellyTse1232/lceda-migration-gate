#!/usr/bin/env python3
"""Feasibility probe: build the author's EPOCH-20 firmware (CubeMX + MDK project) with xPack ARM GCC.

Read-only with respect to the author's tree: every output goes to fw_gcc/build/.
The translation-unit list, defines and include paths are taken from MDK-ARM/1.uvprojx,
so nothing is invented; the only substitutions are the two toolchain-specific pieces:
  * startup  : Templates/gcc/startup_stm32f407xx.s  (the Keil one is ARM assembler syntax)
  * linker   : link_f407ve.ld (512 KB Flash / 128 KB RAM, the values the uvprojx itself declares)

    python build_epoch.py            # compile + link
    python build_epoch.py --clean
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import json
import pathlib
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
SRC = pathlib.Path(r"D:\EDA\research\candidates\epoch20\fw\EPOCH-MAIN\1")
REPO = HERE.parents[3]  # build-src → firmware → epoch20 → hardware → 仓库根
BUILD = HERE / "build"
DEFAULT_FIRMWARE = REPO / "hardware" / "epoch20" / "firmware" / "1.ioc"
UVPROJX = SRC / "MDK-ARM" / "1.uvprojx"
LINKER = HERE / "link_f407ve.ld"

CFLAGS = [
    "-mcpu=cortex-m4", "-mthumb", "-mfpu=fpv4-sp-d16", "-mfloat-abi=hard",
    "-std=gnu11", "-O2", "-ffunction-sections", "-fdata-sections",
    "-Wall", "-Wextra", "-Wno-unused-parameter",
]


def find_gcc() -> pathlib.Path:
    patterns = [
        str(REPO / ".toolchain" / "xpack-arm-none-eabi-gcc-*" / "arm-none-eabi" / "bin" / "arm-none-eabi-gcc.exe"),
        str(REPO / ".toolchain" / "**" / "bin" / "arm-none-eabi-gcc.exe"),
    ]
    for pattern in patterns:
        hits = sorted(glob.glob(pattern, recursive=True))
        if hits:
            return pathlib.Path(hits[-1])
    raise SystemExit("arm-none-eabi-gcc not found under .toolchain/")


def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def _display(path: pathlib.Path) -> str:
    path = pathlib.Path(path).resolve()
    try:
        return path.relative_to(REPO).as_posix()
    except ValueError:
        return str(path)


def patch_can1(text: str, prescaler=None, bs1=None, bs2=None) -> tuple[str, dict]:
    """只改 hcan1 的初始化（保持 hcan2 不变），返回 (新文本, 补丁记录)。"""
    applied = {}
    if prescaler is not None:
        old = "hcan1.Init.Prescaler = 6;"
        new = f"hcan1.Init.Prescaler = {int(prescaler)};"
        if old not in text:
            raise SystemExit(f"找不到 {old!r}")
        text = text.replace(old, new, 1)
        applied["can1_prescaler"] = int(prescaler)
    if bs1 is not None:
        v = str(bs1).upper().replace("TQ", "").replace("CAN_BS1_", "")
        old = "hcan1.Init.TimeSeg1 = CAN_BS1_3TQ;"
        new = f"hcan1.Init.TimeSeg1 = CAN_BS1_{v}TQ;"
        if old not in text:
            raise SystemExit(f"找不到 {old!r}")
        text = text.replace(old, new, 1)
        applied["can1_bs1_tq"] = int(v)
    if bs2 is not None:
        v = str(bs2).upper().replace("TQ", "").replace("CAN_BS2_", "")
        old = "hcan1.Init.TimeSeg2 = CAN_BS2_3TQ;"
        new = f"hcan1.Init.TimeSeg2 = CAN_BS2_{v}TQ;"
        if old not in text:
            raise SystemExit(f"找不到 {old!r}")
        text = text.replace(old, new, 1)
        applied["can1_bs2_tq"] = int(v)
    return text, applied


def write_manifest(path: pathlib.Path, gcc: pathlib.Path, cmd: list[str],
                   elf: pathlib.Path, firmware: pathlib.Path, patches: dict,
                   source_root: pathlib.Path, source_count: int) -> None:
    try:
        version = subprocess.run([str(gcc), "--version"], capture_output=True, text=True,
                                 timeout=30).stdout.splitlines()[0].strip()
    except Exception:
        version = ""
    repo_sources = [firmware, LINKER]
    sources = [{"path": _display(p), "sha256": _sha256(p)} for p in repo_sources if p.is_file()]
    # 外部源码树很大且不随仓库分发：只记录一个聚合摘要，门禁不把它当作可核验输入。
    roll = hashlib.sha256()
    for p in sorted(source_root.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".c", ".h", ".s", ".ld", ".uvprojx"):
            roll.update(p.relative_to(source_root).as_posix().encode("utf-8"))
            roll.update(b"\0")
            roll.update(p.read_bytes())
    manifest = {
        "schema_version": "1.0",
        "generated_by": _display(pathlib.Path(__file__).resolve()),
        "generator": {"path": _display(pathlib.Path(__file__).resolve()),
                      "sha256": _sha256(pathlib.Path(__file__).resolve())},
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "command": cmd,
        "toolchain": {"gcc": str(gcc), "version": version},
        "firmware": {"path": _display(firmware), "sha256": _sha256(firmware)},
        "sources": sources,
        "elf": {"path": _display(elf), "sha256": _sha256(elf),
                "size_bytes": elf.stat().st_size},
        "patches": patches,
        "external_source_tree": {
            "root": str(source_root),
            "files": source_count,
            "rollup_sha256": roll.hexdigest(),
            "note": "仅作构建追溯；源码树不随仓库分发，门禁不核验这一项",
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


def project_settings() -> dict:
    root = ET.parse(UVPROJX).getroot()
    defines = "".join(d.text or "" for d in root.findall(".//Define"))
    includes = "".join(i.text or "" for i in root.findall(".//IncludePath"))
    files = [f.findtext("FilePath") for f in root.findall(".//File") if f.findtext("FileType") == "1"]
    cpu = root.find(".//Cpu").text
    return {"defines": [d for d in defines.split(",") if d],
            "includes": [i for i in includes.split(";") if i],
            "files": files, "cpu": cpu}


def encoding_of(path: pathlib.Path) -> str:
    data = path.read_bytes()
    try:
        data.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "gbk"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", action="store_true")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--out", default=None, help="输出 ELF（默认 build/epoch_main.elf）")
    ap.add_argument("--firmware", default=str(DEFAULT_FIRMWARE),
                    help="这次构建对应的 .ioc（写进构建清单；默认 1.ioc）")
    ap.add_argument("--manifest", default=None, help="写构建清单 JSON")
    ap.add_argument("--can1-prescaler", type=int, default=None, help="变体构建：改 hcan1 预分频")
    ap.add_argument("--can1-bs1", default=None, help="变体构建：改 hcan1 BS1（如 5TQ）")
    ap.add_argument("--can1-bs2", default=None, help="变体构建：改 hcan1 BS2（如 1TQ）")
    ap.add_argument("--hse-value", type=int, default=None, help="变体构建：改 HSE_VALUE（Hz）")
    ap.add_argument("--pllm", type=int, default=None, help="变体构建：改 PLL.PLLM")
    args = ap.parse_args(argv)
    if args.clean and BUILD.exists():
        for p in BUILD.iterdir():
            if p.is_file():
                p.unlink()
    BUILD.mkdir(parents=True, exist_ok=True)
    gcc = find_gcc()
    cfg = project_settings()
    objdir = BUILD / "obj"
    objdir.mkdir(exist_ok=True)

    startup = SRC / "Drivers/CMSIS/Device/ST/STM32F4xx/Source/Templates/gcc/startup_stm32f407xx.s"
    sources = [SRC / "MDK-ARM" / "startup_stm32f407xx.s"]  # placeholder, replaced below
    sources = [startup]
    encodings: dict[str, str] = {}
    for rel in cfg["files"]:
        p = (SRC / "MDK-ARM" / rel).resolve()
        if not p.is_file():
            print(f"MISSING {p}")
            return 2
        sources.append(p)
        if p.suffix == ".c":
            encodings[str(p)] = encoding_of(p)
    main_src = (SRC / "Core/Src/main.c").resolve()
    patches: dict = {}
    need_main = (args.can1_prescaler is not None or args.can1_bs1 or args.can1_bs2
                 or args.pllm is not None)
    if need_main:
        if main_src not in [p.resolve() for p in sources]:
            raise SystemExit(f"构建清单里没有 {main_src}")
        patched_text = main_src.read_text(encoding="utf-8", errors="replace")
        if args.can1_prescaler is not None or args.can1_bs1 or args.can1_bs2:
            patched_text, patches = patch_can1(
                patched_text, args.can1_prescaler, args.can1_bs1, args.can1_bs2)
        if args.pllm is not None:
            old = "RCC_OscInitStruct.PLL.PLLM = 25;"
            new = f"RCC_OscInitStruct.PLL.PLLM = {int(args.pllm)};"
            if old not in patched_text:
                raise SystemExit(f"找不到 {old!r}")
            patched_text = patched_text.replace(old, new, 1)
            patches["pllm"] = int(args.pllm)
        patched_main = BUILD / "patched_main.c"
        patched_main.write_text(patched_text, encoding="utf-8", newline="\n")
        sources = [patched_main if p.resolve() == main_src else p for p in sources]
    extra_include = None
    if args.hse_value is not None:
        system_src = (SRC / "Core/Src/system_stm32f4xx.c").resolve()
        hal_conf = (SRC / "Core/Inc/stm32f4xx_hal_conf.h").resolve()
        if system_src not in [p.resolve() for p in sources] or not hal_conf.is_file():
            raise SystemExit("构建清单里没有 system_stm32f4xx.c 或 stm32f4xx_hal_conf.h")
        value = int(args.hse_value)
        sys_text = system_src.read_text(encoding="utf-8", errors="replace")
        old_s = "#define HSE_VALUE    ((uint32_t)25000000)"
        new_s = f"#define HSE_VALUE    ((uint32_t){value})"
        if old_s not in sys_text:
            raise SystemExit(f"找不到 {old_s!r}")
        sys_text = sys_text.replace(old_s, new_s, 1)
        patched_system = BUILD / "patched_system.c"
        patched_system.write_text(sys_text, encoding="utf-8", newline="\n")
        sources = [patched_system if p.resolve() == system_src else p for p in sources]
        hal_text = hal_conf.read_text(encoding="utf-8", errors="replace")
        old_h = "#define HSE_VALUE    25000000U"
        new_h = f"#define HSE_VALUE    {value}U"
        if old_h not in hal_text:
            raise SystemExit(f"找不到 {old_h!r}")
        patched_inc = BUILD / "patched_inc"
        patched_inc.mkdir(parents=True, exist_ok=True)
        (patched_inc / "stm32f4xx_hal_conf.h").write_text(
            hal_text.replace(old_h, new_h, 1), encoding="utf-8", newline="\n")
        extra_include = patched_inc
        patches["hse_value"] = value
    non_utf8 = sorted(k for k, v in encodings.items() if v != "utf-8")
    print(f"toolchain : {gcc}")
    print(f"cpu       : {cfg['cpu']}")
    print(f"defines   : {cfg['defines']}")
    print(f"units     : {len(sources)} (1 startup + {len(sources) - 1} C), non-UTF-8 sources: {len(non_utf8)}")
    for k in non_utf8:
        print(f"   gbk: {pathlib.Path(k).name}")

    inc_flags = []
    if extra_include is not None:
        inc_flags += ["-I", str(extra_include)]
    for inc in cfg["includes"]:
        inc_flags += ["-I", str((SRC / "MDK-ARM" / inc).resolve())]
    def_flags = [f"-D{d}" for d in cfg["defines"]]

    t0 = time.time()
    objects: list[pathlib.Path] = []
    failed = 0
    warnings = 0
    for src in sources:
        obj = objdir / (src.stem + ".o")
        if src.stem == "startup_stm32f407xx":
            obj = objdir / "startup_gcc.o"
        cmd = [str(gcc), *CFLAGS, *def_flags, *inc_flags]
        if encodings.get(str(src)) == "gbk":
            cmd.append("-finput-charset=GBK")
        cmd += ["-c", str(src), "-o", str(obj)]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.stderr.strip():
            warnings += res.stderr.count("warning:")
            if res.returncode != 0 or "-Werror" in sys.argv:
                print(f"--- {src.name}\n{res.stderr.strip()[:3000]}")
            else:
                (objdir / (src.stem + ".log")).write_text(res.stderr, encoding="utf-8")
        if res.returncode != 0:
            failed += 1
        else:
            objects.append(obj)
    print(f"compile   : {len(objects)} ok, {failed} failed, {warnings} warnings, {time.time() - t0:.1f}s")
    if failed:
        return 1

    elf = pathlib.Path(args.out).resolve() if args.out else (BUILD / "epoch_main.elf")
    elf.parent.mkdir(parents=True, exist_ok=True)
    # 链接方式与 ST 自带的 GCC 工程一致（nano + nosys specs）。另外两种都试过并记录在
    # build/link_variants.json：纯 -nostdlib 缺 memset/strlen/__aeabi_uldivmod；
    # -nostartfiles + -lc 会因 libc 的 __libc_init_array 需要 crti.o 的 _init 而失败。
    link = [str(gcc), *CFLAGS[:4], "-specs=nano.specs", "-specs=nosys.specs", "-T", str(LINKER),
            *[str(o) for o in objects],
            "-o", str(elf), f"-Wl,-Map={elf.with_suffix('.map')}", "-Wl,--gc-sections",
            "-Wl,--print-memory-usage"]
    res = subprocess.run(link, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip()[:3000], file=sys.stderr)
    if res.returncode != 0:
        return res.returncode
    size = gcc.with_name("arm-none-eabi-size.exe")
    subprocess.run([str(size), str(elf)], check=False)
    objcopy = gcc.with_name("arm-none-eabi-objcopy.exe")
    subprocess.run([str(objcopy), "-O", "binary", str(elf), str(elf.with_suffix(".bin"))], check=False)
    subprocess.run([str(objcopy), "-O", "ihex", str(elf), str(elf.with_suffix(".hex"))], check=False)
    (BUILD / "build_evidence.json").write_text(json.dumps({
        "toolchain": str(gcc), "cpu": cfg["cpu"], "defines": cfg["defines"],
        "units": [str(s) for s in sources], "non_utf8_sources": non_utf8,
        "cflags": CFLAGS, "linker": str(LINKER), "seconds": round(time.time() - t0, 1),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.manifest:
        firmware = pathlib.Path(args.firmware).resolve()
        if not firmware.is_file():
            print(f"firmware file not found: {firmware}", file=sys.stderr)
            return 2
        write_manifest(pathlib.Path(args.manifest), gcc, link, elf, firmware, patches,
                       SRC, len(sources))
        print(f"manifest  : {args.manifest}")
    print(f"ELF       : {elf} ({elf.stat().st_size} B incl. debug info)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
