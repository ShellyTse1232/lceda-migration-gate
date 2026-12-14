import copy
import json
from fractions import Fraction
from pathlib import Path

import clock_tree as ct

REPO = Path(__file__).resolve().parent.parent
DEVICE = json.loads((REPO / "devices" / "stm32f407vgt6.json").read_text(encoding="utf-8"))
CASE_P = REPO / "cases" / "case_p_clock_overclock" / "constraints.json"


def valid_clock_req():
    """8MHz HSE / M=8 / N=336 / P=2 / Q=7 → 168MHz，APB1=42MHz，APB2=84MHz。"""
    return {
        "sysclk_hz": 168000000,
        "hse_hz": 8000000,
        "pll": {"source": "HSE", "m": 8, "n": 336, "p": 2, "q": 7},
        "ahb_prescaler": 1,
        "apb1_prescaler": 4,
        "apb2_prescaler": 2,
        "can_bit_timing": {"baudrate_bps": 500000},
    }


def constraints_with(clock_req):
    return {"clock_requirements": clock_req}


def verified_device():
    dev = copy.deepcopy(DEVICE)
    dev["source"]["verified"] = True
    return dev


def unverified_device():
    """把证据开关关掉，用来验证"没证据就不签 PASS"这条纪律仍然生效。"""
    dev = copy.deepcopy(DEVICE)
    dev["source"]["verified"] = False
    return dev


# ------------------------------------------------------------ 正向

def test_valid_config_computes_expected_frequencies_even_without_evidence():
    rep = ct.evaluate(constraints_with(valid_clock_req()), unverified_device())
    c = rep["computed"]
    assert c["sysclk_hz"] == 168_000_000
    assert c["hclk_hz"] == 168_000_000
    assert c["pclk1_hz"] == 42_000_000
    assert c["pclk2_hz"] == 84_000_000
    assert c["pll48_hz"] == 48_000_000
    # 数值照算，但器件常数未核实 → 不给 PASS
    assert rep["verdict"] == ct.PENDING
    assert any("未核实" in r for r in rep["reasons"])


def test_valid_config_passes_with_verified_device():
    # 仓库里的 F407 器件文件已经逐条核对过（source.verification 16 条），所以同一份输入应当 PASS。
    rep = ct.evaluate(constraints_with(valid_clock_req()), DEVICE)
    assert rep["verdict"] == ct.PASS, rep["reasons"]


def test_verified_device_with_good_config_passes():
    rep = ct.evaluate(constraints_with(valid_clock_req()), verified_device())
    assert rep["verdict"] == ct.PASS, rep["reasons"]


# ------------------------------------------------------------ 越界

def test_over_sysclk_fails_when_device_verified():
    dev = verified_device()
    req = valid_clock_req()
    req["pll"]["n"] = 432          # 8/8*432/2 = 216MHz > 168MHz
    rep = ct.evaluate(constraints_with(req), dev)
    assert rep["verdict"] == ct.FAIL
    assert any(not x["ok"] for x in rep["checks"])


def test_vco_input_out_of_range_flagged():
    req = valid_clock_req()
    req["pll"]["m"] = 2            # VCO 输入 = 4MHz > 2MHz 上限
    rep = ct.evaluate(constraints_with(req), DEVICE)
    names = {x["name"]: x for x in rep["checks"]}
    assert names["PLL VCO 输入"]["ok"] is False


# ------------------------------------------------------------ 一致性（与手册无关）

def test_declared_sysclk_mismatch_is_hard_fail_even_unverified():
    req = valid_clock_req()
    req["sysclk_hz"] = 100_000_000      # 声明 100MHz，实算 168MHz
    rep = ct.evaluate(constraints_with(req), DEVICE)
    assert rep["verdict"] == ct.FAIL
    bad = [x for x in rep["checks"] if x["kind"] == "consistency" and not x["ok"]]
    assert bad, "应报出声明值与计算值的矛盾"


def test_can_declared_params_inconsistent_is_hard_fail():
    req = valid_clock_req()
    req["can_bit_timing"].update({"prescaler": 6, "bs1_tq": 15, "bs2_tq": 8})
    # 42MHz/(6*24) = 291666 bps，不是 500k
    rep = ct.evaluate(constraints_with(req), DEVICE)
    bad = [x for x in rep["checks"] if x["name"] == "CAN 参数一致性" and not x["ok"]]
    assert bad


# ------------------------------------------------------------ 缺数据

def test_missing_input_is_pending_not_guess():
    req = {"hse_hz": 8000000, "pll": {"source": "HSE"}}   # M/N/P 全空
    rep = ct.evaluate(constraints_with(req), DEVICE)
    assert rep["verdict"] == ct.PENDING
    assert rep["reasons"]


def test_missing_pll_source_is_pending():
    rep = ct.evaluate(constraints_with({"hse_hz": 8000000, "pll": {}}), DEVICE)
    assert rep["verdict"] == ct.PENDING


# ------------------------------------------------------------ CAN 位时序

