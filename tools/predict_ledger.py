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

用法（旧参数保持兼容）：
    python tools/predict_ledger.py                 # 全部案例 × 两个角色，写 runs/<ts>-predict-ledger/
    python tools/predict_ledger.py --cases case_g_real_hold,case_m_crystal_mismatch
    python tools/predict_ledger.py --dry-run       # 只打印 prompt 规模，不调模型

评测扩展（PLAN §十九/§二十）：
    # 1) 40 案例 × 4 家 × 3 次 × 两模式（960 次），完整证据
    python tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 3 \
        --concurrency 6 --vendor-concurrency kimi=2 --ablation none --tag eval \
        --run-dir runs/<ts>-eval

    # 2) 消融：只跑 20 个门禁 A–T × 4 家 × 两模式 × 2 次（320 次），写同一个 run-dir
    python tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 2 \
        --concurrency 6 --vendor-concurrency kimi=2 --ablation no-evidence --tag eval \
        --run-dir runs/<ts>-eval --cases <20 个门禁 A–T id，完整列表见 --help 示例>

    # 先验证管线：20 门禁 × 4 家 × 3 次两字段（240 次）
    python tools/predict_ledger.py --cases-dir eval_cases --mode fields --repeat 3 \
        --vendors deepseek,minimax,glm,kimi --tag eval --run-dir runs/<ts>-eval

    # 断点续跑：再跑一遍同样的命令；已存在的 (case, vendor, mode, repeat, ablation) 一律跳过
    # （包括 error 条目，避免反复烧失败条目）；要重试失败条目加 --retry-errors。
    # 新条目追加进 entries.jsonl，退出时重写完整 ledger.json。

规则 profile（PLAN §21.5）：
    python tools/predict_ledger.py --rules-profile rules-v1   # 默认：与旧版 RULES 逐字节相同
    python tools/predict_ledger.py --rules-profile rules-v2   # 只在 RULES 末尾追加两条澄清
    # rules-v2 复核请用独立 run 目录（如 runs/<ts>-eval-rules2）；
    # 同一 run 目录不允许混用 rules-v1 与 rules-v2，避免两套题面记成一套。

关键约定：
  * 每条最多尝试 3 次（首次 + 2 次重试）；空响应/解析失败/超时/5xx/429 重试，
    其他 4xx 与配置错误不重试。失败照实记 error，不换题、不补答。
  * 超时：provider 配置的 timeout > Kimi/MiniMax 默认 180 s > 全局默认 120 s
    （`--timeout` 改全局默认）；max_tokens：provider 配置 > 内置回退
    （deepseek/glm 1200、kimi 4000、minimax 4096）；`--max-tokens` 可整体覆盖。
  * 并发：全局上限 `--concurrency`（默认 2）；厂商上限 `--vendor-concurrency kimi=2`
    （Kimi 默认限 1，可覆盖为 2/3/4…），总并发永不超过全局上限。
  * 续跑：已存在的 (case, vendor, mode, repeat, ablation) 一律跳过（含 error 条目）；
    `--retry-errors` 才重试之前 error 的条目。
  * 消融只由调用者用 `--cases` 指定案例；本工具不猜哪些案例该消融。
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import re
import socket
import sys
import threading
import time
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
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

#: rules-v2 只在 RULES 末尾追加两条口径澄清（采样点容差 + verified 语义），
#: 不改判据、不加答案、不改输入数据、不改门禁。
RULES_V2_APPENDIX = (
    "\n\n补充澄清（仅澄清口径，不改变上述判据）：\n"
    "- 采样点容差：CAN 采样点与约束目标（clock_requirements.can_bit_timing.sample_point_pct）"
    "比较时容差 2.5 个百分点；只有 |固件采样点 − 约束目标| > 2.5 才 FAIL，容差内视为满足。\n"
    "- verified 语义：memory_budget.verified / clock_requirements.verified 只是对应约束段的填写状态，"
    "不等于器件未核实；器件常数是否核实看 device.verified（即器件文件的 source.verified），"
    "型号是否核实看 target_mcu_model.verified；不要把前两者误读为器件未核实。"
)

#: 规则 profile：rules-v1 必须与旧版 RULES 逐字节相同；rules-v2 只在末尾追加澄清。
#: rules-v3 在 v1 上追加新板语义、new_source 与构建绑定；v4 再补 TIM/ADC 实例解析、
#: AF 编号与 F1 AFIO 重映射。v1/v2/v3 只用于复现历史 run。
RULES_PROFILES = ("rules-v1", "rules-v2", "rules-v3", "rules-v4", "rules-v5")
DEFAULT_RULES_PROFILE = "rules-v1"
RULES_V2 = RULES + RULES_V2_APPENDIX
RULES_V3_APPENDIX = (
    "\n\n当前门禁补充（rules-v3；不改变三态优先级 FAIL > PENDING > PASS）：\n"
    "- 新板语义：给了 --new（board 里有 new_provenance / 新板事实）时，"
    "型号一致性比新板 mcu，板载晶振取新板 crystals，旧板只作迁移前事实；"
    "新板缺主控/晶振 → PENDING，不退回旧板。--new 读不出来或约束缺 new_source → PENDING；"
    "new_source.kind 或 enet_sha256 不符 → FAIL。\n"
    "- 旧板→新板变化：约束必须声明 new_source；网表 diff 里变化的脚必须被 pins_mapping 覆盖。\n"
    "- 构建绑定：固件适配性除固件声明外，还要求 constraints.build.manifest 指向的构建清单存在，"
    "且 ELF、固件文件与清单列出的源码摘要一致；缺清单/摘要 → PENDING，摘要不一致 → FAIL。\n"
    "- 中断/DMA：固件声明的中断（NVIC.* / NVIC_EnableIRQ / HAL_NVIC_EnableIRQ 等）"
    "与 DMA 句柄（Instance/Init.Channel）必须在目标器件的带页码向量表/DMA 请求映射表里；"
    "名称或映射不符 → FAIL，器件证据缺失 → PENDING。\n"
    "- 旧板来源：kind=project 比 enet_sha256；kind=project_modified 比 base_enet_sha256 并要声明 modifications；"
    "kind=kicad 比 design_sha256；kind=synthetic 不判新鲜度。\n"
)
RULES_V3 = RULES + RULES_V2_APPENDIX + RULES_V3_APPENDIX
RULES_V4_APPENDIX = (
    "\n\n当前门禁补充（rules-v4；不改变三态优先级 FAIL > PENDING > PASS）：\n"
    "- 引脚复用还包括 AF 编号：F407 约束里的 alt_function 必须与目标脚数据手册复用表一致；"
    "固件 C 引脚表声明的 AF 编号与数据手册不一致 → FAIL。模拟通道没有 AF0–AF15 编号。\n"
    "- CubeMX .ioc 的 S_TIMx_CHy / ADCx_INn 是共享占位信号，必须按 SH 记录解析为实际外设实例"
    "（如 TIM1_CH1 / ADC1_IN7）后再与约束的 pins_mapping 对照；多 ADC 实例共享同一脚、"
    "对应同一通道时不算引脚冲突。\n"
    "- STM32F103 没有 AF0–AF15：TIM1–TIM4 按 AFIO_MAPR 的 TIMx_REMAP 选择器路由；同一 TIM 的"
    "多个约束信号必须由同一个选择器同时路由。固件 HAL 重映射宏声明的选择器与引脚表冲突 → FAIL。\n"
)
RULES_V4 = RULES_V3 + RULES_V4_APPENDIX
RULES_V5_APPENDIX = (
    "\n\n当前门禁补充（rules-v5；只修正输入语义与口径，不改变三态优先级）：\n"
    "- 给了新板时，题面的 new_mcu / new_crystals 就是「新板」的 mcu / crystals 事实。\n"
    "  型号一致性必须用 target_mcu_model 对 new_mcu；板载晶振必须用 clock_requirements.hse_hz 对\n"
    "  new_crystals。board.mcu / board.crystals 是旧板迁移前事实，不能因它们看起来像旧板就报 PENDING。\n"
    "- board.new_board_pins 是给了新板后的现行脚→网络表；引脚占用与复用看它，不拿旧 board_pins 的旧网络\n"
    "  否新板。pins_mapping.board_net 是目标脚在新板上的网络名，不要求与 signal 同名（如 CAN1_TX 可以\n"
    "  接到 CAN_2_TX 网络）；与 new_board_pins[target_pin] 一致即视为已声明。\n"
    "- 旧板→新板变化：若新板某脚的 net 与旧板不同，且该脚已在 pins_mapping 里以 target_pin 与\n"
    "  board_net 声明（change_kind / peripheral 只是说明字段），该脚算已声明，不得因此判 FAIL 或 PENDING。\n"
    "- 固件声明是否齐备只看已抽出的 firmware 段（pins / clock / can）；verified=false 只是约束段填写状态，\n"
    "  不使固件适配性 PENDING；不要在没有相反固件证据时判固件 FAIL。\n"
)
RULES_V5 = RULES_V4 + RULES_V5_APPENDIX
RULES_BY_PROFILE = {"rules-v1": RULES, "rules-v2": RULES_V2, "rules-v3": RULES_V3,
                    "rules-v4": RULES_V4, "rules-v5": RULES_V5}


