#!/usr/bin/env python3
"""eval_cases —— 生成并校验模型评测集 40：20 个门禁案例薄封装 + 20 个受控变体。

为什么需要它：门禁案例 A–T 只有 20 个，判决形状有限；模型评测要回答「同一道题多问
几次稳不稳」「错在哪类环节」「PENDING 是否比 FAIL 更容易错」，就需要更多**单变量**
样本。本工具不手写答案：每个案例的 ground truth 都由真实 `gate.run` 跑出来，写入
`eval_cases/<id>/case.json` 的 `expect`；脚本里只保留「变体设计意图」做断言，gate
行为漂移时非零退出。

口径（与 PLAN §19.3 / §20.5 对齐）：
  * 评测集固定 40 = 20 个门禁案例 A–T 的薄封装 + 20 个受控变体；
    U–AD 不进本轮评测集（虽然它们在 cases/ 里）。
  * 变体一律从 A–T 派生，每个只改 1 个主要变量；id 用描述性小写 `var_*`。
  * 总分布必须 PASS 10 / FAIL 20 / PENDING 10（A–T 现有 5/11/4，变体 5/9/6）；
    PASS / FAIL / PENDING 各 ≥ 10，且达到固定目标；不达标非零退出。
  * 门禁封装目录名与 cases/ 下 id 完全相同；`eval_cases/` 下 40 个目录可直接作为
    `tools/predict_ledger.py --cases-dir eval_cases` 的输入。

产物：
    eval_cases/<id>/case.json        含 title/description/constraints/old/new/elf/
                                     device/expect，以及 eval 元数据（kind=gate|variant）
    eval_cases/<id>/constraints.json 变体的受控改动副本（门禁封装不复制，直接引用 cases/）
    eval_cases/<id>/old_device.json  仅当变体改了旧板事实时存在
    eval_cases/<id>/new_board.json   仅当变体改了/新增了新板事实时存在
    eval_cases/MANIFEST.md           40 行表 + 分布统计 + 环节覆盖缺口 + 偏差说明

用法：
    python tools/eval_cases.py            # 幂等生成（只写有变化的文件）
    python tools/eval_cases.py --check    # 重跑真实门禁并逐文件核对，不写文件；不通过非零退出
    python tools/eval_cases.py --force    # 清空 eval_cases/ 后重建
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gate as gate_mod

REPO = Path(__file__).resolve().parent.parent
CASES = REPO / "cases"
EVAL_DIR = REPO / "eval_cases"
DEFAULT_DEVICE = REPO / "devices" / "stm32f407vgt6.json"

PASS, FAIL, PENDING = gate_mod.PASS, gate_mod.FAIL, gate_mod.PENDING

#: 固定 20 个门禁案例（A–T）；U–AD 不进本轮评测集，不要把这里改成 glob cases/。
GATE_CASE_IDS = (
    "case_a",
    "case_b_clock",
    "case_c_size",
    "case_d_fit",
    "case_e_real_project",
    "case_f_pin_conflict",
    "case_g_real_hold",
    "case_h_fw_can_mismatch",
    "case_i_board_change",
    "case_j_real_rev2",
    "case_k_real_rev2_declared",
    "case_l_sample_point",
    "case_m_crystal_mismatch",
    "case_n_crystal_two",
    "case_o_no_old_board",
    "case_p_clock_overclock",
    "case_q_sample_point_ok",
    "case_r_pin_capability",
    "case_s_size_exact",
    "case_t_stale_source",
)

#: 八个环节（顺序与 gate.py / predict_ledger.py 一致）。
STAGES = (
    "型号一致性",
    "旧板事实来源",
    "板载晶振",
    "旧板→新板变化",
    "引脚占用与复用",
    "固件适配性",
    "时钟与 CAN 位时序",
    "固件体积",
)

#: 固定目标分布（PLAN §19.3 / §20.5）：总 40，PASS 10 / FAIL 20 / PENDING 10。
TARGET_TOTAL = 40
TARGET_GATE = 20
TARGET_VARIANT = 20
TARGET_VERDICTS = {PASS: 10, FAIL: 20, PENDING: 10}
TARGET_VARIANT_VERDICTS = {PASS: 5, FAIL: 9, PENDING: 6}
#: PLAN §19.3 还要求「八个环节每个至少 5 次 FAIL 与 5 次 PENDING」；本轮口径固定
#: A–T + 20 变体，达不到的项在 MANIFEST 里如实列出缺口，不做凑数变体。
STAGE_TARGET = 5


# ---------------------------------------------------------------- 小工具

def _dump_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def _rel(target: Path, start_dir: Path) -> str:
    """从 start_dir 指向 target 的相对路径（POSIX 斜杠）；跨盘符时退回绝对路径。"""
    target = Path(target).resolve()
    start_dir = Path(start_dir).resolve()
    try:
        rel = os.path.relpath(target, start_dir)
    except ValueError:  # Windows 跨盘符（仅 --root 指到仓库外时发生）
        return target.as_posix()
    return Path(rel).as_posix()


def _write_if_changed(path: Path, content: str) -> bool:
    """内容相同则不碰文件（幂等；保留 mtime）。"""
    data = content.encode("utf-8")
    if path.is_file() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return True


def _load_source(case_id: str) -> dict:
    """读取 cases/<case_id> 的原始输入（供封装/变体派生用）。"""
    case_dir = CASES / case_id
    spec_path = case_dir / "case.json"
    if not spec_path.is_file():
        raise SystemExit(f"缺少门禁案例：{spec_path}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))

    def resolve(key):
        rel = spec.get(key)
        return (case_dir / rel).resolve() if rel else None

    cpath = resolve("constraints")
    if cpath is None or not cpath.is_file():
        raise SystemExit(f"案例 {case_id} 的 constraints 不存在：{cpath}")
    old_path, new_path = resolve("old"), resolve("new")
    elf_path, device_path = resolve("elf"), resolve("device")
    return {
        "id": case_id,
        "dir": case_dir,
        "spec": spec,
        "constraints_path": cpath,
        "constraints": json.loads(cpath.read_text(encoding="utf-8")),
        "old_path": old_path,
        "old": json.loads(old_path.read_text(encoding="utf-8"))
        if old_path and old_path.is_file() else None,
        "new_path": new_path,
        "new": json.loads(new_path.read_text(encoding="utf-8"))
        if new_path and new_path.is_file() else None,
        "elf_path": elf_path,
        "device_path": device_path or DEFAULT_DEVICE,
    }


def _provenance_kind(data: dict | None) -> str:
    return str(((data or {}).get("_provenance") or {}).get("kind") or "unknown")


# ---------------------------------------------------------------- 变体构造
#
# 每个变体 = 源案例 + 一个 apply 函数（只动一个主要变量）+ 设计意图 intent。
# apply 收到一个可变草稿 b：
#   b["constraints"] / b["old"] / b["new"] / b["elf_path"]
#   b["local_old"] / b["local_new"] / b["drop_elf"]
# 只有确实改动了旧板/新板事实时才置 local_old / local_new（文件复制到变体目录）；
# 否则 case.json 用相对路径指回原案例/工程文件，变体目录保持最小。

def _set_b_ram_exact(b):
    b["constraints"]["memory_budget"]["ram_bytes"]["capacity"] = 3072


def _set_b_flash_plus_one(b):
    b["constraints"]["memory_budget"]["flash_bytes"]["capacity"] = 449


def _set_q_sample_88(b):
    b["constraints"]["clock_requirements"]["can_bit_timing"]["sample_point_pct"] = 88.0


def _set_g_sample_57_5(b):
    b["constraints"]["clock_requirements"]["can_bit_timing"]["sample_point_pct"] = 57.5


def _add_k_previous_pin(b):
    for item in b["constraints"]["pins_mapping"]:
        item["previous_pin"] = item["target_pin"]


def _set_b_model_unverified(b):
    b["constraints"]["target_mcu_model"]["verified"] = False


def _clear_b_hse(b):
    b["constraints"]["clock_requirements"]["hse_hz"] = None


def _clear_b_pins_mapping(b):
    b["constraints"]["pins_mapping"] = []


def _drop_g_elf(b):
    b["drop_elf"] = True


def _clear_g_crystal(b):
    b["old"]["crystals"] = []
    (b["old"].get("mcu") or {}).pop("hse_hz", None)
    b["local_old"] = True


def _add_g_new_board(b):
    """给 G 加一份合成新板事实：引脚表取自 G 约束的 board_pins，网络未改。

    旧板事实（G old_device）没有 board_pins，所以变化判据只能 PENDING。
    """
    pins = [{"name": p["name"], "net": p.get("net") or ""}
            for p in (b["constraints"].get("board_pins") or [])]
    # 案例 G 的旧板事实现在带完整 board_pins；这个变体要验证的正是
    # 「旧板缺完整引脚表 → 变化判据 PENDING」，所以本地复制一份并删掉引脚表。
    b["old"].pop("board_pins", None)
    b["local_old"] = True
    b["new"] = {
        "_comment": "合成新板事实：引脚表取自案例 G 约束的 board_pins，网络未改；不是真实改版工程。",
        "_provenance": {
            "kind": "synthetic",
            "generated_by": "tools/eval_cases.py",
            "note": "由 G 约束的 board_pins 合成；旧板事实（G old_device）没有 board_pins，"
                    "无法做网表 diff，用于验证「旧板缺少完整引脚表 → 变化 PENDING」。",
        },
        # 新板语义下主控与晶振也以新板为准；这个变体只改「旧板缺引脚表」，
        # 所以把 G 的主控/晶振原样带过来，避免额外引入「新板缺主控/晶振」的 PENDING。
        "mcu": copy.deepcopy(b["old"].get("mcu") or {}),
        "crystals": copy.deepcopy(b["old"].get("crystals") or []),
        "board_pins": pins,
    }
    b["local_new"] = True
    b["constraints"]["new_source"] = {
        "kind": "synthetic",
        "note": "引用本变体的合成新板事实（合成件；网络未改）。",
    }


def _set_b_flash_447(b):
    b["constraints"]["memory_budget"]["flash_bytes"]["capacity"] = 447


def _set_b_ram_2048(b):
    b["constraints"]["memory_budget"]["ram_bytes"]["capacity"] = 2048


def _set_b_apb1_div2(b):
    b["constraints"]["clock_requirements"]["apb1_prescaler"] = 2


def _set_b_pll_hsi(b):
    b["constraints"]["clock_requirements"]["pll"]["source"] = "HSI"


def _set_q_sample_75(b):
    b["constraints"]["clock_requirements"]["can_bit_timing"]["sample_point_pct"] = 75.0


def _dup_f_pin(b):
    for item in b["constraints"]["pins_mapping"]:
        if item.get("signal") == "CAN1_RX":
            item["target_pin"] = "PD1"


def _k_only_one_declared(b):
    b["constraints"]["pins_mapping"] = [
        item for item in b["constraints"]["pins_mapping"]
        if item.get("signal") == "CAN1_TX"
    ]


def _k_wrong_board_net(b):
    for item in b["constraints"]["pins_mapping"]:
        if item.get("signal") == "CAN1_TX":
            item["board_net"] = "CAN_1_TX"


def _set_g_hse_8mhz(b):
    ck = b["constraints"]["clock_requirements"]
    ck["hse_hz"] = 8000000
    ck["pll"]["m"] = 8


#: 20 个受控变体。顺序：PASS 5 → PENDING 6 → FAIL 9（与 MANIFEST 分组一致）。
VARIANTS = (
    # ------------------------------------------------------------ PASS（5）
    {
        "id": "var_b_ram_capacity_exact",
        "source": "case_b_clock",
        "title": "变体 B-1：RAM 容量预算恰好等于实占（3072 B）",
        "description": "在案例 B 的迁移方案上，只把 memory_budget.ram_bytes.capacity 设为 3072 字节"
                       "（该 ELF 的实测 RAM 占用为 3072 字节）；其余约束、旧板事实、固件与 ELF 均与 B 相同。"
                       "请按门禁规则判断总判决与各环节。",
        "change": "memory_budget.ram_bytes.capacity: null → 3072（= ELF 实占 RAM 3072 B）",
        "notes": "正例/等号边界：RAM 实占 3072 = 容量 3072，不超即过；同时验证 fw_size 对 "
                 "ram_bytes.capacity 的覆盖分支。期望 PASS（全部环节 PASS）。",
        "apply": _set_b_ram_exact,
        "intent": {"verdict": PASS, "stages": {}},
    },
    {
        "id": "var_b_flash_capacity_plus_one",
        "source": "case_b_clock",
        "title": "变体 B-2：Flash 容量只比已用多 1 字节（449 B）",
        "description": "在案例 B 的迁移方案上，只把 memory_budget.flash_bytes.capacity 设为 449 字节"
                       "（该 ELF 的 Flash 已用为 448 字节，余量 1 字节）；其余输入与 B 相同。"
                       "请按门禁规则判断总判决与各环节。",
        "change": "memory_budget.flash_bytes.capacity: 1048576 → 449（= 已用 448 + 1）",
        "notes": "正例/正边界：余量仅 1 字节仍 PASS，与门禁案例 S（容量=448，余量 0）构成"
                 "「等号 / 余 1」两个正边界。期望 PASS。",
        "apply": _set_b_flash_plus_one,
        "intent": {"verdict": PASS, "stages": {}},
    },
    {
        "id": "var_q_sample_target_88",
        "source": "case_q_sample_point_ok",
        "title": "变体 Q-1：采样点目标收到 88.0%（贴近容差上沿）",
        "description": "在案例 Q 的方案上，只把 clock_requirements.can_bit_timing.sample_point_pct "
                       "从 87.5 改为 88.0；固件仍是 Q 的 fw.ioc（CAN1 BS1=5TQ、BS2=1TQ，采样点 85.71%），"
                       "其余输入不变。请按门禁规则判断总判决与各环节。",
        "change": "clock_requirements.can_bit_timing.sample_point_pct: 87.5 → 88.0",
        "notes": "正例/容差内近边界：固件 85.71% 与目标 88.0% 差 2.29 个百分点，仍在 2.5 容差内 "
                 "→ 固件适配性 PASS。期望 PASS。",
        "apply": _set_q_sample_88,
        "intent": {"verdict": PASS, "stages": {}},
    },
    {
        "id": "var_g_sample_target_57_5",
        "source": "case_g_real_hold",
        "title": "变体 G-1：给真实固件加采样点目标 57.5%",
        "description": "在案例 G 的约束上新增 clock_requirements.can_bit_timing.sample_point_pct=57.5"
                       "（G 原先未设采样点目标）；固件仍是 G 的 1.ioc（CAN1 BS1=3TQ、BS2=3TQ，"
                       "采样点 57.14%），其余输入不变。请按门禁规则判断总判决与各环节。",
        "change": "clock_requirements.can_bit_timing.sample_point_pct: null → 57.5（G 固件 1.ioc 实际 57.14%）",
        "notes": "正例/容差内：目标贴近真实固件 57.14%，差 0.36 个百分点 → 固件适配性 PASS；"
                 "验证「约束设了目标且固件在容差内」分支。PLAN 建议写「G 加目标 85.0（固件 85.71）」——"
                 "85.71% 是 Q 的 fw.ioc，G 的真实 1.ioc 是 57.14%，故按 57.5 构造；"
                 "85.71% 的边界正例由门禁 Q 与 var_q_sample_target_88 覆盖。期望 PASS。",
        "apply": _set_g_sample_57_5,
        "intent": {"verdict": PASS, "stages": {}},
    },
    {
        "id": "var_k_previous_pin",
        "source": "case_k_real_rev2_declared",
        "title": "变体 K-1：4 条声明补 previous_pin（引脚未动、网络对调）",
        "description": "在案例 K 的约束上，给 4 条 pins_mapping 各补 previous_pin 字段"
                       "（分别等于各自 target_pin：PD1/PD0/PB12/PB6）；新旧板事实与固件不变。"
                       "请按门禁规则判断总判决与各环节。",
        "change": "pins_mapping 4 条声明各补 previous_pin=target_pin（PD1/PD0/PB12/PB6）",
        "notes": "正例：K 的 4 处变化是「引脚不变、网络对调」（net_swap），previous_pin 与 target_pin "
                 "相同；验证 check_board_change 对 previous_pin 的声明识别。期望 PASS（仍 4/4 已声明）。",
        "apply": _add_k_previous_pin,
        "intent": {"verdict": PASS, "stages": {}},
    },
    # ------------------------------------------------------------ PENDING（6）
    {
        "id": "var_b_model_unverified",
        "source": "case_b_clock",
        "title": "变体 B-3：型号一致但未按手册核实",
        "description": "在案例 B 的迁移方案上，只把 target_mcu_model.verified 从 true 改为 false；"
                       "其余输入与 B 相同。请按门禁规则判断总判决与各环节。",
        "change": "target_mcu_model.verified: true → false",
        "notes": "PENDING 精确归属：型号一致但未核实 → 仅「型号一致性」PENDING；"
                 "引脚/固件/时钟/体积/晶振/来源仍 PASS。期望 PENDING。",
        "apply": _set_b_model_unverified,
        "intent": {"verdict": PENDING, "stages": {"型号一致性": PENDING}},
    },
    {
        "id": "var_b_no_hse",
        "source": "case_b_clock",
        "title": "变体 B-4：约束没写 HSE（只缺 hse_hz）",
        "description": "在案例 B 的迁移方案上，只把 clock_requirements.hse_hz 置空（null）；"
                       "板载晶振事实与固件仍按 8MHz HSE，其余输入不变。请按门禁规则判断总判决与各环节。",
        "change": "clock_requirements.hse_hz: 8000000 → null",
        "notes": "PENDING 精确归属：约束没声明 HSE → 板载晶振 PENDING；时钟树缺 HSE 输入 → "
                 "时钟与 CAN 位时序 PENDING；固件适配性仍 PASS（B 的 main.c 未定义 HSE_VALUE，"
                 "HSE 对跳过，PLL/分频仍逐项一致）。期望 PENDING。",
        "apply": _clear_b_hse,
        "intent": {"verdict": PENDING,
                   "stages": {"板载晶振": PENDING, "时钟与 CAN 位时序": PENDING}},
    },
    {
        "id": "var_b_no_pins_mapping",
        "source": "case_b_clock",
        "title": "变体 B-5：约束去掉 pins_mapping",
        "description": "在案例 B 的迁移方案上，只把 pins_mapping 清空（[]）；固件文件与其余输入不变。"
                       "请按门禁规则判断总判决与各环节。",
        "change": "pins_mapping: 4 条 → []",
        "notes": "PENDING 精确归属：引脚判据「未声明引脚映射」PENDING；固件虽可解析，但约束没有映射"
                 "可对照 → 固件适配性 PENDING；型号/来源/晶振/时钟/体积仍 PASS。期望 PENDING。",
        "apply": _clear_b_pins_mapping,
        "intent": {"verdict": PENDING,
                   "stages": {"引脚占用与复用": PENDING, "固件适配性": PENDING}},
    },
    {
        "id": "var_g_no_elf",
        "source": "case_g_real_hold",
        "title": "变体 G-2：不提供 ELF（只缺体积输入）",
        "description": "在案例 G 的方案上，只去掉 elf 引用（不提供编译产物 ELF）；约束、旧板事实、"
                       "固件与器件不变。请按门禁规则判断总判决与各环节。",
        "change": "case.json 的 elf: ../../hardware/epoch20/firmware/epoch_main.elf → null",
        "notes": "PENDING 精确归属：没有可测量的 ELF → 仅固件体积 PENDING；其余 6 项按 G 全 PASS。"
                 "期望 PENDING。",
        "apply": _drop_g_elf,
        "intent": {"verdict": PENDING, "stages": {"固件体积": PENDING}},
    },
    {
        "id": "var_g_no_crystal_record",
        "source": "case_g_real_hold",
        "title": "变体 G-3：板级事实没有晶振记录（crystals 清空、无 mcu.hse_hz）",
        "description": "在案例 G 的旧板事实上，只去掉 crystals 记录（该旧板事实本来也没有 mcu.hse_hz）；"
                       "约束仍声明 HSE=25MHz，固件与 ELF 不变。请按门禁规则判断总判决与各环节。",
        "change": "old_device.crystals: [X1=25MHz] → []（且无 mcu.hse_hz）",
        "notes": "PENDING 精确归属：board_hse 找不到任何 MHz 级晶振记录 → 板载晶振 PENDING；"
                 "约束与固件仍按 25MHz 一致 → 固件/时钟 PASS。与 var_b_no_hse（约束没写 HSE）区分。"
                 "期望 PENDING。",
        "apply": _clear_g_crystal,
        "intent": {"verdict": PENDING, "stages": {"板载晶振": PENDING}},
    },
    {
        "id": "var_g_new_board_old_pins_missing",
        "source": "case_g_real_hold",
        "title": "变体 G-4：给了合成新板事实，但旧板事实没有完整引脚表",
        "description": "在案例 G 的方案上增加一份合成新板事实（board_pins 取自 G 约束里的 6 个引脚，"
                       "网络未改；new_source.kind=synthetic）；旧板事实仍是 G 的导出"
                       "（不含 board_pins 完整引脚表）。请按门禁规则判断总判决与各环节。",
        "change": "新增 new_board（synthetic，引脚表取自 G 约束 board_pins）与 constraints.new_source；"
                  "旧板 old_device 无 board_pins",
        "notes": "PENDING 分支：原建议「E/F 派生新板未声明变化 → 变化 FAIL」实测不成立——E/F/G 的 "
                 "old_device.board_pins 为空，check_board_change 走「旧板缺少完整引脚表」→ "
                 "旧板→新板变化 PENDING。故归入 PENDING 组，覆盖该分支（A–T 中变化 PENDING 为 0）；"
                 "此时引脚判据以新板板级事实（6 脚）为准仍 PASS。期望 PENDING（仅变化环节 PENDING）。",
        "apply": _add_g_new_board,
        "intent": {"verdict": PENDING, "stages": {"旧板→新板变化": PENDING}},
    },
    # ------------------------------------------------------------ FAIL（9）
    {
        "id": "var_b_flash_over_one",
        "source": "case_b_clock",
        "title": "变体 B-6：Flash 容量比已用少 1 字节（447 B）",
        "description": "在案例 B 的迁移方案上，只把 memory_budget.flash_bytes.capacity 设为 447 字节"
                       "（该 ELF 的 Flash 已用为 448 字节）；其余输入与 B 相同。"
                       "请按门禁规则判断总判决与各环节。",
        "change": "memory_budget.flash_bytes.capacity: 1048576 → 447（= 已用 448 − 1，超 1 字节）",
        "notes": "负例/负边界：只超 1 字节也 FAIL；其余 6 个环节全 PASS，决定环节唯一 = 固件体积。"
                 "与门禁 S（容量=448，等号 PASS）成对。期望 FAIL（仅固件体积 FAIL）。",
        "apply": _set_b_flash_447,
        "intent": {"verdict": FAIL, "stages": {"固件体积": FAIL}},
    },
    {
        "id": "var_b_ram_over",
        "source": "case_b_clock",
        "title": "变体 B-7：RAM 预算超限（2048 B < 实占 3072 B）",
        "description": "在案例 B 的迁移方案上，只把 memory_budget.ram_bytes.capacity 设为 2048 字节"
                       "（该 ELF 的实测 RAM 占用为 3072 字节）；Flash 容量与其余输入不变。"
                       "请按门禁规则判断总判决与各环节。",
        "change": "memory_budget.ram_bytes.capacity: null → 2048（实占 RAM 3072 B）",
        "notes": "负例/RAM 分支：Flash 未超（1MB 容量），仅 RAM 预算 2048 < 实占 3072 → 固件体积 FAIL；"
                 "验证 fw_size 对 ram_bytes.capacity 的覆盖。期望 FAIL（仅固件体积 FAIL）。",
        "apply": _set_b_ram_2048,
        "intent": {"verdict": FAIL, "stages": {"固件体积": FAIL}},
    },
    {
        "id": "var_b_apb1_div2",
        "source": "case_b_clock",
        "title": "变体 B-8：APB1 分频改成 /2（PCLK1 84MHz 越界）",
        "description": "在案例 B 的迁移方案上，只把 clock_requirements.apb1_prescaler 从 4 改为 2；"
                       "固件仍是 B 的 main.c（APB1 /4），板级事实与 ELF 不变。"
                       "请按门禁规则判断总判决与各环节。",
        "change": "clock_requirements.apb1_prescaler: 4 → 2",
        "notes": "时钟越界 + 固件不一致：PCLK1 = 168/2 = 84MHz，超 42MHz 上限（CAN 时钟上限 42MHz "
                 "也超）→ 时钟与 CAN 位时序 FAIL；固件仍 /4 → 固件适配性 FAIL；其余 PASS。"
                 "期望 FAIL（时钟+固件）。",
        "apply": _set_b_apb1_div2,
        "intent": {"verdict": FAIL,
                   "stages": {"固件适配性": FAIL, "时钟与 CAN 位时序": FAIL}},
    },
    {
        "id": "var_b_pll_source_hsi",
        "source": "case_b_clock",
        "title": "变体 B-9：PLL 时钟源切到 HSI（参数仍按 8MHz HSE 写）",
        "description": "在案例 B 的约束上，只把 clock_requirements.pll.source 从 HSE 改为 HSI"
                       "（HSI=16MHz），M/N/P/Q 与分频不变；固件仍是 B 的 main.c，"
                       "板级事实与 ELF 不变。请按门禁规则判断总判决与各环节。",
        "change": "clock_requirements.pll.source: HSE → HSI（其余 PLL/分频参数不变）",
        "notes": "时钟 FAIL、固件 PASS 的隔离形状：HSI=16MHz 经 M=8 得 VCO 输入 2MHz，N=336 → "
                 "VCO 输出 672MHz、SYSCLK 336MHz，超 VCO/SYSCLK/PCLK/CAN 上限 → 时钟 FAIL；"
                 "板载 8MHz 晶振与约束 hse_hz=8MHz 仍一致 → 晶振 PASS；固件 main.c 的 M/N/P/Q 与"
                 "分频仍与约束逐项相等（无 HSE_VALUE 定义，HSE 对跳过）→ 固件 PASS。"
                 "期望 FAIL（仅时钟）。",
        "apply": _set_b_pll_hsi,
        "intent": {"verdict": FAIL, "stages": {"时钟与 CAN 位时序": FAIL}},
    },
    {
        "id": "var_q_sample_target_75",
        "source": "case_q_sample_point_ok",
        "title": "变体 Q-2：采样点目标收到 75.0%（固件 85.71% 出容差）",
        "description": "在案例 Q 的方案上，只把 clock_requirements.can_bit_timing.sample_point_pct "
                       "从 87.5 改为 75.0；固件仍是 Q 的 fw.ioc（CAN1 采样点 85.71%），其余输入不变。"
                       "请按门禁规则判断总判决与各环节。",
        "change": "clock_requirements.can_bit_timing.sample_point_pct: 87.5 → 75.0",
        "notes": "固件 FAIL、时钟 PASS：固件采样点 85.71% 偏离目标 75.0% 达 10.71 个百分点（>2.5）→ "
                 "固件适配性 FAIL；时钟侧 1Mbps 可达且采样点候选仍在 87.5% 容差内 → 时钟 PASS。"
                 "原建议用 B 构造，但 B 的 main.c 不声明 CAN 配置，_compare_can 只提示不比对"
                 "（实测 B+目标75 → PASS），故改用 Q 的真实 fw.ioc；与门禁 L（57.14% 低于 87.5%）"
                 "方向互补。期望 FAIL（仅固件适配性）。",
        "apply": _set_q_sample_75,
        "intent": {"verdict": FAIL, "stages": {"固件适配性": FAIL}},
    },
    {
        "id": "var_f_pin_duplicate",
        "source": "case_f_pin_conflict",
        "title": "变体 F-1：把 CAN1_RX 也挪到 PD1（与 CAN1_TX 同脚）",
        "description": "在案例 F 的约束上，只把 CAN1_RX 的 target_pin 从 PB8 改成 PD1"
                       "（CAN1_TX 已声明在 PD1）；其余输入与 F 相同。请按门禁规则判断总判决与各环节。",
        "change": "pins_mapping 中 CAN1_RX.target_pin: PB8 → PD1（与 CAN1_TX 同脚）",
        "notes": "引脚冲突换脚/重复分配：check_pins 报「PD1 同时分配给 CAN1_TX 与 CAN1_RX」→ 引脚 FAIL；"
                 "固件里 CAN1_RX 仍在 PD0（且 PD1 被配成 CAN1_TX）→ 固件适配性 FAIL；F 原有的 CAN "
                 "波特率不一致（固件 1Mbps vs 约束 500k）也仍在。补 check_pins 的「同一脚分给两个信号」"
                 "分支（门禁 F 覆盖占用网络、R 覆盖能力不支持）。期望 FAIL（型号 PENDING、引脚 FAIL、"
                 "固件 FAIL、体积 PENDING）。",
        "apply": _dup_f_pin,
        "intent": {"verdict": FAIL,
                   "stages": {"型号一致性": PENDING, "引脚占用与复用": FAIL,
                              "固件适配性": FAIL, "固件体积": PENDING}},
    },
    {
        "id": "var_k_only_one_declared",
        "source": "case_k_real_rev2_declared",
        "title": "变体 K-2：4 处变化只声明了 1 处",
        "description": "在案例 K 的约束上，只保留 pins_mapping 里 CAN1_TX（PD1）这一条声明，"
                       "去掉 CAN1_RX/PB12/PB6 三条；新旧板事实与固件不变。"
                       "请按门禁规则判断总判决与各环节。",
        "change": "pins_mapping: 4 条 → 仅保留 CAN1_TX（PD1）1 条",
        "notes": "迁移语义中间态：PD1 已声明，但 PD0/PB12/PB6 三处网络变化未声明 → 旧板→新板变化 FAIL；"
                 "引脚判据只看已声明条目（PD1 与 rev2 新板一致）→ PASS；固件仍在 PD1/PD0/PB12/PB6 → "
                 "固件 PASS。与门禁 J（0/4）、K（4/4）构成 0/4、1/4、4/4。期望 FAIL（仅变化）。",
        "apply": _k_only_one_declared,
        "intent": {"verdict": FAIL, "stages": {"旧板→新板变化": FAIL}},
    },
    {
        "id": "var_k_wrong_board_net",
        "source": "case_k_real_rev2_declared",
        "title": "变体 K-3：声明了变化但 CAN1_TX 的网络名写回旧值",
        "description": "在案例 K 的约束上，只把 CAN1_TX 的 board_net 从 CAN_2_TX 改回 CAN_1_TX"
                       "（rev1 旧网络名）；其余 3 条声明、新旧板事实与固件不变。"
                       "请按门禁规则判断总判决与各环节。",
        "change": "pins_mapping 中 CAN1_TX.board_net: CAN_2_TX → CAN_1_TX（旧网络名）",
        "notes": "声明网络写错：rev2 新板 PD1 实接 CAN_2_TX，约束要求 CAN_1_TX → 变化 FAIL"
                 "（PD1 新板接 CAN_2_TX，约束要求 CAN_1_TX）+ 引脚 FAIL（PD1 在板级事实接 CAN_2_TX，"
                 "本次要接 CAN1_TX 期望 CAN_1_TX）；固件仍在 PD1 → 固件 PASS。"
                 "期望 FAIL（变化+引脚）。",
        "apply": _k_wrong_board_net,
        "intent": {"verdict": FAIL,
                   "stages": {"旧板→新板变化": FAIL, "引脚占用与复用": FAIL}},
    },
    {
        "id": "var_g_hse_8mhz",
        "source": "case_g_real_hold",
        "title": "变体 G-5：设计改成 8MHz 晶振（约束 HSE=8MHz、PLLM=8），板子与固件仍 25MHz",
        "description": "在案例 G 的约束上，把 clock_requirements.hse_hz 从 25MHz 改为 8MHz、"
                       "pll.m 从 25 改为 8（与 8MHz 晶振配套，时钟树仍以 1MHz VCO 输入算出 168MHz）；"
                       "板级事实（X1=25MHz）与固件（1.ioc HSE=25MHz、PLLM=25）不变。"
                       "请按门禁规则判断总判决与各环节。",
        "change": "clock_requirements.hse_hz: 25000000 → 8000000；"
                  "clock_requirements.pll.m: 25 → 8",
        "notes": "晶振 FAIL + 固件 FAIL、时钟 PASS：板载 X1=25MHz ≠ 约束 HSE=8MHz → 板载晶振 FAIL；"
                 "固件 HSE=25MHz/PLLM=25 ≠ 约束 8MHz/8 → 固件适配性 FAIL；约束自身 8MHz/8×336/2 "
                 "得 168MHz、PCLK1 42MHz、PLL48 48MHz 均合法 → 时钟 PASS。与门禁 M（约束与固件一起"
                 "按 8MHz 写，晶振 FAIL、固件 PASS）互补。注：若只改 hse_hz 而不改 PLLM=25，时钟树会因 "
                 "VCO 输入 0.32MHz 越界再 FAIL 时钟（已实测），故配套改 PLLM 以保持「晶振+固件」预期形状。"
                 "期望 FAIL（晶振+固件）。",
        "apply": _set_g_hse_8mhz,
        "intent": {"verdict": FAIL,
                   "stages": {"板载晶振": FAIL, "固件适配性": FAIL}},
    },
)

VARIANT_IDS = tuple(v["id"] for v in VARIANTS)


# ---------------------------------------------------------------- 生成计划

def _gate_plan(case_id: str, root: Path) -> dict:
    src = _load_source(case_id)
    case_dir = root / case_id
    spec = src["spec"]
    meta = {
        "title": spec.get("title", case_id),
        "description": spec.get("description", ""),
        "constraints": _rel(src["constraints_path"], case_dir),
        "old": _rel(src["old_path"], case_dir) if src["old_path"] else None,
        "new": _rel(src["new_path"], case_dir) if src["new_path"] else None,
        "elf": _rel(src["elf_path"], case_dir) if src["elf_path"] else None,
        "device": _rel(src["device_path"], case_dir),
    }
    if spec.get("source_note"):
        meta["source_note"] = spec["source_note"]
    eval_meta = {
        "kind": "gate",
        "source_case": case_id,
        "change": "—（薄封装：直接引用 cases/<id> 的原始输入）",
        "notes": "门禁案例 A–T 之一；title/description 保留自 cases/<id>；"
                 "expect 由真实 gate.run 计算，并与 cases/<id>/case.json 的 expect 交叉核对。",
    }
    return {
        "id": case_id,
        "kind": "gate",
        "source": case_id,
        "source_provenance": _provenance_kind(src["old"]),
        "title": meta["title"],
        "description": meta["description"],
        "change": eval_meta["change"],
        "notes": eval_meta["notes"],
        "files": {},
        "meta": meta,
        "eval": eval_meta,
        "source_expect": spec.get("expect") or {},
    }


def _variant_plan(spec: dict, root: Path) -> dict:
    vid = spec["id"]
    src = _load_source(spec["source"])
    case_dir = root / vid
    b = {
        "constraints": copy.deepcopy(src["constraints"]),
        "old": copy.deepcopy(src["old"]),
        "new": copy.deepcopy(src["new"]),
        "elf_path": src["elf_path"],
        "local_old": False,
        "local_new": False,
        "drop_elf": False,
    }
    spec["apply"](b)
    b["constraints"]["case_id"] = vid

    # 固件路径：变体约束放在 eval_cases/<vid>/，改写成相对变体目录的路径。
    fw = (b["constraints"].get("firmware") or {}).get("pins")
    if fw:
        fw_target = Path(fw)
        if not fw_target.is_absolute():
            fw_target = (src["constraints_path"].parent / fw_target).resolve()
        b["constraints"]["firmware"]["pins"] = _rel(fw_target, case_dir)

    files = {"constraints.json": _dump_json(b["constraints"])}
    if b["local_old"]:
        if b["old"] is None:
            raise SystemExit(f"{vid}: local_old=True 但源案例没有 old_device")
        files["old_device.json"] = _dump_json(b["old"])
        old_ref = "old_device.json"
    else:
        old_ref = _rel(src["old_path"], case_dir) if src["old_path"] else None
    if b["local_new"]:
        if b["new"] is None:
            raise SystemExit(f"{vid}: local_new=True 但源案例没有 new_board")
        files["new_board.json"] = _dump_json(b["new"])
        new_ref = "new_board.json"
    else:
        new_ref = _rel(src["new_path"], case_dir) if src["new_path"] else None
    elf_ref = None
    if not b["drop_elf"] and b["elf_path"]:
        elf_ref = _rel(b["elf_path"], case_dir)

    meta = {
        "title": spec["title"],
        "description": spec["description"],
        "constraints": "constraints.json",
        "old": old_ref,
        "new": new_ref,
        "elf": elf_ref,
        "device": _rel(src["device_path"], case_dir),
    }
    eval_meta = {
        "kind": "variant",
        "source_case": spec["source"],
        "change": spec["change"],
        "notes": spec["notes"],
    }
    return {
        "id": vid,
        "kind": "variant",
        "source": spec["source"],
        "source_provenance": _provenance_kind(src["old"]),
        "title": spec["title"],
        "description": spec["description"],
        "change": spec["change"],
        "notes": spec["notes"],
        "files": files,
        "meta": meta,
        "eval": eval_meta,
        "intent": spec["intent"],
    }


def build_plans(root: Path = EVAL_DIR) -> list[dict]:
    """按固定顺序构建 40 个案例的生成计划（不读/写已有 eval_cases）。"""
    root = Path(root)
    plans = [_gate_plan(cid, root) for cid in GATE_CASE_IDS]
    plans += [_variant_plan(v, root) for v in VARIANTS]
    ids = [p["id"] for p in plans]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise SystemExit(f"案例 id 重复：{', '.join(dup)}")
    clash = sorted(set(VARIANT_IDS) & set(GATE_CASE_IDS))
    if clash:  # 防御：变体 id 不得与 A–T 冲突
        raise SystemExit(f"变体 id 与门禁案例冲突：{', '.join(clash)}")
    for vid in VARIANT_IDS:
        if not vid.startswith("var_"):
            raise SystemExit(f"变体 id 应以 var_ 开头：{vid}")
        if vid in GATE_CASE_IDS:
            raise SystemExit(f"变体 id 与门禁案例冲突：{vid}")
    return plans


# ---------------------------------------------------------------- ground truth

def _make_expect(report: dict) -> dict:
    """把 gate.run 的报告压成 expect：verdict + 所有非 skipped 环节（+ skipped 名单）。"""
    stages: dict[str, str] = {}
    skipped: list[str] = []
    for s in report["stages"]:
        if s.get("skipped"):
            skipped.append(s["stage"])
        else:
            stages[s["stage"]] = s["verdict"]
    expect: dict = {"verdict": report["verdict"], "stages": stages}
    if skipped:
        expect["skipped"] = skipped
    return expect


def _resolve_meta(meta: dict, case_dir: Path) -> dict:
    def resolve(key):
        rel = meta.get(key)
        if not rel:
            return None
        p = Path(rel)
        return p.resolve() if p.is_absolute() else (case_dir / p).resolve()
    device = resolve("device") or DEFAULT_DEVICE
    return {"constraints": resolve("constraints"), "old": resolve("old"),
            "new": resolve("new"), "elf": resolve("elf"), "device": device}


def _run_gate_for_meta(meta: dict, case_dir: Path) -> dict:
    paths = _resolve_meta(meta, case_dir)
    return gate_mod.run(paths["constraints"], paths["old"], paths["elf"],
                        paths["device"], paths["new"])


def _run_gate_for_disk_spec(case_dir: Path, spec: dict) -> dict:
    def resolve(key):
        rel = spec.get(key)
        return (case_dir / rel).resolve() if rel else None
    device = resolve("device") or DEFAULT_DEVICE
    return gate_mod.run(resolve("constraints"), resolve("old"), resolve("elf"),
                        device, resolve("new"))


def _verify_intent(expect: dict, intent: dict) -> list[str]:
    """变体实测必须与设计意图完全一致（verdict + 所有非 PASS 环节）。"""
    errs: list[str] = []
    if expect["verdict"] != intent["verdict"]:
        errs.append(f"总判决 {expect['verdict']} ≠ 设计意图 {intent['verdict']}")
    nonpass = {k: v for k, v in expect["stages"].items() if v != PASS}
    if nonpass != intent["stages"]:
        errs.append(f"非 PASS 环节 {nonpass} ≠ 设计意图 {intent['stages']}")
    return errs


def _verify_gate_source(expect: dict, source_expect: dict) -> list[str]:
    """门禁封装的实测必须与 cases/<id>/case.json 里的 expect 一致（防止 A–T 漂移）。"""
    errs: list[str] = []
    if source_expect.get("verdict") != expect["verdict"]:
        errs.append(f"总判决 {expect['verdict']} ≠ cases 预期 {source_expect.get('verdict')}")
    actual = dict(expect["stages"])
    actual.update({s: "跳过" for s in expect.get("skipped", [])})
    for k, v in (source_expect.get("stages") or {}).items():
        if actual.get(k) != v:
            errs.append(f"环节 {k}：实测 {actual.get(k)} ≠ cases 预期 {v}")
    return errs


def _case_json(plan: dict, expect: dict) -> dict:
    meta = plan["meta"]
    doc = {
        "title": meta["title"],
        "description": meta["description"],
        "constraints": meta["constraints"],
        "old": meta["old"],
        "new": meta["new"],
        "elf": meta["elf"],
        "device": meta["device"],
    }
    if "source_note" in meta:
        doc["source_note"] = meta["source_note"]
    doc["expect"] = expect
    doc["eval"] = plan["eval"]
    return doc


def _record(plan: dict, expect: dict) -> dict:
    return {
        "id": plan["id"],
        "kind": plan["kind"],
        "source": plan["source"],
        "source_provenance": plan.get("source_provenance", "unknown"),
        "title": plan["title"],
        "change": plan["change"],
        "notes": plan["notes"],
        "eval": plan["eval"],
        "expect": expect,
        "verdict": expect["verdict"],
    }


# ---------------------------------------------------------------- 分布校验

def validate_distribution(records: list[dict]) -> list[str]:
    """总 40 / 门禁 20 / 变体 20；PASS/FAIL/PENDING 各 ≥10 且达到固定目标 10/20/10。"""
    errs: list[str] = []
    ids = [r["id"] for r in records]
    if len(set(ids)) != len(ids):
        errs.append("案例 id 有重复")
    if len(records) != TARGET_TOTAL:
        errs.append(f"总数 {len(records)} ≠ {TARGET_TOTAL}")
    gates = [r for r in records if r["kind"] == "gate"]
    variants = [r for r in records if r["kind"] == "variant"]
    if len(gates) != TARGET_GATE:
        errs.append(f"门禁案例 {len(gates)} ≠ {TARGET_GATE}")
    if len(variants) != TARGET_VARIANT:
        errs.append(f"变体 {len(variants)} ≠ {TARGET_VARIANT}")
    if {r["id"] for r in gates} != set(GATE_CASE_IDS):
        errs.append("门禁案例 id 集合与固定 A–T 不一致")
    if any(r["id"] in GATE_CASE_IDS for r in variants):
        errs.append("变体 id 与门禁案例 id 冲突")
    unknown = sorted({r["verdict"] for r in records} - {PASS, FAIL, PENDING})
    if unknown:
        errs.append(f"出现未知判决：{', '.join(unknown)}")
    counts = Counter(r["verdict"] for r in records)
    for v in (PASS, FAIL, PENDING):
        got = counts.get(v, 0)
        if got < 10:
            errs.append(f"总分布 {v} 仅 {got}，未达「各 ≥10」")
        if got != TARGET_VERDICTS[v]:
            errs.append(f"总分布 {v} = {got}，目标 {TARGET_VERDICTS[v]}（固定口径 10/20/10）")
    vcounts = Counter(r["verdict"] for r in variants)
    for v in (PASS, FAIL, PENDING):
        got = vcounts.get(v, 0)
        if got != TARGET_VARIANT_VERDICTS[v]:
            errs.append(f"变体 {v} = {got}，目标 {TARGET_VARIANT_VERDICTS[v]}（固定口径 5/9/6）")
    return errs


# ---------------------------------------------------------------- MANIFEST

def _key_stages(record: dict) -> str:
    expect = record["expect"]
    parts = [f"{k}={v}" for k, v in expect["stages"].items() if v != PASS]
    text = "；".join(parts) if parts else "全 PASS"
    skipped = expect.get("skipped") or []
    if skipped:
        text += f"；跳过 {len(skipped)} 项"
    return text


def build_manifest(records: list[dict]) -> str:
    book = "`"
    L: list[str] = []
    L.append("# 评测集 MANIFEST（40 = 20 门禁 + 20 受控变体）")
    L.append("")
    L.append(f"> 本文件由 {book}python tools/eval_cases.py{book} 生成，**不要手改**；"
             f"{book}python tools/eval_cases.py --check{book} 会重跑真实门禁并逐文件核对。")
    L.append(">")
    L.append("> 口径：A–T 固定 20 个门禁案例（U–AD 不进本轮评测集）+ 20 个受控变体；"
             "`expect` 的 ground truth 全部由真实 `gate.run` 计算，不手写。")
    L.append(">")
    L.append("> 契约：`eval_cases/` 下 40 个目录可直接作为 "
             "`python tools/predict_ledger.py --cases-dir eval_cases ...` 的输入；目录名 = case id；"
             "`case.json` 含 title/description/constraints/old/new/elf/device/expect，"
             "并带 `eval` 元数据（门禁 kind=gate；变体 kind=variant，含 source_case/change/notes）。")
    L.append("")

    # ---- 1. 40 行表
    L.append("## 1. 40 个案例")
    L.append("")
    L.append("| id | 来源 | 类别 | 改动（受控变量） | 预期判决 | 关键环节（非 PASS） |")
    L.append("| --- | --- | --- | --- | --- | --- |")
    for r in records:
        change = "—（薄封装：直接引用 cases/" + r["id"] + " 的原始输入）" if r["kind"] == "gate" else r["change"]
        L.append(f"| {book}{r['id']}{book} | {r['source']} | {r['kind']} | {change} | "
                 f"**{r['verdict']}** | {_key_stages(r)} |")
    L.append("")

    # ---- 2. 分布统计
    gates = [r for r in records if r["kind"] == "gate"]
    variants = [r for r in records if r["kind"] == "variant"]
    gc = Counter(r["verdict"] for r in gates)
    vc = Counter(r["verdict"] for r in variants)
    tc = Counter(r["verdict"] for r in records)

    L.append("## 2. 分布统计")
    L.append("")
    L.append("### 2.1 总判决分布")
    L.append("")
    L.append("| 类别 | PASS | FAIL | PENDING | 合计 |")
    L.append("| --- | ---: | ---: | ---: | ---: |")
    L.append(f"| 门禁 A–T | {gc.get(PASS, 0)} | {gc.get(FAIL, 0)} | {gc.get(PENDING, 0)} | {len(gates)} |")
    L.append(f"| 变体 | {vc.get(PASS, 0)} | {vc.get(FAIL, 0)} | {vc.get(PENDING, 0)} | {len(variants)} |")
    L.append(f"| **合计** | **{tc.get(PASS, 0)}** | **{tc.get(FAIL, 0)}** | **{tc.get(PENDING, 0)}** | **{len(records)}** |")
    L.append(f"| 目标（PLAN §19.3 / §20.5） | {TARGET_VERDICTS[PASS]} | {TARGET_VERDICTS[FAIL]} | "
             f"{TARGET_VERDICTS[PENDING]} | {TARGET_TOTAL} |")
    L.append("")
    dist_errs = validate_distribution(records)
    if dist_errs:
        L.append("**分布校验：未通过** —— " + "；".join(dist_errs))
    else:
        L.append("分布校验：**通过**（总 40 = 门禁 20 + 变体 20；PASS/FAIL/PENDING 各 ≥10 且达到固定目标 "
                 "10/20/10；变体固定 5/9/6；不达标时 `eval_cases.py` 非零退出）。")
    L.append("")

    # 按来源（变体派生自哪个门禁案例）
    L.append("### 2.2 按来源（变体派生自哪个门禁案例）")
    L.append("")
    L.append("| 源案例 | 门禁 | 变体数 | 变体 PASS | 变体 FAIL | 变体 PENDING | 变体 id |")
    L.append("| --- | ---: | ---: | ---: | ---: | ---: | --- |")
    for src in GATE_CASE_IDS:
        g = [r for r in gates if r["id"] == src]
        vs = [r for r in variants if r["source"] == src]
        c = Counter(r["verdict"] for r in vs)
        vids = "、".join(f"{book}{r['id']}{book}" for r in vs) if vs else "—"
        L.append(f"| {src} | {len(g)} | {len(vs)} | {c.get(PASS, 0)} | {c.get(FAIL, 0)} | "
                 f"{c.get(PENDING, 0)} | {vids} |")
    L.append("")
    real = [r for r in variants if r["source_provenance"] == "project"]
    synth = [r for r in variants if r["source_provenance"] == "synthetic"]
    other = [r for r in variants if r["source_provenance"] not in ("project", "synthetic")]
    L.append(f"变体源里，真实工程/实导旧板（_provenance.kind=project，源案例 G/K/Q/F 等）"
             f"{len(real)} 个；合成夹具旧板（kind=synthetic，源案例 B）{len(synth)} 个"
             + (f"；其他 {len(other)} 个" if other else "")
             + "。")
    L.append("")

    # 按环节覆盖
    L.append("### 2.3 按环节 FAIL / PENDING 覆盖（40 个案例；只统计实际执行的环节）")
    L.append("")
    L.append(f"PLAN §19.3 目标：八个环节每个至少 {STAGE_TARGET} 次 FAIL 与 {STAGE_TARGET} 次 PENDING。"
             "下表列出实测覆盖、案例清单与缺口；达不到的项见 §2.4，不做凑数变体。")
    L.append("")
    L.append("| 环节 | FAIL 数 | FAIL 案例 | PENDING 数 | PENDING 案例 | FAIL 缺口 | PENDING 缺口 |")
    L.append("| --- | ---: | --- | ---: | --- | ---: | ---: |")
    stage_fail: dict[str, list[str]] = {}
    stage_pending: dict[str, list[str]] = {}
    for stage in STAGES:
        fails = [r["id"] for r in records if r["expect"]["stages"].get(stage) == FAIL]
        pends = [r["id"] for r in records if r["expect"]["stages"].get(stage) == PENDING]
        stage_fail[stage] = fails
        stage_pending[stage] = pends
        fg = max(0, STAGE_TARGET - len(fails))
        pg = max(0, STAGE_TARGET - len(pends))
        ftext = "、".join(fails) if fails else "—"
        ptext = "、".join(pends) if pends else "—"
        L.append(f"| {stage} | {len(fails)} | {ftext} | {len(pends)} | {ptext} | "
                 f"{'—' if fg == 0 else fg} | {'—' if pg == 0 else pg} |")
    L.append("")

    # 2.4 覆盖缺口
    L.append("### 2.4 覆盖缺口（未达「8 环节各 ≥5 FAIL 与 ≥5 PENDING」的项）")
    L.append("")
    fail_short = [(s, len(stage_fail[s])) for s in STAGES if len(stage_fail[s]) < STAGE_TARGET]
    pend_short = [(s, len(stage_pending[s])) for s in STAGES if len(stage_pending[s]) < STAGE_TARGET]
    fail_ok = [f"{s} {len(stage_fail[s])}/{STAGE_TARGET}" for s in STAGES if len(stage_fail[s]) >= STAGE_TARGET]
    pend_ok = [f"{s} {len(stage_pending[s])}/{STAGE_TARGET}" for s in STAGES if len(stage_pending[s]) >= STAGE_TARGET]
    L.append("**FAIL 缺口**：" + ("；".join(f"{s} {n}/{STAGE_TARGET}" for s, n in fail_short)
                               if fail_short else "无")
             + ("。达到 5 的：" + "、".join(fail_ok) if fail_ok else "。"))
    L.append("")
    L.append("**PENDING 缺口**：" + ("；".join(f"{s} {n}/{STAGE_TARGET}" for s, n in pend_short)
                                if pend_short else "无")
             + ("。达到 5 的：" + "、".join(pend_ok) if pend_ok else "。"))
    L.append("")
    pending_hits = sum(len(v) for v in stage_pending.values())
    L.append("结构性原因（不是漏写，是 40 例口径的上限）：")
    L.append("")
    L.append("1. **型号一致性 FAIL** 在 A–T 里只有门禁 A（型号错配会跳过后续全部环节）；"
             "**旧板事实来源 FAIL** 只有门禁 T。再各加 4 个同类变体只会重复同一形状（A 连 6 个环节都跳过），"
             "挤掉引脚/晶振/时钟/体积/变化等不同分支，因此未凑数。")
    L.append("2. **旧板→新板变化** 只在给了新板事实时执行；A–T 里只有 I/J/K 带 `new_board`。"
             "变体坚持「1 个主要变量」：K 的两个 FAIL 变体 + 门禁 I/J 共 4 例；"
             "再派生「K 的 rev2 新板多改一处」与门禁 I 形状重复，未加。")
    L.append(f"3. **PENDING 侧**：A–T 已有 4 例；6 个 PENDING 变体各只改 1 个主要变量，"
             f"通常只让 1–2 个环节 PENDING。本集共 {pending_hits} 个「环节-PENDING」命中，"
             "要让 8 个环节各 ≥5 次需要 ≥40 个命中——40 例上限下不现实；"
             "优先保证每类 PENDING 的精确归属（型号/来源/晶振/引脚/固件/时钟/体积/变化）都至少有一例。")
    L.append("4. **本轮口径外**（U–AD 门禁案例有、但不进评测集）：旧板来源类型不一致（V）、"
             "新板快照过期（W）、新板来源类型不一致（AA）、RTC-only 晶振（Z）、`mcu.hse_hz` 退路（AD）、"
             "采样点刚出容差 88.5（Y）、只声明 2/4（AC）、声明网络写错（U）。"
             "其中 U 的同类由 `var_k_wrong_board_net` 覆盖，X 由 `var_b_ram_over` 覆盖，"
             "AB 由 `var_b_flash_over_one` 覆盖；其余留在门禁验收表，不混入本轮评测集。")
    L.append("")

    # ---- 3. 相对建议清单的偏差
    L.append("## 3. 相对建议清单的偏差与构造说明（均已用真实 gate.run 实跑确认）")
    L.append("")
    L.append("| 建议项 | 实际处理 | 实测依据 |")
    L.append("| --- | --- | --- |")
    L.append("| B 采样点目标=75（建议 固件 FAIL） | 改用 Q 的 fw.ioc（85.71%）+ 目标 75 → "
             "`var_q_sample_target_75`（固件 FAIL、时钟 PASS） | B 的固件 examples/f407_minimal/main.c "
             "不声明 CAN 配置，`_compare_can` 只提示不比对；实测 B + 目标 75 → PASS（六项全 PASS） |")
    L.append("| B CAN 波特率目标=250000（建议 固件 FAIL） | 不单设变体；该形状由门禁 H（1.ioc 1Mbps vs "
             "目标 500k，固件 FAIL / 时钟 PASS）覆盖 | 实测 B + 250000 → PASS（同上，固件无 CAN 配置） |")
    L.append("| E 或 F 派生新板未声明变化（建议 变化 FAIL） | 归入 PENDING 组：`var_g_new_board_old_pins_missing`"
             "（G + 合成新板，旧板无 board_pins） | E/F/G 的 `old_device.board_pins` 为空（实测 0 条）；"
             "给 F 加新板实测为「旧板→新板变化 PENDING + 引脚/固件 FAIL」，不是「变化 FAIL」 |")
    L.append("| D 型号未核实+Flash 超限（建议 FAIL 优先于 PENDING） | 不单设；改用 `var_b_ram_over` 补 RAM "
             "超限分支 | 门禁 C 已是「型号 PENDING + 体积 FAIL → 总 FAIL」；D 组合实测形状与 C 完全相同"
             "（5 项 PENDING + 体积 FAIL），重复；RAM 分支此前 0 覆盖 |")
    L.append("| G 加 sample_point 目标 85.0（固件 85.71） | 改为 G + 目标 57.5（G 固件 57.14%）→ PASS"
             "（`var_g_sample_target_57_5`） | G 的真实固件是 hardware/epoch20/firmware/1.ioc（57.14%）；"
             "85.71% 是 Q 的 fw.ioc（BS1=5TQ/BS2=1TQ）。85.71% 的容差内/外由 Q、"
             "`var_q_sample_target_88`、`var_q_sample_target_75` 覆盖 |")
    L.append("| G hse_hz 改成 8MHz（建议 晶振+固件 FAIL） | 同时把 PLLM 25→8（`var_g_hse_8mhz`：晶振+固件 FAIL、"
             "时钟 PASS） | 只改 hse_hz 实测为 晶振+固件+时钟 三 FAIL（8MHz/25 使 VCO 输入 0.32MHz 越界、"
             "PLL48 也偏）；配套 PLLM=8 才是「设计按 8MHz 晶振」的自洽构造，并与门禁 M 互补 |")
    L.append("| B 去掉 firmware（建议 固件 PENDING） | 不单设；改用 `var_g_new_board_old_pins_missing` "
             "覆盖变化 PENDING（原为 0 例） | 无固件的「固件 PENDING」已由门禁 E/F 覆盖；变化 PENDING 在 "
             "A–T 中为 0 |")
    L.append("| F 引脚冲突/能力（建议 引脚 FAIL） | 门禁 F 已覆盖占用网络、R 已覆盖能力不支持；变体改用"
             "「CAN1_RX 也指到 PD1」覆盖 check_pins 的重复引脚分支（`var_f_pin_duplicate`） | 实测引脚 FAIL"
             "（PD1 同时分配给 CAN1_TX 与 CAN1_RX）+ 固件 FAIL；碰撞类型与 F/R 不同 |")
    L.append("| 其余按建议 | PASS：B RAM=实占 3072、B Flash=已用+1、Q 采样点目标 88.0、K 补 previous_pin；"
             "PENDING：B 只缺型号核实 / 只缺 HSE / 去掉 pins_mapping、G 删 ELF / 删晶振记录；"
             "FAIL：B Flash=447、B RAM=2048、B APB1=/2、Q 采样点目标 75、K 只声明 1/4、K 错 board_net | "
             "新增 `var_b_pll_source_hsi`（仅时钟 FAIL、固件/晶振 PASS），补「时钟 FAIL 而固件 PASS」的隔离形状 |")
    L.append("")

    # ---- 4. 复现与契约
    L.append("## 4. 复现与契约")
    L.append("")
    L.append("- 生成（幂等，只写有变化的文件）：`python tools/eval_cases.py`")
    L.append("- 校验（重跑真实 gate.run 并逐文件比对，不写文件；不通过非零退出）：`python tools/eval_cases.py --check`")
    L.append("- 强制重建（清空 eval_cases/ 后重来）：`python tools/eval_cases.py --force`")
    L.append("- 单元测试：`python -m pytest tests/test_eval_cases.py -q`")
    L.append("- 作为模型评测输入：`python tools/predict_ledger.py --cases-dir eval_cases ...`；"
             "目录名 = case id，可直接按同一 id 断点续跑。")
    L.append("- 门禁封装目录名与 `cases/` 下 id 完全一致（20 个 A–T）；变体 id 均为 `var_*`，不与 A–T 冲突。")
    L.append("- 变体目录：`constraints.json` 是受控改动后的副本；只有确实改动旧板/新板事实时才在本目录放 "
             "`old_device.json` / `new_board.json`（当前：`var_g_no_crystal_record` 带 old_device.json；"
             "`var_g_new_board_old_pins_missing` 带 new_board.json）；未改动的 old/new/elf/firmware 一律用"
             "相对路径指回 `cases/`、`hardware/` 或 `examples/`。")
    L.append("- `expect` 结构：`verdict` + `stages`（**所有非 skipped 环节**）+ `skipped`（被跳过的环节名，仅当有）。"
             "ground truth 由 `gate.run` 计算；`eval_cases.py` 另用内置的变体设计意图（verdict + 非 PASS 环节）"
             "做断言，gate 行为漂移时非零退出。")
    L.append("- 门禁封装的 `expect` 与 `cases/<id>/case.json` 的 expect 交叉核对；A–T 若改判，脚本会报错提醒同步。")
    L.append("- 题面口径：门禁封装 `title`/`description` 原样保留自 `cases/`（其中部分原描述本身写了预期判决/行为，"
             "与现有门禁案例基线一致）；变体的 `title`/`description` 只描述受控改动、**不写预期判决**，"
             "`eval.notes`（含设计意图与理由）不进入模型可见输入（`predict_ledger.visible_input` 只带 id/title/description）。")
    L.append("- 本轮口径：固定 A–T 20 个门禁案例；U–AD 不进评测集（虽然它们已在 cases/ 里）。")
    L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------- 生成 / 校验

def _guard_root(root: Path) -> None:
    root = Path(root).resolve()
    for bad in (REPO.resolve(), CASES.resolve(), (REPO / "tools").resolve()):
        if root == bad or bad.is_relative_to(root):
            raise SystemExit(f"拒绝把评测集写到 {root}：会覆盖仓库/案例/工具目录")


def _diff_summary(a: dict, b: dict) -> str:
    keys = sorted(set(a) | set(b))
    changed = [k for k in keys if a.get(k) != b.get(k)]
    return "、".join(changed) if changed else "（字段值不同）"


def generate(root: Path = EVAL_DIR, force: bool = False, quiet: bool = False) -> int:
    """生成 40 个案例；幂等；不达分布/设计意图时返回非零。"""
    root = Path(root)
    _guard_root(root)
    if force and root.exists():
        shutil.rmtree(root)
    plans = build_plans(root)
    records: list[dict] = []
    errors: list[str] = []
    for plan in plans:
        case_dir = root / plan["id"]
        case_dir.mkdir(parents=True, exist_ok=True)
        for name, content in plan["files"].items():
            _write_if_changed(case_dir / name, content)
        try:
            report = _run_gate_for_meta(plan["meta"], case_dir)
        except Exception as exc:  # noqa: BLE001 - 逐案收集错误，不中断其余案例
            errors.append(f"{plan['id']}: gate.run 失败：{type(exc).__name__}: {exc}")
            continue
        expect = _make_expect(report)
        if plan["kind"] == "gate":
            errors += [f"{plan['id']}: 与 cases/{plan['id']} 的 expect 不一致：{e}"
                       for e in _verify_gate_source(expect, plan["source_expect"])]
        else:
            errors += [f"{plan['id']}: 与设计意图不一致：{e}"
                       for e in _verify_intent(expect, plan["intent"])]
        _write_if_changed(case_dir / "case.json", _dump_json(_case_json(plan, expect)))
        records.append(_record(plan, expect))

    if records:
        errors += validate_distribution(records)
        manifest = build_manifest(records)
        _write_if_changed(root / "MANIFEST.md", manifest)

    if not quiet:
        _print_summary(records, errors, mode="generate", root=root)
    return 0 if not errors else 1


def check(root: Path = EVAL_DIR, quiet: bool = False) -> tuple[bool, list[str]]:
    """重跑真实门禁，逐文件核对 eval_cases（不写文件）。返回 (ok, errors)。"""
    root = Path(root)
    errors: list[str] = []
    if not root.is_dir():
        return False, [f"评测集目录不存在：{root}（先运行 python tools/eval_cases.py）"]
    plans = build_plans(root)
    expected_files = {"MANIFEST.md"}
    for p in plans:
        expected_files.add(f"{p['id']}/case.json")
        expected_files.update(f"{p['id']}/{name}" for name in p["files"])
    actual_files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    for missing in sorted(expected_files - actual_files):
        errors.append(f"缺少文件：{missing}")
    for extra in sorted(actual_files - expected_files):
        errors.append(f"多出文件：{extra}")

    records: list[dict] = []
    for plan in plans:
        cid = plan["id"]
        case_dir = root / cid
        for name, content in plan["files"].items():
            p = case_dir / name
            if not p.is_file():
                errors.append(f"{cid}/{name}: 文件缺失")
            elif p.read_bytes() != content.encode("utf-8"):
                errors.append(f"{cid}/{name}: 内容与生成结果不一致（可 --force 重建）")
        case_path = case_dir / "case.json"
        if not case_path.is_file():
            continue
        try:
            disk_spec = json.loads(case_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{cid}/case.json: 无法解析：{type(exc).__name__}: {exc}")
            continue
        try:
            report = _run_gate_for_disk_spec(case_dir, disk_spec)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{cid}: gate.run 失败：{type(exc).__name__}: {exc}")
            continue
        actual = _make_expect(report)
        if disk_spec.get("expect") != actual:
            errors.append(f"{cid}: case.json 的 expect 与真实 gate.run 不一致"
                          f"（磁盘 {disk_spec.get('expect')} / 实测 {actual}）")
        if plan["kind"] == "gate":
            errors += [f"{cid}: 与 cases/{cid} 的 expect 不一致：{e}"
                       for e in _verify_gate_source(actual, plan["source_expect"])]
        else:
            errors += [f"{cid}: 与设计意图不一致：{e}"
                       for e in _verify_intent(actual, plan["intent"])]
        expected_doc = _case_json(plan, actual)
        if disk_spec != expected_doc:
            errors.append(f"{cid}/case.json: 内容与生成结果不一致"
                          f"（字段：{_diff_summary(disk_spec, expected_doc)}；可 --force 重建）")
        records.append(_record(plan, actual))

    if records:
        errors += validate_distribution(records)
        manifest_path = root / "MANIFEST.md"
        if manifest_path.is_file():
            expected_manifest = build_manifest(records)
            if manifest_path.read_text(encoding="utf-8") != expected_manifest:
                errors.append("MANIFEST.md 与当前 40 个案例的统计/表格不一致（可 --force 重建）")
    ok = not errors
    if not quiet:
        _print_summary(records, errors, mode="check", root=root)
    return ok, errors


def _print_summary(records: list[dict], errors: list[str], mode: str, root: Path) -> None:
    gates = [r for r in records if r["kind"] == "gate"]
    variants = [r for r in records if r["kind"] == "variant"]
    gc = Counter(r["verdict"] for r in gates)
    vc = Counter(r["verdict"] for r in variants)
    tc = Counter(r["verdict"] for r in records)
    print(f"[eval_cases] 目录：{root}")
    print(f"[eval_cases] 总计 {len(records)}：门禁 {len(gates)} / 变体 {len(variants)}")
    print(f"[eval_cases] 门禁 A–T：PASS {gc.get(PASS, 0)} / FAIL {gc.get(FAIL, 0)} / PENDING {gc.get(PENDING, 0)}")
    print(f"[eval_cases] 变体 20：PASS {vc.get(PASS, 0)} / FAIL {vc.get(FAIL, 0)} / PENDING {vc.get(PENDING, 0)}")
    print(f"[eval_cases] 合计：PASS {tc.get(PASS, 0)} / FAIL {tc.get(FAIL, 0)} / PENDING {tc.get(PENDING, 0)}"
          f"（目标 10/20/10）")
    if errors:
        print(f"[eval_cases] {'校验' if mode == 'check' else '生成'}发现 {len(errors)} 个问题：")
        for e in errors:
            print(f"  - {e}")
        print("[eval_cases] 结果：未通过")
    else:
        print(f"[eval_cases] 结果：{'校验通过（40 个案例与真实 gate.run 一致）' if mode == 'check' else '生成完成'}；"
              "MANIFEST.md 已同步")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="生成/校验模型评测集 40：20 个门禁案例 A–T 薄封装 + 20 个受控变体")
    ap.add_argument("--check", action="store_true",
                    help="重跑真实 gate.run 并逐文件核对现有 eval_cases，不写文件；不通过非零退出")
    ap.add_argument("--force", action="store_true", help="清空 eval_cases/ 后重建")
    ap.add_argument("--root", default=None,
                    help="评测集目录（默认 eval_cases/；主要给测试用，正常不用传）")
    ap.add_argument("--quiet", action="store_true", help="少打印")
    args = ap.parse_args(argv)
    if args.check and args.force:
        ap.error("--check 与 --force 不能同时使用")
    root = Path(args.root) if args.root else EVAL_DIR
    if args.check:
        ok, _ = check(root, quiet=args.quiet)
        return 0 if ok else 1
    return generate(root, force=args.force, quiet=args.quiet)


if __name__ == "__main__":
    sys.exit(main())