def test_can_500k_on_42mhz_has_exact_solution():
    cands = ct.solve_can_timing(Fraction(42_000_000), 500_000, DEVICE["can"])
    assert cands, "42MHz 上 500k 应当可整数分频"
    best = cands[0]
    assert best["actual_baud_bps"] == 500_000.0
    assert best["prescaler"] * best["total_tq"] == 84
    assert abs(best["sample_point_pct"] - 87.5) <= 2.5


def test_can_impossible_baud_returns_no_candidates():
    cands = ct.solve_can_timing(Fraction(42_000_000), 333_333, DEVICE["can"])
    assert cands == []


def test_can_candidates_are_all_exact():
    for c in ct.solve_can_timing(Fraction(42_000_000), 250_000, DEVICE["can"]):
        assert c["actual_baud_bps"] == 250_000.0


# ------------------------------------------------------------ 新边界（P / APB1 分频 / 不可达目标）

def test_case_p_pll_n_360_overclock_fails_at_sysclk_limit():
    """案例 P：N=360 → SYSCLK 180MHz，只超 168MHz 上限 12MHz，仍须判 FAIL。"""
    req = json.loads(CASE_P.read_text(encoding="utf-8"))
    rep = ct.evaluate(req, DEVICE)
    assert rep["computed"]["sysclk_hz"] == 180_000_000
    assert rep["computed"]["pclk1_hz"] == 45_000_000
    checks = {x["name"]: x for x in rep["checks"]}
    sysclk = checks["SYSCLK"]
    assert sysclk["ok"] is False
    assert "180.000 MHz" in sysclk["detail"] and "上限 168.000 MHz" in sysclk["detail"]
    # N=360 在 50..432 范围内：这是「超上限」而不是「参数非法」或「声明不一致」
    assert checks["PLL_N 范围"]["ok"] is True
    assert not [x for x in rep["checks"] if x["kind"] == "consistency" and not x["ok"]]
    assert rep["verdict"] == ct.FAIL
    assert any("超出器件上限" in r for r in rep["reasons"])


def test_apb1_prescaler_2_over_pclk1_limit_fails():
    """APB1 /2 本身在允许列表里，但 PCLK1=84MHz 越过 42MHz 上限 → 只触发上限 FAIL。"""
    req = valid_clock_req()
    req["apb1_prescaler"] = 2
    assert 2 in DEVICE["clock"]["apb1_prescalers"]
    rep = ct.evaluate(constraints_with(req), DEVICE)
    assert rep["computed"]["sysclk_hz"] == 168_000_000
    assert rep["computed"]["pclk1_hz"] == 84_000_000
    checks = {x["name"]: x for x in rep["checks"]}
    assert checks["SYSCLK"]["ok"] is True and checks["HCLK"]["ok"] is True
    assert checks["APB1 分频合法"]["ok"] is True, checks["APB1 分频合法"]
    pclk1 = checks["PCLK1 (APB1)"]
    assert pclk1["ok"] is False
    assert "84.000 MHz" in pclk1["detail"] and "上限 42.000 MHz" in pclk1["detail"]
    # CAN 挂在 APB1 上，PCLK1 越界同时导致 CAN 时钟上限越界
    assert checks["CAN 时钟上限"]["ok"] is False
    assert not [x for x in rep["checks"] if x["kind"] == "consistency" and not x["ok"]]
    assert rep["verdict"] == ct.FAIL
    assert any("超出器件上限" in r for r in rep["reasons"])


def test_unreachable_sample_target_returns_nearest_candidates():
    """目标 88.5% 在 42MHz/1Mbps 的整数分频组合里不可达：给出最近候选并按误差排序。"""
    cands = ct.solve_can_timing(Fraction(42_000_000), 1_000_000, DEVICE["can"],
                                target_sample_pct=88.5)
    assert len(cands) == 5
    assert all(c["actual_baud_bps"] == 1_000_000.0 for c in cands)
    assert all(c["prescaler"] * c["total_tq"] == 42 for c in cands)
    errors = [c["sample_point_error_pct"] for c in cands]
    assert errors == sorted(errors), "候选须按误差升序"
    for c in cands:
        assert c["sample_point_error_pct"] == round(
            abs(c["sample_point_pct"] - 88.5), 2)
    best = cands[0]
    assert best["sample_point_pct"] == 85.71
    assert best["sample_point_error_pct"] == 2.79            # |85.71 - 88.5|
    assert (best["prescaler"], best["bs1_tq"], best["bs2_tq"]) == (3, 11, 2)
    assert (cands[1]["prescaler"], cands[1]["bs1_tq"]) == (6, 5)   # 同误差按 -BS1 排序
    assert all(e > 2.5 for e in errors), "88.5% 目标在整数分频下没有 2.5 内的解"
    # 同一批组合在惯例目标 87.5% 下误差 1.79：Q 能 PASS、Y 刚出容差的原因
    default = ct.solve_can_timing(Fraction(42_000_000), 1_000_000, DEVICE["can"])
    assert default[0]["sample_point_pct"] == 85.71
    assert default[0]["sample_point_error_pct"] == 1.79
