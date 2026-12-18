"""lceda_workflow 的测试：不开客户端。

覆盖三块：CLI 信封解析、导出重试/失败路径（假 subprocess）、事实 → 约束模板与器件匹配。
真实客户端导出由 `python tools/lceda_workflow.py --project ...` 负责。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import lceda_workflow as wf  # noqa: E402


class FakeCompleted:
    """假的 subprocess.CompletedProcess：只带 run_cli/export_netlist 用到的字段。"""

    def __init__(self, returncode: int = 0, stdout: bytes = b"", stderr: bytes = b""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def test_infer_device_from_part_number():
    assert wf.infer_device("STM32F407VET6TR").name == "stm32f407vet6.json"
    assert wf.infer_device("STM32F103C8T6").name == "stm32f103c8t6.json"
    assert wf.infer_device("STM32F407VGT6").name == "stm32f407vgt6.json"
    assert wf.infer_device("NOT_A_MCU") is None


def test_template_from_real_facts():
    old = json.loads((REPO / "cases" / "case_j_real_rev2" / "old_device.json").read_text(encoding="utf-8"))
    tpl = wf.build_constraints_template(old, "EPOCH-20")
    assert tpl["old_source"]["kind"] == "project"
    assert tpl["old_source"]["enet_sha256"] == old["_provenance"]["enet_sha256"]
    assert len(tpl["board_pins"]) == len(old["board_pins"]) == 100
    assert tpl["clock_requirements"]["hse_hz"] == 25_000_000      # 板上恰好一颗 MHz 晶振
    assert tpl["target_mcu_model"]["part_number"] == "STM32F407VET6TR"
    assert tpl["target_mcu_model"]["verified"] is False
    assert tpl["pins_mapping"] == []


def test_template_with_new_board_targets_new_facts():
    old = {"mcu": {"part_number": "STM32F103C8T6"},
           "crystals": [{"designator": "X1", "value": "8MHz"}],
           "_provenance": {"kind": "project", "enet_sha256": "a" * 64},
           "board_pins": [{"name": "PA1", "net": "OLD_NET"}]}
    new = {"mcu": {"part_number": "STM32F407VGT6"},
           "crystals": [{"designator": "X1", "value": "25MHz"}],
           "_provenance": {"kind": "project", "enet_sha256": "b" * 64},
           "board_pins": [{"name": "PA2", "net": "NEW_NET"}]}
    tpl = wf.build_constraints_template(old, "demo", new)
    assert tpl["target_mcu_model"]["part_number"] == "STM32F407VGT6"
    assert tpl["clock_requirements"]["hse_hz"] == 25_000_000
    assert tpl["board_pins"] == new["board_pins"]
    assert tpl["old_source"]["enet_sha256"] == "a" * 64
    assert tpl["new_source"]["kind"] == "project"
    assert tpl["new_source"]["enet_sha256"] == "b" * 64


def test_parse_cli_env():
    assert wf.parse_cli_env('{"ok": true, "value": {"sessionId": "s1"}}') == {"sessionId": "s1"}
    try:
        wf.parse_cli_env('{"ok": false, "error": {"message": "boom"}}')
    except wf.WorkflowError as exc:
        assert "boom" in str(exc)
    else:
        raise AssertionError("应当抛错")


# ------------------------------------------------------------ 信封的其它真实形态

def test_parse_cli_env_value_shapes():
    # 信封是通用结构：value 可能是字符串、null/缺省或嵌套对象，都要解成调用方能用的值。
    assert wf.parse_cli_env('{"ok": true, "value": "sid-123"}') == "sid-123"
    assert wf.parse_cli_env('{"ok": true, "value": null}') == {}
    assert wf.parse_cli_env('{"ok": true}') == {}
    nested = wf.parse_cli_env(
        '{"ok": true, "value": {"sessionId": "s1", "data": {"b64": "AAA="}}}')
    assert nested == {"sessionId": "s1", "data": {"b64": "AAA="}}


def test_parse_cli_env_rejects_empty_non_json_and_plain_error():
    with pytest.raises(wf.WorkflowError) as excinfo:
        wf.parse_cli_env("   \n")
    assert "没有输出" in str(excinfo.value)

    with pytest.raises(wf.WorkflowError) as excinfo:
        wf.parse_cli_env("lceda-pro: command failed")
    assert "不是 JSON" in str(excinfo.value)

    # error 也可能是纯字符串，而不是 {"message": ...} 对象。
    with pytest.raises(wf.WorkflowError) as excinfo:
        wf.parse_cli_env('{"ok": false, "error": "session not found"}')
    assert "session not found" in str(excinfo.value)


# ------------------------------------------------------------ 导出重试（假 subprocess）

def test_export_netlist_retries_until_schematic_page_ready(monkeypatch, tmp_path):
    out = tmp_path / "old.enet"
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        if len(calls) == 1:
            return FakeCompleted(1, b"", "Error: no schematic pages".encode("utf-8"))
        if len(calls) == 2:
            return FakeCompleted(1, b"", "Error: openDocument failed".encode("utf-8"))
        out.write_bytes(b'{"components": {}}')
        return FakeCompleted(0, b"ok", b"")

    monkeypatch.setattr(wf.subprocess, "run", fake_run)
    wf.export_netlist("sid-1", out, timeout=5, attempts=4, delay=0)

    assert len(calls) == 3
    assert all(argv[2] == "export" for argv, _ in calls)
    assert calls[0][0][calls[0][0].index("--session") + 1] == "sid-1"
    assert calls[0][1]["timeout"] == 65          # 单次导出子进程超时 = timeout + 60
    assert out.is_file() and out.read_bytes() == b'{"components": {}}'


def test_export_netlist_stops_retrying_on_non_transient_error(monkeypatch, tmp_path):
    out = tmp_path / "old.enet"
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return FakeCompleted(2, b"", "找不到客户端：D:/lceda-pro/lceda-pro.exe".encode("utf-8"))

    monkeypatch.setattr(wf.subprocess, "run", fake_run)
    with pytest.raises(wf.WorkflowError) as excinfo:
        wf.export_netlist("sid-1", out, attempts=5, delay=0)

    assert len(calls) == 1                    # 不是异步加载问题：不空等重试
    assert "网表导出失败" in str(excinfo.value)
    assert "找不到客户端" in str(excinfo.value)
    assert not out.exists()


# ------------------------------------------------------------ 事实 → 约束模板

def test_template_hse_only_filled_with_exactly_one_mhz_crystal():
    # 案例 N 的真实事实：25MHz + 12MHz 两颗 MHz 晶振，无法判定哪颗是 HSE → 不猜。
    old = json.loads(
        (REPO / "cases" / "case_n_crystal_two" / "old_device.json").read_text(encoding="utf-8"))
    tpl = wf.build_constraints_template(old, "case_n")
    assert tpl["clock_requirements"]["hse_hz"] is None
    assert tpl["clock_requirements"]["pll"]["source"] is None

    # 只有 32.768kHz RTC 晶振不算 HSE；一 MHz + 一 RTC 时仍取 MHz 那颗。
    rtc_only = {"mcu": {"part_number": "STM32F407VET6TR"},
                "crystals": [{"designator": "X1", "value": "32.768kHz"}],
                "_provenance": {"kind": "project"}}
    assert wf.build_constraints_template(rtc_only, "rtc")["clock_requirements"]["hse_hz"] is None

    mixed = {"mcu": {"part_number": "STM32F407VET6TR"},
             "crystals": [{"designator": "X1", "value": "32.768kHz"},
                          {"designator": "X2", "value": "25MHz ±10ppm 12pF"}],
             "_provenance": {"kind": "project"}}
    tpl_mixed = wf.build_constraints_template(mixed, "mixed")
    assert tpl_mixed["clock_requirements"]["hse_hz"] == 25_000_000
    assert tpl_mixed["clock_requirements"]["pll"]["source"] == "HSE"


# ------------------------------------------------------------ 器件匹配歧义

def test_infer_device_prefers_longest_prefix_and_breaks_ties_deterministically(tmp_path, monkeypatch):
    devices = tmp_path / "devices"
    devices.mkdir()
    (devices / "stm32f407ve.json").write_text(json.dumps({"device": "STM32F407VE"}), encoding="utf-8")
    (devices / "stm32f407vet6.json").write_text(json.dumps({"device": "STM32F407VET6"}), encoding="utf-8")
    (devices / "stm32f407vet6_alt.json").write_text(
        json.dumps({"device": "STM32F407VET6"}), encoding="utf-8")
    (devices / "broken.json").write_text("{not json", encoding="utf-8")  # 坏文件被跳过
    monkeypatch.setattr(wf, "REPO", tmp_path)

    # 多个候选都匹配时取名字最长的那个；同名并列取排序在前者（结果可复现）。
    assert wf.infer_device("STM32F407VET6TR") == devices / "stm32f407vet6.json"
    # 只有短候选匹配时也能落到短候选；订货码比器件名短不算匹配。
    assert wf.infer_device("STM32F407VEX") == devices / "stm32f407ve.json"
    assert wf.infer_device("STM32F407") is None
    assert wf.infer_device(None) is None
    assert wf.infer_device("") is None


# ------------------------------------------------------------ 缺客户端 / 客户端异常

def test_missing_client_and_project_are_readable_errors(tmp_path, capsys):
    proj = tmp_path / "board.eprj3"
    proj.write_text("", encoding="utf-8")
    out = tmp_path / "out"
    missing_exe = tmp_path / "missing-lceda.exe"
    args = argparse.Namespace(
        project=str(proj), new_project=None, from_enet=None, new_enet=None,
        out=str(out), constraints=None, elf=None, device=None,
        lceda=str(missing_exe), headed=False, no_template=False, timeout=1,
    )

    with pytest.raises(wf.WorkflowError) as excinfo:
        wf.run_workflow(args)
    assert "找不到立创 EDA 客户端" in str(excinfo.value)

    # main 把 WorkflowError 变成可读的 [FAIL] 与退出码 2，而不是静默继续/堆栈。
    rc = wf.main(["--project", str(proj), "--out", str(out), "--lceda", str(missing_exe)])
    assert rc == 2
    assert "找不到立创 EDA 客户端" in capsys.readouterr().err

    # 客户端文件在、但工程不存在：明确报工程不存在，不尝试启动客户端。
    fake_exe = tmp_path / "lceda-pro.exe"
    fake_exe.write_bytes(b"")
    args.lceda = str(fake_exe)
    args.project = str(tmp_path / "nope.eprj3")
    with pytest.raises(wf.WorkflowError) as excinfo:
        wf.run_workflow(args)
    assert "工程不存在" in str(excinfo.value)

    # 既没给 --project 也没给 --from-enet。
    args.project = None
    with pytest.raises(wf.WorkflowError) as excinfo:
        wf.run_workflow(args)
    assert "要么给 --project" in str(excinfo.value)


def test_client_failure_paths_are_wrapped_as_workflow_error(monkeypatch, tmp_path):
    # 客户端进程非零退出且没有 stdout → 可读的退出码 + stderr，不误报成 JSON 解析错误。
    monkeypatch.setattr(wf.subprocess, "run",
                        lambda argv, **kw: FakeCompleted(1, b"", b"access denied"))
    with pytest.raises(wf.WorkflowError) as excinfo:
        wf.run_cli(["lceda-pro", "open"])
    assert "退出码 1" in str(excinfo.value)
    assert "access denied" in str(excinfo.value)

    # 客户端回了 ok 信封但没有 sessionId：不能静默继续用空 session 导出。
    monkeypatch.setattr(wf, "run_cli", lambda argv, **kw: {"state": "opening"})
    with pytest.raises(wf.WorkflowError) as excinfo:
        wf.open_project(tmp_path / "lceda-pro.exe", tmp_path / "board.eprj3")
    assert "sessionId" in str(excinfo.value)