def normalize_rules_profile(profile: str | None) -> str:
    """校验 rules profile；None 或空串按默认 rules-v1 处理。"""
    name = str(profile).strip() if profile is not None else DEFAULT_RULES_PROFILE
    if not name:
        name = DEFAULT_RULES_PROFILE
    if name not in RULES_BY_PROFILE:
        raise ValueError(f"未知 rules profile：{profile}（可选：{' / '.join(RULES_PROFILES)}）")
    return name


def rules_for_profile(profile: str | None = None) -> str:
    """返回该 profile 的规则文本；rules-v1 就是原 RULES 对象。"""
    return RULES_BY_PROFILE[normalize_rules_profile(profile)]


SCHEMA = {"verdict": "PASS | FAIL | PENDING | UNKNOWN",
          "deciding_stage": "八个环节名之一，或 NONE（总判决 PASS），或 UNKNOWN"}

#: 逐环节模式：只问 8 个环节，总判决由工具按规则合成（不靠模型聚合）。
STAGE_SCHEMA = {"stages": {name: "PASS | FAIL | PENDING | SKIPPED | UNKNOWN" for name in STAGES}}

MODES = ("fields", "stages")
MODE_ORDER = {"fields": 0, "stages": 1}
ABLATIONS = ("none", "no-evidence")
ABLATION_ORDER = {"none": 0, "no-evidence": 1}
MODE_TITLES = {"fields": "两字段", "stages": "逐环节"}

#: 已知四家（PLAN §十八）；CLI 默认跑所有已配置的已知厂商。
KNOWN_VENDORS = ("deepseek", "minimax", "glm", "kimi")

#: 单条最多尝试次数：首次 + 2 次重试。
MAX_ATTEMPTS = 3
#: 空响应/解析失败后的重试提示（沿用旧行为：追加在用户消息后）。
RETRY_SUFFIX = ("\n\n上次的回复为空或被截断。只输出 JSON 对象本身："
                "不要思考过程，不要解释，不要 Markdown 代码块。")

#: 内置 max_tokens 回退（provider 配置里的 max_tokens 优先，`--max-tokens` 覆盖一切）。
DEFAULT_MAX_TOKENS = {"deepseek": 1200, "glm": 1200, "kimi": 4000, "minimax": 4096}
#: 厂商级并发默认；可用 `--vendor-concurrency` 覆盖。总并发不超过全局 --concurrency。
DEFAULT_VENDOR_CONCURRENCY = {"kimi": 1}

VALID_RESULTS = ("相符", "不符", "未作答", "过度自信")


# ---------------------------------------------------------------- 输入

def case_dirs(cases_dir: Path | None = None) -> list[Path]:
    """案例目录列表（默认 cases/；每个子目录含 case.json）。"""
    root = Path(cases_dir) if cases_dir is not None else CASES
    return sorted(p for p in root.iterdir() if (p / "case.json").is_file())


def load_case(case_dir: Path) -> dict:
    case_dir = Path(case_dir)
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


_REDACT_KEYS = ("note", "_comment", "comment", "description")


def _redact_tree(obj):
    """去掉会直接给出答案/叙事的字段：note、comment、description。

    只用于盲题的题面；默认（redact=False）保持 rules-v1 题面逐字节不变。
    """
    if isinstance(obj, dict):
        return {k: _redact_tree(v) for k, v in obj.items() if k not in _REDACT_KEYS}
    if isinstance(obj, list):
        return [_redact_tree(v) for v in obj]
    return obj


def _redact_constraints(constraints: dict) -> dict:
    """约束是判据输入，但其中的 provenance/note/generated_* 是案件叙事，不是判据数据。"""
    out = copy.deepcopy(constraints)
    for key in ("provenance", "generated_at", "generated_by", "gate"):
        out.pop(key, None)
    return _redact_tree(out)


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


def _elf_view(path: Path | None, ablation: str = "none") -> dict:
    """ELF 是二进制，但段表就是「网表」级别的输入：给出段表与计量口径，模型自己结算。

    no-evidence 消融：只保留 `present`，不给 sections / rule（解析失败也不暴露 error）。
    """
    if path is None or not path.is_file():
        return {"present": False}
    if ablation == "no-evidence":
        return {"present": True}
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


def _pin_capabilities(case: dict, ablation: str = "none") -> dict:
    """每个目标脚在 ST 官方引脚数据里支持的信号（null=没有该器件的引脚数据）。

    no-evidence 消融：每个目标脚仍在，但能力一律置 null。
    """
    mapping = case["constraints"].get("pins_mapping") or []
    pins = [item.get("target_pin") for item in mapping if item.get("target_pin")]
    if ablation == "no-evidence":
        return {pin: None for pin in pins}
    pin_data = gate_mod._pin_capability_data(case["device"])  # 与门禁同一份数据
    out = {}
    for pin in pins:
        out[pin] = sorted(pin_data.get(pin, []))[:24] if pin_data else None
    return out


def visible_input(case: dict, ablation: str = "none", redact: bool = False,
                  include_new_board_details: bool = False) -> dict:
    """模型能看到的全部信息：输入与规则，不含任何门禁输出。

    ablation="no-evidence" 只去掉 ELF 段表（保留 present）与引脚能力（置 null）；
    规则、约束、板级事实、固件抽取结果、器件常数都不变。
    """
    if ablation not in ABLATIONS:
        raise ValueError(f"未知 ablation：{ablation}（可选：{', '.join(ABLATIONS)}）")
    dev = case["device"]
    case_view = {"id": case["id"]}
    if not redact:
        case_view.update({"title": case["spec"].get("title"),
                          "description": case["spec"].get("description")})
    constraints = _redact_constraints(case["constraints"]) if redact else case["constraints"]
    board = _compact_board(case["old_data"], case["new_data"])
    if include_new_board_details and case.get("new_data"):
        board = dict(board)
        board["new_mcu"] = case["new_data"].get("mcu")
        board["new_crystals"] = case["new_data"].get("crystals")
    if redact:
        board = _redact_tree(board)
    return {
        "case": case_view,
        "constraints": constraints,
        "board": board,
        "firmware": _firmware_view(case["constraints"], case["constraints_path"]),
        "device": {
            "name": (dev.get("device") or dev.get("part_number")),
            "clock": dev.get("clock"),
            "can": dev.get("can"),
            "memory": dev.get("memory"),
            "verified": (dev.get("source") or {}).get("verified"),
        },
        "pin_capabilities": _pin_capabilities(case, ablation),
        "elf": _elf_view(case["elf"], ablation),
    }


# ---------------------------------------------------------------- 预测

def build_prompt(case: dict, ablation: str = "none",
                 rules_profile: str = DEFAULT_RULES_PROFILE,
                 redact: bool = False) -> tuple[str, str]:
    visible = visible_input(case, ablation, redact=redact,
                            include_new_board_details=(rules_profile == "rules-v5"))
    user = ("按规则预测这个案例。直接输出 JSON，不要思考过程，不要解释。\n"
            "输出形状：\n" + json.dumps(SCHEMA, ensure_ascii=False, indent=2)
            + "\n\n案例输入：\n" + json.dumps(visible, ensure_ascii=False, indent=2))
    return rules_for_profile(rules_profile), user


def build_stage_prompt(case: dict, ablation: str = "none",
                       rules_profile: str = DEFAULT_RULES_PROFILE,
                       redact: bool = False) -> tuple[str, str]:
    """逐环节模式：不给总判决，避免把「聚合错误」算成「判据错误」。"""
    visible = visible_input(case, ablation, redact=redact,
                            include_new_board_details=(rules_profile == "rules-v5"))
    user = ("按规则给 8 个环节各一个判决；不要给总判决，总判决由工具按规则合成。"
            "直接输出 JSON，不要思考过程，不要解释。\n输出形状：\n"
            + json.dumps(STAGE_SCHEMA, ensure_ascii=False, indent=2)
            + "\n\n案例输入：\n" + json.dumps(visible, ensure_ascii=False, indent=2))
    return rules_for_profile(rules_profile), user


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


