#!/usr/bin/env python3
"""build —— 用本地 xPack ARM GCC 编译一个最小 STM32F407 固件。

工具链不入库（体积大），获取方式见 docs/BUILD.md。脚本只做三件事：找编译器、
按固定参数编译链接、打印产物尺寸。

用法：
    python examples/f407_minimal/build.py --out cases/case_b_clock/fw.elf
"""

from __future__ import annotations

import argparse
import datetime as dt
import glob
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent


def find_gcc() -> Path:
    env = shutil.which("arm-none-eabi-gcc")
    if env:
        return Path(env)
    patterns = [
        str(REPO / ".toolchain" / "xpack-arm-none-eabi-gcc-*" / "bin" / "arm-none-eabi-gcc.exe"),
        str(REPO / ".toolchain" / "**" / "bin" / "arm-none-eabi-gcc.exe"),
    ]
    for pattern in patterns:
        hits = sorted(glob.glob(pattern, recursive=True))
        if hits:
            return Path(hits[-1])
    raise SystemExit(
        "没找到 arm-none-eabi-gcc。先按 docs/BUILD.md 把工具链解压到 .toolchain/，"
        "或把 arm-none-eabi-gcc 放进 PATH。"
    )


def find_tool(gcc: Path, name: str) -> Path:
    candidate = gcc.with_name(f"arm-none-eabi-{name}" + (".exe" if gcc.suffix == ".exe" else ""))
    return candidate if candidate.is_file() else gcc


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(Path(path).read_bytes())
    return h.hexdigest()


def _display_path(path: Path) -> str:
    path = Path(path).resolve()
    try:
        return path.relative_to(REPO).as_posix()
    except ValueError:
        return str(path)


def write_manifest(path: Path, gcc: Path, cmd: list[str], out: Path,
                   sources: list[Path], linker: Path) -> None:
    try:
        version = subprocess.run([str(gcc), "--version"], capture_output=True, text=True,
                                 timeout=30).stdout.splitlines()[0].strip()
    except Exception:
        version = ""
    manifest = {
        "schema_version": "1.0",
        "generated_by": "examples/f407_minimal/build.py",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "command": cmd,
        "toolchain": {"gcc": str(gcc), "version": version},
        "firmware": {"path": _display_path(sources[0]), "sha256": _sha256(sources[0])},
        "sources": [{"path": _display_path(s), "sha256": _sha256(s)} for s in sources],
        "linker": {"path": _display_path(linker), "sha256": _sha256(linker)},
        "elf": {"path": _display_path(out), "sha256": _sha256(out),
                "size_bytes": out.stat().st_size},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="编译最小 STM32F407 固件")
    ap.add_argument("--out", default=str(HERE / "build" / "f407_minimal.elf"))
    ap.add_argument("--manifest", default=None,
                    help="把固件/源码/ELF 的 SHA-256 写进构建清单（给门禁做构建绑定）")
    args = ap.parse_args(argv)

    gcc = find_gcc()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    mapfile = out.with_suffix(".map")

    cmd = [
        str(gcc),
        "-mcpu=cortex-m4", "-mthumb", "-mfloat-abi=soft",
        "-Os", "-ffunction-sections", "-fdata-sections",
        "-Wall", "-Wextra", "-nostdlib",
        "-T", str(HERE / "link.ld"),
        str(HERE / "startup.c"), str(HERE / "main.c"),
        "-o", str(out),
        f"-Wl,-Map={mapfile}", "-Wl,--gc-sections", "-Wl,--print-memory-usage",
    ]
    print("$", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.stderr.strip():
        print(result.stderr.strip(), file=sys.stderr)
    if result.returncode != 0:
        return result.returncode

    size = find_tool(gcc, "size")
    subprocess.run([str(size), str(out)])
    if args.manifest:
        write_manifest(Path(args.manifest), gcc, cmd, out,
                       [HERE / "main.c", HERE / "startup.c"], HERE / "link.ld")
        print(f"构建清单：{args.manifest}")
    print(f"\n产物：{out}（{out.stat().st_size} 字节，含调试信息）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