# ---------------------------------------------------------------- 统计（本模块自带，供 LEDGER.md 与测试用；正式报表见 eval_report.py）

def _mode_of(entry: dict) -> str:
    """entry 的模式；兼容旧条目（无 mode 字段时按 comparison 形状推断）。"""
    mode = entry.get("mode")
    if mode in MODES:
        return mode
    c = entry.get("comparison")
    if isinstance(c, dict) and "stages" in c and "stage" not in c:
        return "stages"
    return "fields"


def wilson_interval(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson 95% 区间（比例）。n=0 返回 (0.0, 1.0)：没有样本，不假装知道。"""
    if n <= 0:
        return (0.0, 1.0)
    k = max(0, min(int(k), int(n)))
    p = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = z * ((p * (1 - p) / n + z2 / (4 * n * n)) ** 0.5) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def repeat_consistency(entries: list[dict], mode: str | None = None) -> dict:
    """重复一致率：按 (case, vendor, mode, ablation) 分组。

    * same        = 该组所有重复都作答、且预测判决完全一致；
    * all_correct = 该组所有重复的判决都与门禁相符；
    * sway        = 该组预测判决不全同（含「部分未作答」与「不同判决」；全未作答不算摇摆）。
    组内重复次数 > 1 的才参与汇总；没有重复条目时退化为逐条统计。
    """
    groups: dict[tuple, list[dict]] = {}
    for e in entries:
        m = _mode_of(e)
        if mode is not None and m != mode:
            continue
        key = (e.get("case"), e.get("vendor"), m, e.get("ablation") or "none")
        groups.setdefault(key, []).append(e)

    rows = []
    for key, items in sorted(groups.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]), MODE_ORDER.get(kv[0][2], 9), ABLATION_ORDER.get(kv[0][3], 9))):
        items = sorted(items, key=lambda e: int(e.get("repeat") or 1))
        preds = [e.get("predicted_verdict") for e in items]
        distinct = set(preds)
        all_answered = all(p is not None for p in preds)
        same = all_answered and len(distinct) == 1
        correct = sum(1 for e in items
                      if ((e.get("comparison") or {}).get("verdict") or {}).get("result") == "相符")
        rows.append({
            "case": key[0], "vendor": key[1], "mode": key[2], "ablation": key[3],
            "repeats": len(items), "predicted": preds,
            "same": same, "all_correct": len(items) >= 1 and correct == len(items),
            "correct": correct, "answered": sum(1 for p in preds if p is not None),
            "sway": len(distinct) > 1,
        })

    multi = [r for r in rows if r["repeats"] > 1]
    target = multi if multi else rows
    by_vendor: dict[str, dict] = {}
    for vendor in sorted({r["vendor"] for r in target}):
        sub = [r for r in target if r["vendor"] == vendor]
        by_vendor[vendor] = {
            "groups": len(sub),
            "same": sum(1 for r in sub if r["same"]),
            "all_correct": sum(1 for r in sub if r["all_correct"]),
            "sway": sum(1 for r in sub if r["sway"]),
        }
    return {
        "groups": len(target),
        "same": sum(1 for r in target if r["same"]),
        "all_correct": sum(1 for r in target if r["all_correct"]),
        "sway": [{"case": r["case"], "vendor": r["vendor"], "mode": r["mode"],
                  "ablation": r["ablation"], "predicted": r["predicted"]}
                 for r in target if r["sway"]],
        "by_vendor": by_vendor,
        "rows": rows,
    }


def ablation_summary(entries: list[dict]) -> dict:
    """按（厂商 × 模式）对比完整证据（none）与无证据（no-evidence）的判决相符率。

    只比**共同案例子集**，且重复数取两边较小值（例如完整 3 次 / 消融 2 次 → 各取前 2 次），
    避免两边案例集或重复次数不同造成不可比的比率。正式口径以 eval_report.py 的 EVAL.md 为准。
    """
    groups: dict[tuple, dict[str, list[dict]]] = {}
    for e in entries:
        ab = e.get("ablation") or "none"
        if ab not in ("none", "no-evidence"):
            continue
        key = (e.get("vendor"), _mode_of(e))
        groups.setdefault(key, {"none": [], "no-evidence": []})[ab].append(e)

    def _count(items: list[dict]) -> dict:
        k = sum(1 for e in items
                if ((e.get("comparison") or {}).get("verdict") or {}).get("result") == "相符")
        return {"k": k, "n": len(items)}

    rows = []
    for vendor, mode in sorted(groups, key=lambda vm: (MODE_ORDER.get(vm[1], 9), str(vm[0]))):
        none_items = groups[(vendor, mode)]["none"]
        ne_items = groups[(vendor, mode)]["no-evidence"]
        if not none_items or not ne_items:
            continue
        common = sorted({e.get("case") for e in none_items} & {e.get("case") for e in ne_items})
        if not common:
            continue
        max_none = max(int(e.get("repeat") or 1) for e in none_items if e.get("case") in common)
        max_ne = max(int(e.get("repeat") or 1) for e in ne_items if e.get("case") in common)
        matched = min(max_none, max_ne)
        full = _count([e for e in none_items
                       if e.get("case") in common and int(e.get("repeat") or 1) <= matched])
        ne = _count([e for e in ne_items
                     if e.get("case") in common and int(e.get("repeat") or 1) <= matched])
        rate = lambda b: (b["k"] / b["n"]) if b["n"] else 0.0
        rows.append({
            "vendor": vendor, "mode": mode,
            "cases": len(common), "repeats": matched,
            "full": {**full, "rate": rate(full), "ci": wilson_interval(full["k"], full["n"])},
            "no_evidence": {**ne, "rate": rate(ne), "ci": wilson_interval(ne["k"], ne["n"])},
            "delta": round((rate(ne) - rate(full)) * 100, 1),
        })
    return {"rows": rows}


def summarize_stages(entries: list[dict]) -> dict:
    entries = [e for e in entries if _mode_of(e) == "stages"]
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
    entries = [e for e in entries if _mode_of(e) == "fields"]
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


# ---------------------------------------------------------------- 渲染（单次 run 的旧格式保持兼容）

def render(entries: list[dict]) -> str:
    entries = [e for e in entries if _mode_of(e) == "fields"]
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
    entries = [e for e in entries if _mode_of(e) == "stages"]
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


def _demote_section(text: str) -> str:
    """把 render/render_stages 的输出嵌进评测台账：去掉一级标题，把二级标题降为三级。"""
    lines = text.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    while lines and not lines[0].strip():
        lines = lines[1:]
    return "\n".join(("### " + line[3:]) if line.startswith("## ") else line for line in lines)


def render_ledger(entries: list[dict], meta: dict | None = None) -> str:
    """LEDGER.md：单次旧 run 保持旧格式；多模式/多重复/消融时写批次汇总 + 按模式分节。"""
    meta = meta or {}
    modes = [m for m in MODES if any(_mode_of(e) == m for e in entries)]
    repeats = [int(e.get("repeat") or 1) for e in entries]
    repeat = max(repeats) if repeats else int(meta.get("repeat") or 1)
    ablations = [a for a in ABLATIONS if any((e.get("ablation") or "none") == a for e in entries)]
    multi = len(modes) > 1 or repeat > 1 or ablations not in ([], ["none"])
    if not multi:
        if modes == ["stages"]:
            return render_stages(entries)
        return render(entries)

    bt = chr(96)
    lines = ["# 模型预测台账（评测批次）", "",
             "由 " + bt * 3 + "python tools/predict_ledger.py" + bt * 3 + " 生成，不要手改。", "",
             "模型只看输入与判据规则，看不到门禁输出；预测不进 verdict，只与门禁逐项比对。", ""]
    lines.append(f"- 条目：{len(entries)}（失败/未作答 {sum(1 for e in entries if e.get('error'))}）")
    lines.append(f"- 案例：{len({e['case'] for e in entries})} 个；厂商：{', '.join(_vendors_in(entries)) or '—'}")
    lines.append(f"- 模式：{', '.join(modes) or '—'}；重复：{repeat}；消融：{', '.join(ablations) or 'none'}")
    profiles_seen = [p for p in RULES_PROFILES if any(_profile_of(e) == p for e in entries)]
    shown_profile = meta.get("rules_profile")
    if shown_profile not in RULES_PROFILES and shown_profile != "mixed":
        shown_profile = (profiles_seen[0] if len(profiles_seen) == 1
                         else ("mixed" if len(profiles_seen) > 1 else None))
    if shown_profile and shown_profile != DEFAULT_RULES_PROFILE:
        lines.append(f"- 规则 profile：{shown_profile}")
    if meta.get("tag"):
        lines.append(f"- 标签：{meta['tag']}")
    if meta.get("cases_dir"):
        lines.append(f"- 案例目录：{meta['cases_dir']}")
    lines.append("")

    if repeat > 1:
        rc = repeat_consistency(entries)
        if rc["groups"]:
            lines += ["## 重复一致率", "",
                      "同判 = 同一（案例 × 厂商 × 模式 × 消融）的 N 次预测判决全同；"
                      "全对 = N 次全与门禁相符；摇摆 = 预测判决不全同。", "",
                      "| 厂商 | 组数 | 同判 | 全对 | 摇摆 |", "| --- | --- | --- | --- | --- |"]
            for vendor, row in sorted(rc["by_vendor"].items()):
                lines.append(f"| {vendor} | {row['groups']} | {row['same']} | "
                             f"{row['all_correct']} | {row['sway']} |")
            lines.append("")
            if rc["sway"]:
                lines += ["摇摆组（预测不全同）：", ""]
                for item in rc["sway"]:
                    lines.append(f"- {item['case']} · {item['vendor']} · {item['mode']} · "
                                 f"{item['ablation']}：{item['predicted']}")
                lines.append("")

    if "none" in ablations and "no-evidence" in ablations:
        ab = ablation_summary(entries)
        if ab["rows"]:
            lines += ["## 消融（完整证据 vs 无证据）", "",
                      "按（厂商 × 模式）比较判决相符率；只比共同案例子集，重复数取两边较小值。", "",
                      "| 厂商 | 模式 | 共同子集 | 完整证据 | 无证据 | Δ |",
                      "| --- | --- | --- | --- | --- | --- |"]
            for row in ab["rows"]:
                lines.append(f"| {row['vendor']} | {row['mode']} | "
                             f"{row['cases']} 案 × {row['repeats']} 次 | "
                             f"{row['full']['k']}/{row['full']['n']} | "
                             f"{row['no_evidence']['k']}/{row['no_evidence']['n']} | "
                             f"{row['delta']:+.1f} pp |")
            lines.append("")

    for m in modes:
        items = [e for e in entries if _mode_of(e) == m]
        lines += [f"## 模式：{MODE_TITLES.get(m, m)}（{m}，{len(items)} 条）", ""]
        body = render(items) if m == "fields" else render_stages(items)
        lines += [_demote_section(body), ""]
    return "\n".join(lines)


def _vendors_in(entries: list[dict]) -> list[str]:
    out: list[str] = []
    for e in entries:
        vendor = e.get("vendor")
        if vendor and vendor not in out:
            out.append(vendor)
    return out


# ---------------------------------------------------------------- 重试与超时

def is_retryable_error(exc: BaseException) -> bool:
    """空响应/解析失败/超时/5xx/429 重试；其他 4xx 与配置/密钥错误不重试。"""
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return True
    if isinstance(exc, router_mod.LlmError):
        status = getattr(exc, "status", None)
        if status is not None:
            return status in (408, 425, 429) or status >= 500
        text = str(exc)
        for hint in ("缺少密钥", "未配置的厂商", "缺少字段", "只认", "未实现的协议"):
            if hint in text:
                return False
        return True
    if isinstance(exc, (ValueError, json.JSONDecodeError)):
        return True
    return True


def _retry_delay(exc: BaseException, attempt: int, retry_backoff: float) -> float:
    """429/5xx/超时/传输错误按 retry_backoff * attempt 退避；解析失败与未知异常不等。"""
    if not retry_backoff or retry_backoff <= 0:
        return 0.0
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return retry_backoff * attempt
    if isinstance(exc, router_mod.LlmError):
        status = getattr(exc, "status", None)
        if status is None or status == 429 or status >= 500:
            return retry_backoff * attempt
    return 0.0


def _call_vendor(router, vendor: str, user: str, system: str, budget: int):
    # DeepSeek 支持关思考；其他厂商没有这个开关，传了反而报错。
    extra = {"thinking": {"type": "disabled"}} if vendor == "deepseek" else None
    return router.ask_vendor(vendor, user, system=system, max_tokens=budget, temperature=0.0,
                             extra_body=extra)


def _budget_for(vendor: str, override: int | None = None) -> int:
    if override is not None:
        return int(override)
    conf = router_mod.provider_of(vendor)
    if conf.get("max_tokens") is not None:
        return int(conf["max_tokens"])
    return int(DEFAULT_MAX_TOKENS.get(vendor, 1200))


def _timeout_for(router, vendor: str) -> float:
    method = getattr(router, "timeout_for", None)
    if callable(method):
        try:
            return float(method(vendor))
        except Exception:
            pass
    try:
        conf = router_mod.provider_of(vendor)
    except Exception:
        conf = {}
    if conf.get("timeout") is not None:
        return float(conf["timeout"])
    return float(router_mod.VENDOR_TIMEOUTS.get(vendor, router_mod.DEFAULT_TIMEOUT))


def _temperature_for(vendor: str) -> float:
    try:
        conf = router_mod.provider_of(vendor)
    except Exception:
        conf = {}
    return float(conf["temperature"]) if conf.get("temperature") is not None else 0.0


def _rel_record_path(path, run_dir) -> str | None:
    if not path:
        return None
    p = Path(path)
    if run_dir is not None:
        try:
            return str(p.resolve().relative_to(Path(run_dir).resolve())).replace("\\", "/")
        except (ValueError, OSError):
            pass
    return str(path)


# ---------------------------------------------------------------- 条目键、续跑与元数据

def entry_key(entry: dict) -> tuple:
    """续跑去重键：(case, vendor, mode, repeat, ablation)。

    rules_profile 不进键：一个 run 目录只允许一套规则题面，由
    ensure_consistent_profile / ensure_consistent_redact 在续跑前校验，
    避免不同题面混记成一套。
    """
    return (str(entry.get("case")), str(entry.get("vendor")), _mode_of(entry),
            int(entry.get("repeat") or 1), entry.get("ablation") or "none")


def _profile_of(entry: dict) -> str:
    """条目的 rules profile；旧条目（无该字段）按 rules-v1 处理。"""
    profile = entry.get("rules_profile")
    return profile if profile in RULES_PROFILES else DEFAULT_RULES_PROFILE


def ensure_consistent_profile(entries: list[dict], rules_profile: str) -> None:
    """同一 run 目录不允许混用两套规则题面；不一致直接报错，避免两套结果记成一套。"""
    profiles = [p for p in RULES_PROFILES if any(_profile_of(e) == p for e in entries)]
    if any(p != rules_profile for p in profiles):
        raise ValueError(
            f"已有条目的 rules profile 为 {', '.join(profiles)}，"
            f"与本次 rules_profile={rules_profile} 不一致；"
            "同一 run 目录不能混用两套题面，请换独立 run 目录（如 runs/<ts>-eval-rules2）")


def ensure_consistent_redact(entries: list[dict], redact_input: bool) -> None:
    """同一 run 目录不允许混用原题面与去泄漏题面。"""
    seen = {bool(e.get("redact_input")) for e in entries}
    if seen and (redact_input not in seen or len(seen) > 1):
        raise ValueError(
            f"已有条目的 redact_input={sorted(seen)}，与本次 redact_input={bool(redact_input)} 不一致；"
            "同一 run 目录不能混用两套题面，请换独立 run 目录（如 runs/<ts>-eval-noleak）")


def normalize_entry(entry: dict, default_mode: str = "fields",
                    default_profile: str = DEFAULT_RULES_PROFILE) -> dict:
    """给旧条目补 mode/repeat/ablation/tag/rules_profile；不改动已有合法值。"""
    e = dict(entry)
    mode = e.get("mode")
    if mode not in MODES:
        c = e.get("comparison")
        if isinstance(c, dict) and "stages" in c and "stage" not in c:
            mode = "stages"
        else:
            mode = default_mode if default_mode in MODES else "fields"
    e["mode"] = mode
    try:
        rep = int(e.get("repeat") or 1)
    except (TypeError, ValueError):
        rep = 1
    e["repeat"] = max(1, rep)
    if e.get("ablation") not in ABLATIONS:
        e["ablation"] = "none"
    if e.get("rules_profile") not in RULES_PROFILES:
        e["rules_profile"] = (default_profile if default_profile in RULES_PROFILES
                              else DEFAULT_RULES_PROFILE)
    e["redact_input"] = bool(e.get("redact_input"))
    e.setdefault("tag", None)
    return e


def _sort_entries(entries: list[dict]) -> list[dict]:
    return sorted(entries, key=lambda e: (str(e.get("case")), str(e.get("vendor")),
                                          MODE_ORDER.get(_mode_of(e), 9),
                                          int(e.get("repeat") or 1),
                                          ABLATION_ORDER.get(e.get("ablation") or "none", 9)))


def load_existing_entries(run_dir) -> list[dict]:
    """读旧 run 目录的已完成条目：优先 ledger.json，再用 entries.jsonl 覆盖（后者后写为准）。

    容错：文件缺失/损坏/半行 JSON 都跳过；旧条目（无 mode/repeat/ablation/rules_profile）
    按形状、run.json 的 label 与 meta 的 rules_profile 补默认值；同一 key 只保留最后一条。
    """
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        return []
    default_mode = "fields"
    default_profile = DEFAULT_RULES_PROFILE
    run_json = run_dir / "run.json"
    if run_json.is_file():
        try:
            run_meta = json.loads(run_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            run_meta = {}
        if isinstance(run_meta, dict):
            label = str(run_meta.get("label") or "")
            if "stages" in label and "fields" not in label:
                default_mode = "stages"
            if run_meta.get("rules_profile") in RULES_PROFILES:
                default_profile = run_meta["rules_profile"]

    by_key: dict[tuple, dict] = {}

    def add(raw) -> None:
        if not isinstance(raw, dict) or not raw.get("case") or not raw.get("vendor"):
            return
        e = normalize_entry(raw, default_mode, default_profile)
        by_key[entry_key(e)] = e

    ledger_path = run_dir / "ledger.json"
    if ledger_path.is_file():
        try:
            data = json.loads(ledger_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = None
        if isinstance(data, dict):
            meta = data.get("meta")
            if isinstance(meta, dict):
                modes = meta.get("modes")
                if not isinstance(modes, list):
                    modes = [meta.get("mode")] if meta.get("mode") in MODES else []
                modes = [m for m in modes if m in MODES]
                if modes == ["stages"]:
                    default_mode = "stages"
                elif "fields" in modes:
                    default_mode = "fields"
                if meta.get("rules_profile") in RULES_PROFILES:
                    default_profile = meta["rules_profile"]
            for raw in data.get("entries") or []:
                add(raw)
        elif isinstance(data, list):
            for raw in data:
                add(raw)

    entries_path = run_dir / "entries.jsonl"
    if entries_path.is_file():
        try:
            text = entries_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                raw = json.loads(line)
            except json.JSONDecodeError:
                continue  # 崩溃时可能留下半行；已落盘的其它条目仍可用
            add(raw)

    return _sort_entries(list(by_key.values()))


def build_meta(entries: list[dict], invocation: dict | None = None) -> dict:
    """ledger.json 的 meta：实际内容（按 entries 汇总）+ 本次调用口径（invocation）。"""
    inv = dict(invocation or {})
    modes_present = [m for m in MODES if any(_mode_of(e) == m for e in entries)]
    ablations_present = [a for a in ABLATIONS if any((e.get("ablation") or "none") == a for e in entries)]
    profiles_present = [p for p in RULES_PROFILES if any(_profile_of(e) == p for e in entries)]
    vendors_present = _vendors_in(entries)
    repeats = [int(e.get("repeat") or 1) for e in entries]
    inv_modes = [m for m in (inv.get("modes") or []) if m in MODES]
    inv_mode = inv.get("mode") if inv.get("mode") in ("fields", "stages", "both") else (
        inv_modes[0] if len(inv_modes) == 1 else ("both" if len(inv_modes) > 1 else None))
    inv_ablation = inv.get("ablation") if inv.get("ablation") in ABLATIONS else None
    if inv_ablation is not None:
        top_ablation = inv_ablation
    elif len(ablations_present) == 1:
        top_ablation = ablations_present[0]
    elif not ablations_present:
        top_ablation = "none"
    else:
        top_ablation = "mixed"
    inv_profile = inv.get("rules_profile") if inv.get("rules_profile") in RULES_PROFILES else None
    if inv_profile is not None:
        top_profile = inv_profile
    elif len(profiles_present) == 1:
        top_profile = profiles_present[0]
    elif not profiles_present:
        top_profile = DEFAULT_RULES_PROFILE
    else:
        top_profile = "mixed"
    inv_vendors = [v for v in (inv.get("vendors") or []) if v in vendors_present]
    vendors_meta = inv_vendors + [v for v in vendors_present if v not in inv_vendors]
    meta = {
        "label": inv.get("label"),
        "cases_dir": inv.get("cases_dir") or "cases",
        "case_ids": sorted({str(e.get("case")) for e in entries}),
        "case_count": len({e.get("case") for e in entries}),
        "mode": inv_mode or (modes_present[0] if len(modes_present) == 1
                             else ("both" if len(modes_present) > 1 else "fields")),
        "modes": modes_present or inv_modes,
        "repeat": max(repeats) if repeats else max(1, int(inv.get("repeat") or 1)),
        "ablation": top_ablation,
        "ablations": ablations_present or ([inv_ablation] if inv_ablation else ["none"]),
        "vendors": vendors_meta or vendors_present or list(inv.get("vendors") or []),
        "tag": inv.get("tag"),
        "rules_profile": top_profile,
        "rules_profiles": profiles_present or ([inv_profile] if inv_profile else [DEFAULT_RULES_PROFILE]),
        "redact_input": (bool(inv.get("redact_input")) if inv.get("redact_input") is not None
                         else any(bool(e.get("redact_input")) for e in entries)),
        "entry_count": len(entries),
        "error_count": sum(1 for e in entries if e.get("error")),
    }
    keep = ("cases_dir", "case_ids", "mode", "modes", "repeat", "ablation", "vendors", "tag",
            "rules_profile", "concurrency", "vendor_concurrency", "label", "attempts",
            "retry_backoff", "retry_errors", "timeout", "max_tokens", "argv",
            "redact_input")
    meta["invocation"] = {k: inv.get(k) for k in keep if k in inv}
    return meta


def write_ledger_outputs(out_dir, entries: list[dict], invocation: dict | None = None) -> dict:
    """写完整 ledger.json 与 LEDGER.md；返回 meta。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = build_meta(entries, invocation)
    ledger = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              "meta": meta, "entries": entries}
    (out_dir / "ledger.json").write_text(
        json.dumps(ledger, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8", newline="\n")
    (out_dir / "LEDGER.md").write_text(render_ledger(entries, meta), encoding="utf-8", newline="\n")
    return meta


# ---------------------------------------------------------------- 执行

def default_vendors() -> list[str]:
    return [router_mod.ROLES[role]["provider"] for role in router_mod.ROLES]


def default_cli_vendors() -> list[str]:
    """CLI 默认：已配置的已知四家（deepseek/minimax/glm/kimi）；都没有时退回角色厂商。"""
    try:
        table = router_mod.providers()
    except Exception:
        table = {}
    known = [v for v in KNOWN_VENDORS if v in table]
    return known or default_vendors()


def default_vendor_concurrency() -> dict[str, int]:
    """厂商级并发默认：Kimi=1；provider 配置里的 concurrency 字段可覆盖。"""
    limits = dict(DEFAULT_VENDOR_CONCURRENCY)
    try:
        table = router_mod.providers()
    except Exception:
        table = {}
    for name, conf in table.items():
        if isinstance(conf, dict) and conf.get("concurrency") is not None:
            try:
                limits[name] = max(1, int(conf["concurrency"]))
            except (TypeError, ValueError):
                pass
    return limits


def parse_vendor_concurrency(text: str | None, default: dict[str, int] | None = None) -> dict[str, int]:
    """解析 `kimi=2,minimax=3`；未列出的厂商不设厂商级上限（仍受全局并发约束）。"""
    limits = dict(DEFAULT_VENDOR_CONCURRENCY if default is None else default)
    if not text:
        return limits
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"厂商并发格式应为 vendor=N：{part}")
        name, value = part.split("=", 1)
        name = name.strip()
        if not name:
            raise ValueError(f"厂商并发缺少厂商名：{part}")
        try:
            num = int(value.strip())
        except ValueError as exc:
            raise ValueError(f"厂商并发必须是正整数：{part}") from exc
        if num < 1:
            raise ValueError(f"厂商并发必须 >= 1：{part}")
        limits[name] = num
    return limits


def _run_task(router, task: dict, *, max_attempts: int = MAX_ATTEMPTS,
              retry_backoff: float = 0.5, run_dir: Path | None = None) -> dict:
    """跑一条（案例 × 厂商 × 模式 × 重复 × 消融）：最多尝试 max_attempts 次，失败照实记。"""
    actual = task["actual"]
    vendor = task["vendor"]
    mode = task["mode"]
    system, user = task["system"], task["user"]
    started_dt = dt.datetime.now(dt.timezone.utc)
    t0 = time.perf_counter()
    entry = {
        "case": task["case_id"], "vendor": vendor, "model": None,
        "mode": mode, "repeat": task["repeat"], "ablation": task["ablation"], "tag": task.get("tag"),
        "rules_profile": task.get("rules_profile") or DEFAULT_RULES_PROFILE,
        "redact_input": bool(task.get("redact_input")),
        "predicted_verdict": None, "actual": actual, "comparison": None,
        "prediction": None, "error": None, "raw": None,
        "attempts": 0, "attempt_errors": [],
        "latency_ms": 0, "elapsed_ms": 0,
        "started_at": started_dt.isoformat(timespec="milliseconds"), "finished_at": None,
        "prompt_sha256": task["prompt_sha256"], "record_path": None, "usage": None,
        "max_tokens": task["max_tokens"], "timeout": task["timeout"],
        "temperature": task["temperature"],
    }
    budget = task["max_tokens"]
    latency_total = 0
    last_error: BaseException | None = None
    last_model = None
    last_usage = None
    last_raw = None
    prediction = None
    current_user = user
    attempts = max(1, int(max_attempts))

    for attempt in range(1, attempts + 1):
        entry["attempts"] = attempt
        attempt_t0 = time.perf_counter()
        try:
            result = _call_vendor(router, vendor, current_user, system, budget)
        except Exception as exc:
            latency_total += int((time.perf_counter() - attempt_t0) * 1000)
            entry["latency_ms"] = latency_total
            last_error = exc
            entry["attempt_errors"].append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
            if attempt >= attempts or not is_retryable_error(exc):
                break
            delay = _retry_delay(exc, attempt, retry_backoff)
            if delay:
                time.sleep(delay)
            continue

        attempt_latency = getattr(result, "latency_ms", None)
        if not isinstance(attempt_latency, (int, float)):
            attempt_latency = int((time.perf_counter() - attempt_t0) * 1000)
        latency_total += int(attempt_latency)
        entry["latency_ms"] = latency_total
        text = getattr(result, "text", None) or ""
        last_model = getattr(result, "model", None)
        last_usage = getattr(result, "usage", None)
        last_raw = text[:600]
        entry["model"] = last_model
        entry["raw"] = last_raw
        entry["usage"] = last_usage
        entry["record_path"] = _rel_record_path(getattr(result, "record_path", None), run_dir)
        try:
            prediction = parse_prediction(text)
        except (ValueError, json.JSONDecodeError) as exc:
            last_error = exc
            entry["attempt_errors"].append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
            current_user = user + RETRY_SUFFIX
            if attempt >= attempts:
                break
            continue
        last_error = None
        break

    entry["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")
    entry["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
    if last_error is None and prediction is not None:
        entry["prediction"] = prediction
        if mode == "stages":
            entry["predicted_verdict"] = aggregate(prediction.get("stages") or {})
            entry["comparison"] = compare_stages(prediction, actual)
        else:
            entry["predicted_verdict"] = _norm_verdict(prediction.get("verdict"))
            entry["comparison"] = compare(prediction, actual)
    else:
        entry["error"] = (f"{type(last_error).__name__}: {last_error}"
                          if last_error is not None else "未知错误：没有拿到可用响应")
        entry["predicted_verdict"] = None
        entry["comparison"] = None
        entry["prediction"] = None
    return entry


def _fallback_entry(task: dict, exc: BaseException) -> dict:
    """worker 自身意外抛错时的兜底条目：照实记失败，不补答案。"""
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")
    return {
        "case": task["case_id"], "vendor": task["vendor"], "model": None,
        "mode": task["mode"], "repeat": task["repeat"], "ablation": task["ablation"],
        "rules_profile": task.get("rules_profile") or DEFAULT_RULES_PROFILE,
        "redact_input": bool(task.get("redact_input")),
        "tag": task.get("tag"), "predicted_verdict": None, "actual": task["actual"],
        "comparison": None, "prediction": None,
        "error": f"{type(exc).__name__}: {exc}", "raw": None,
        "attempts": 0, "attempt_errors": [f"worker: {type(exc).__name__}: {exc}"],
        "latency_ms": 0, "elapsed_ms": 0, "started_at": now, "finished_at": now,
        "prompt_sha256": task.get("prompt_sha256"), "record_path": None, "usage": None,
        "max_tokens": task.get("max_tokens"), "timeout": task.get("timeout"),
        "temperature": task.get("temperature"),
    }


def _run_tasks(tasks: list[dict], worker, *, concurrency: int = 1,
               vendor_limits: dict[str, int] | None = None,
               on_entry=None) -> list[dict]:
    """并发调度：全局上限 concurrency，厂商上限 vendor_limits；返回与 tasks 同序的结果。

    调度器在主线程里非阻塞地申请厂商信号量，申请不到就试下一个任务；没有可提交的
    任务时等任一在飞任务完成。这样既守住「总并发 ≤ K」与「单厂商 ≤ 上限」，
    又避免 Kimi 限 1 时把线程池槽位全堵在 Kimi 上。
    """
    if not tasks:
        return []
    concurrency = max(1, int(concurrency))
    limits = {k: max(1, int(v)) for k, v in (vendor_limits or {}).items() if v}
    sems = {vendor: threading.Semaphore(n) for vendor, n in limits.items()}
    results: list[dict] = [None] * len(tasks)  # type: ignore[list-item]
    pending = deque(range(len(tasks)))
    inflight: dict = {}

    def run_one(index: int) -> dict:
        task = tasks[index]
        sem = sems.get(task["vendor"])
        try:
            try:
                entry = worker(task)
            except Exception as exc:  # worker 意外抛错也不能拖垮整批
                entry = _fallback_entry(task, exc)
            if on_entry is not None:
                on_entry(entry)
            return entry
        finally:
            if sem is not None:
                sem.release()

    with ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix="ledger") as pool:
        while pending or inflight:
            blocked = 0
            while pending and len(inflight) < concurrency and blocked < len(pending):
                index = pending[0]
                sem = sems.get(tasks[index]["vendor"])
                if sem is not None and not sem.acquire(blocking=False):
                    pending.rotate(-1)
                    blocked += 1
                    continue
                pending.popleft()
                future = pool.submit(run_one, index)
                inflight[future] = index
                blocked = 0
            if inflight:
                done, _ = wait(list(inflight), return_when=FIRST_COMPLETED)
                for future in done:
                    index = inflight.pop(future)
                    results[index] = future.result()
    return results


def run_ledger(case_paths: list[Path], router, recorder=None,
               vendors: list[str] | None = None, mode: str = "fields", *,
               repeat: int = 1, ablation: str = "none", tag: str | None = None,
               concurrency: int = 1, vendor_concurrency: dict[str, int] | None = None,
               existing: list[dict] | None = None, max_attempts: int = MAX_ATTEMPTS,
               retry_backoff: float = 0.5, max_tokens: int | None = None,
               cases_dir: str | Path | None = None, meta: dict | None = None,
               retry_errors: bool = False, rules_profile: str = DEFAULT_RULES_PROFILE,
               redact_input: bool = False, quiet: bool = False) -> tuple[list[dict], str | None]:
    """跑一批（案例 × 厂商 × 模式 × 重复 × 消融），返回 (合并后的全部条目, 输出目录)。

    兼容旧调用：`run_ledger(case_paths, router, recorder=None, vendors=None, mode="fields")`。
    * 默认 concurrency=1、repeat=1、ablation="none"、tag=None，旧行为不变；
    * 默认 rules_profile="rules-v1"（与原 RULES 逐字节相同）；rules-v2 只在规则末尾追加澄清；
    * 给了 recorder 时写 ledger.json / LEDGER.md，并把新条目追加进 entries.jsonl；
    * existing 给了就按 (case, vendor, mode, repeat, ablation) 跳过已存在项（含 error 条目）；
      未给且 recorder 指向已有目录时自动读取旧台账续跑；只有 retry_errors=True 时才会
      重新跑之前 error 的条目并覆盖旧失败条目。
    """
    rules_profile = normalize_rules_profile(rules_profile)
    if mode not in ("fields", "stages", "both"):
        raise ValueError(f"未知 mode：{mode}（可选：fields / stages / both）")
    if ablation not in ABLATIONS:
        raise ValueError(f"未知 ablation：{ablation}（可选：{', '.join(ABLATIONS)}）")
    repeat = max(1, int(repeat))
    concurrency = max(1, int(concurrency))
    vendors = list(vendors or default_vendors())
    modes = ["fields", "stages"] if mode == "both" else [mode]

    # 每个案例只加载一次、只跑一次真实门禁（actual 永远来自 gate.run）。
    case_payloads = []
    for case_dir in case_paths:
        case = load_case(case_dir)
        actual = actual_view(case)
        prompts = {}
        for m in modes:
            system, user = (build_stage_prompt(case, ablation, rules_profile, redact=redact_input)
                            if m == "stages"
                            else build_prompt(case, ablation, rules_profile, redact=redact_input))
            prompts[m] = {"system": system, "user": user,
                          "prompt_sha256": router_mod.prompt_sha256(system, user)}
        case_payloads.append({"case": case, "case_id": case["id"], "actual": actual,
                              "prompts": prompts})

    # 厂商级配置：max_tokens / timeout / temperature 都读 provider 配置（含默认回退）。
    budget = int(max_tokens) if max_tokens is not None else None
    vendor_conf: dict[str, dict] = {}
    for vendor in vendors:
        provider = router_mod.provider_of(vendor)  # 未配置就早点报错，别跑到一半才发现
        vendor_conf[vendor] = {
            "max_tokens": _budget_for(vendor, budget),
            "timeout": _timeout_for(router, vendor),
            "temperature": _temperature_for(vendor),
            "provider": provider,
        }
    limits = dict(default_vendor_concurrency() if vendor_concurrency is None else vendor_concurrency)
    limits = {str(k): max(1, int(v)) for k, v in limits.items() if v is not None}

    out_dir: Path | None = None
    if recorder is not None:
        out_dir = Path(recorder.run_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "llm").mkdir(exist_ok=True)
        if existing is None:
            existing = load_existing_entries(out_dir)
    existing_norm = [normalize_entry(e) for e in (existing or [])]
    ensure_consistent_profile(existing_norm, rules_profile)
    ensure_consistent_redact(existing_norm, redact_input)
    # 默认：已存在的 key 一律跳过（含失败条目，避免每次续跑重复烧失败条目）；
    # --retry-errors：失败条目不算完成，本次重试并覆盖。
    completed = {entry_key(e) for e in existing_norm
                 if (not e.get("error") or not retry_errors)}

    tasks: list[dict] = []
    skipped = 0
    for cp in case_payloads:
        for m in modes:
            prompt = cp["prompts"][m]
            for vendor in vendors:
                vc = vendor_conf[vendor]
                for rep in range(1, repeat + 1):
                    key = (cp["case_id"], vendor, m, rep, ablation)
                    if key in completed:
                        skipped += 1
                        continue
                    tasks.append({
                        "case": cp["case"], "case_id": cp["case_id"], "actual": cp["actual"],
                        "vendor": vendor, "mode": m, "repeat": rep, "ablation": ablation,
                        "rules_profile": rules_profile, "redact_input": bool(redact_input),
                        "tag": tag, "system": prompt["system"], "user": prompt["user"],
                        "prompt_sha256": prompt["prompt_sha256"],
                        "max_tokens": vc["max_tokens"], "timeout": vc["timeout"],
                        "temperature": vc["temperature"],
                    })

    entries_lock = threading.Lock()
    new_entries: list[dict] = []

    def on_entry(entry: dict) -> None:
        with entries_lock:
            new_entries.append(entry)
            if out_dir is not None:
                with (out_dir / "entries.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
                    fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")

    def worker(task: dict) -> dict:
        if not quiet:
            bits = [task["case_id"], task["vendor"]]
            if len(modes) > 1:
                bits.append(task["mode"])
            if repeat > 1:
                bits.append(f"r{task['repeat']}")
            if ablation != "none":
                bits.append(ablation)
            print("[ledger] " + " / ".join(bits), file=sys.stderr, flush=True)
        return _run_task(router, task, max_attempts=max_attempts,
                         retry_backoff=retry_backoff, run_dir=out_dir)

    if skipped:
        print(f"[ledger] 跳过已完成 {skipped} 个任务；本次待跑 {len(tasks)} 个",
              file=sys.stderr, flush=True)
    _run_tasks(tasks, worker, concurrency=concurrency, vendor_limits=limits,
               on_entry=on_entry)

    by_key = {entry_key(e): e for e in existing_norm}
    for entry in new_entries:
        by_key[entry_key(entry)] = entry
    merged = _sort_entries(list(by_key.values()))

    invocation = {
        "cases_dir": (str(cases_dir) if cases_dir is not None else "cases"),
        "case_ids": [cp["case_id"] for cp in case_payloads],
        "mode": mode, "modes": modes, "repeat": repeat, "ablation": ablation,
        "vendors": vendors, "tag": tag, "rules_profile": rules_profile,
        "redact_input": bool(redact_input),
        "concurrency": concurrency,
        "vendor_concurrency": limits, "attempts": max_attempts,
        "retry_backoff": retry_backoff, "retry_errors": retry_errors,
    }
    if max_tokens is not None:
        invocation["max_tokens_override"] = int(max_tokens)
    if meta:
        invocation.update(meta)
    invocation["rules_profile"] = rules_profile

    if out_dir is not None:
        write_ledger_outputs(out_dir, merged, invocation)
    return merged, (str(out_dir) if out_dir is not None else None)


# ---------------------------------------------------------------- 命令行

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="模型预测台账：先预测，再与门禁逐项比对（支持重复/并发/消融/续跑）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "评测示例：\n"
            "  python tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 3 \\\n"
            "      --concurrency 6 --vendor-concurrency kimi=2 --ablation none --tag eval \\\n"
            "      --run-dir runs/<ts>-eval\n"
            "  python tools/predict_ledger.py --cases-dir eval_cases --mode both --repeat 2 \\\n"
            "      --concurrency 6 --vendor-concurrency kimi=2 --ablation no-evidence --tag eval \\\n"
            "      --run-dir runs/<ts>-eval --cases case_a,case_b_clock,case_c_size,case_d_fit,\\\n"
            "      case_e_real_project,case_f_pin_conflict,case_g_real_hold,case_h_fw_can_mismatch,\\\n"
            "      case_i_board_change,case_j_real_rev2,case_k_real_rev2_declared,case_l_sample_point,\\\n"
            "      case_m_crystal_mismatch,case_n_crystal_two,case_o_no_old_board,case_p_clock_overclock,\\\n"
            "      case_q_sample_point_ok,case_r_pin_capability,case_s_size_exact,case_t_stale_source\n"
            "断点续跑：对同一 --run-dir 重跑同一条命令即可；已存在的\n"
            "(case, vendor, mode, repeat, ablation) 一律跳过（含 error 条目，避免反复烧失败条目）；\n"
            "要重试之前 error 的条目，加 --retry-errors。\n"
            "规则 profile：rules-v2 小样本复核请用独立 run 目录\n"
            "（如 --rules-profile rules-v2 --tag eval-rules2 --run-dir runs/<ts>-eval-rules2）；\n"
            "同一 run 目录不允许混用 rules-v1 与 rules-v2。\n"
        ))
    ap.add_argument("--run", default=str(REPO / "runs"),
                    help="记录根目录（未给 --run-dir 时自动建时间戳目录；默认 runs/）")
    ap.add_argument("--run-dir", default=None,
                    help="指定/续跑同一 run 目录；已存在则读取旧 ledger.json / entries.jsonl 续跑")
    ap.add_argument("--cases-dir", default=None, help="案例目录（默认 cases/；可指向 eval_cases/）")
    ap.add_argument("--cases", default=None, help="只跑这些案例 id，逗号分隔")
    ap.add_argument("--vendors", default=None,
                    help="厂商名，逗号分隔（默认所有已配置的已知厂商：deepseek,minimax,glm,kimi）")
    ap.add_argument("--mode", choices=("fields", "stages", "both"), default="fields",
                    help="fields=总判决+决定环节；stages=只给 8 个环节，总判决由工具合成；both=两模式都跑")
    ap.add_argument("--repeat", type=int, default=1, help="每案每家每模式重复次数（默认 1）")
    ap.add_argument("--concurrency", type=int, default=2, help="全局并发上限（默认 2）")
    ap.add_argument("--vendor-concurrency", default=None,
                    help="厂商级并发上限，如 kimi=2,minimax=3；未列出的厂商用全局并发；Kimi 默认 1")
    ap.add_argument("--ablation", choices=ABLATIONS, default="none",
                    help="none=完整证据；no-evidence=去掉 ELF 段表与引脚能力（消融；对哪些案例做由 --cases 指定）")
    ap.add_argument("--rules-profile", choices=RULES_PROFILES, default=DEFAULT_RULES_PROFILE,
                    help="规则 profile：rules-v1=原 RULES（默认，与旧版逐字节一致）；"
                         "rules-v2=只在末尾追加采样点容差与 verified 语义两条澄清")
    ap.add_argument("--redact-input", action="store_true",
                    help="去泄漏题面：去掉 case 的 title/description、constraints 的 note/provenance/"
                         "generated_* 与 gate 字段；默认关闭以保持 rules-v1 历史题面逐字节一致")
    ap.add_argument("--tag", default=None, help="写进 run 目录名 / 元数据 / 条目")
    ap.add_argument("--timeout", type=float, default=None,
                    help="全局默认单次超时秒数（默认 120；provider 配置的 timeout 优先，Kimi/MiniMax 默认 180）")
    ap.add_argument("--max-tokens", type=int, default=None,
                    help="覆盖所有厂商的单次 max_tokens（默认读 provider 配置或内置回退）")
    ap.add_argument("--attempts", type=int, default=MAX_ATTEMPTS,
                    help=f"每条最多尝试次数（默认 {MAX_ATTEMPTS} = 首次 + 2 次重试）")
    ap.add_argument("--retry-backoff", type=float, default=0.5,
                    help="429/5xx/超时重试的基础退避秒数（默认 0.5；空响应/解析失败立即重试）")
    ap.add_argument("--retry-errors", action="store_true",
                    help="续跑时重试之前 error 的条目（默认跳过所有已存在 key，包括失败条目）")
    ap.add_argument("--dry-run", action="store_true", help="只打印 prompt 规模与 SHA，不调模型")
    return ap


def _rel_repo_path(path: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(REPO.resolve())).replace("\\", "/")
    except (ValueError, OSError):
        return str(path)


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    cases_root = Path(args.cases_dir) if args.cases_dir else CASES
    if not cases_root.is_dir():
        print(f"案例目录不存在：{cases_root}", file=sys.stderr)
        return 2
    dirs = case_dirs(cases_root)
    if args.cases:
        wanted = {x.strip() for x in args.cases.split(",") if x.strip()}
        dirs = [d for d in dirs if d.name in wanted]
        missing = wanted - {d.name for d in dirs}
        if missing:
            print(f"没有这些案例：{', '.join(sorted(missing))}", file=sys.stderr)
            return 2
    if not dirs:
        print(f"案例目录里没有 case.json：{cases_root}", file=sys.stderr)
        return 2
    if args.repeat < 1:
        print("--repeat 必须 >= 1", file=sys.stderr)
        return 2
    if args.concurrency < 1:
        print("--concurrency 必须 >= 1", file=sys.stderr)
        return 2
    if args.attempts < 1:
        print("--attempts 必须 >= 1", file=sys.stderr)
        return 2
    modes = ["fields", "stages"] if args.mode == "both" else [args.mode]
    rules_profile = normalize_rules_profile(args.rules_profile)

    if args.dry_run:
        for case_dir in dirs:
            case = load_case(case_dir)
            for m in modes:
                system, user = (build_stage_prompt(case, args.ablation, rules_profile,
                                                   redact=args.redact_input)
                                if m == "stages"
                                else build_prompt(case, args.ablation, rules_profile,
                                                  redact=args.redact_input))
                if len(modes) == 1 and args.ablation == "none":
                    print(f"{case_dir.name:<32} system={len(system)} chars user={len(user)} chars "
                          f"profile={rules_profile} redact={args.redact_input}")
                else:
                    digest = router_mod.prompt_sha256(system, user)
                    print(f"{case_dir.name:<32} mode={m:<6} ablation={args.ablation:<11} "
                          f"system={len(system)} chars user={len(user)} chars "
                          f"sha256={digest[:12]} profile={rules_profile} redact={args.redact_input}")
        return 0

    try:
        vendor_limits = parse_vendor_concurrency(args.vendor_concurrency,
                                                 default=default_vendor_concurrency())
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.vendors:
        vendors = [x.strip() for x in args.vendors.split(",") if x.strip()]
    else:
        vendors = default_cli_vendors()
    if not vendors:
        print("没有可用厂商：先在 ~/.dsh/providers.local.json 配置，或显式 --vendors", file=sys.stderr)
        return 2
    try:
        for vendor in vendors:
            router_mod.provider_of(vendor)  # 未配置就早点报错
    except router_mod.LlmError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    single = args.mode in ("fields", "stages") and args.repeat == 1 and args.ablation == "none"
    if single:
        label = "predict-ledger-stages" if args.mode == "stages" else "predict-ledger"
    else:
        tag = (args.tag or "").strip()
        label = tag if tag.startswith("eval") else (f"eval-{tag}" if tag else "eval")

    cases_rel = _rel_repo_path(cases_root)
    invocation_meta = {
        "label": label,
        "tag": args.tag,
        "cases_dir": cases_rel,
        "case_ids": [d.name for d in dirs],
        "mode": args.mode,
        "modes": modes,
        "repeat": args.repeat,
        "ablation": args.ablation,
        "vendors": vendors,
        "rules_profile": rules_profile,
        "redact_input": bool(args.redact_input),
        "concurrency": args.concurrency,
        "vendor_concurrency": vendor_limits,
        "attempts": args.attempts,
        "retry_backoff": args.retry_backoff,
        "retry_errors": args.retry_errors,
        "argv": [sys.argv[0]] + list(argv if argv is not None else sys.argv[1:]),
    }
    if args.timeout is not None:
        invocation_meta["timeout"] = args.timeout
    if args.max_tokens is not None:
        invocation_meta["max_tokens"] = args.max_tokens

    if args.run_dir:
        try:
            ensure_consistent_profile(load_existing_entries(Path(args.run_dir)), rules_profile)
            ensure_consistent_redact(load_existing_entries(Path(args.run_dir)), args.redact_input)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    if args.run_dir:
        recorder = router_mod.RunRecorder.open(Path(args.run_dir), label=label, extra=invocation_meta)
    else:
        recorder = router_mod.RunRecorder.create(Path(args.run), label=label, extra=invocation_meta)
    router = router_mod.ModelRouter(
        recorder=recorder,
        timeout=args.timeout if args.timeout is not None else router_mod.DEFAULT_TIMEOUT)

    existing = load_existing_entries(recorder.run_dir)
    print(f"[ledger] 运行目录：{recorder.run_dir}", file=sys.stderr)
    if existing:
        done = sum(1 for e in existing if not e.get("error"))
        errors = len(existing) - done
        policy = "失败条目将重试" if args.retry_errors else "失败条目默认跳过（--retry-errors 可重试）"
        print(f"[ledger] 续跑：已有 {len(existing)} 条（成功 {done} 条，失败 {errors} 条；{policy}）",
              file=sys.stderr)

    try:
        entries, out_dir = run_ledger(
            dirs, router, recorder, vendors, args.mode,
            repeat=args.repeat, ablation=args.ablation, tag=args.tag,
            concurrency=args.concurrency, vendor_concurrency=vendor_limits,
            existing=existing, max_attempts=args.attempts, retry_backoff=args.retry_backoff,
            max_tokens=args.max_tokens, cases_dir=cases_rel, meta=invocation_meta,
               retry_errors=args.retry_errors, rules_profile=rules_profile,
               redact_input=args.redact_input, quiet=False)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    meta = build_meta(entries, invocation_meta)
    print(render_ledger(entries, meta))
    print(f"记录目录：{out_dir}")
    failed = [e for e in entries if e.get("error")]
    return 0 if len(failed) < len(entries) else 2


if __name__ == "__main__":
    sys.exit(main())
