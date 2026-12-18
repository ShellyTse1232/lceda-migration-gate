import copy
import json
import struct
from pathlib import Path

import pytest

import fw_size as fw

REPO = Path(__file__).resolve().parent.parent
DEVICE = json.loads((REPO / "devices" / "stm32f407vgt6.json").read_text(encoding="utf-8"))

SHT_PROGBITS, SHT_NOBITS, SHT_STRTAB = 1, 8, 3
SHF_WRITE, SHF_ALLOC, SHF_EXECINSTR = 1, 2, 4


# ------------------------------------------------------------ 造一个合法 ELF32

def build_elf32(path: Path, sections: list[dict]) -> Path:
    """没有编译器，就按规范手搓一个最小 ELF32，用来验证解析器。"""
    blob = bytearray(b"\0")
    name_off = {}
    for s in sections:
        name_off[s["name"]] = len(blob)
        blob += s["name"].encode("latin-1") + b"\0"
    strtab_idx = len(sections) + 1
    name_off[".shstrtab"] = len(blob)
    blob += b".shstrtab\0"

    body = bytearray()
    base = 52
    for s in sections:
        if (base + len(body)) % 4:
            body += b"\0" * (4 - (base + len(body)) % 4)
        s["offset"] = base + len(body)
        if s["type"] != SHT_NOBITS:
            data = s.get("data") or b"\0" * s["size"]
            assert len(data) == s["size"], "样本数据长度必须与节大小一致"
            body += data

    if (base + len(body)) % 4:
        body += b"\0" * (4 - (base + len(body)) % 4)
    strtab_off = base + len(body)
    body += blob
    while (base + len(body)) % 4:
        body += b"\0"
    shoff = base + len(body)

    hdrs = bytearray()
    hdrs += struct.pack("<IIIIIIIIII", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    for s in sections:
        hdrs += struct.pack("<IIIIIIIIII",
                            name_off[s["name"]], s["type"], s["flags"], s["addr"],
                            s["offset"], s["size"], 0, 0, 4, 0)
    hdrs += struct.pack("<IIIIIIIIII",
                        name_off[".shstrtab"], SHT_STRTAB, 0, 0,
                        strtab_off, len(blob), 0, 0, 1, 0)

    ident = b"\x7fELF" + bytes([1, 1, 1]) + b"\0" * 9
    ehdr = struct.pack("<16sHHIIIIIHHHHHH",
                       ident, 2, 40, 1, 0, 0, shoff, 0x05000200,
                       52, 0, 0, 40, len(sections) + 2, strtab_idx)

    path.write_bytes(ehdr + bytes(body) + bytes(hdrs))
    return path


def sample_sections():
    return [
        {"name": ".text", "type": SHT_PROGBITS, "flags": SHF_ALLOC | SHF_EXECINSTR,
         "addr": 0x08000000, "size": 100},
        {"name": ".rodata", "type": SHT_PROGBITS, "flags": SHF_ALLOC,
         "addr": 0x08000064, "size": 20},
        {"name": ".data", "type": SHT_PROGBITS, "flags": SHF_ALLOC | SHF_WRITE,
         "addr": 0x20000000, "size": 50, "data": b"\xAA" * 50},
        {"name": ".bss", "type": SHT_NOBITS, "flags": SHF_ALLOC | SHF_WRITE,
         "addr": 0x20000032, "size": 200},
    ]


@pytest.fixture
def elf(tmp_path):
    return build_elf32(tmp_path / "app.elf", sample_sections())


def verified_device():
    dev = copy.deepcopy(DEVICE)
    dev["source"]["verified"] = True
    return dev


def library_capacity_device():
    """容量来自公开器件库（有 URL）、时钟上限未核实——这两件事互不影响。"""
    dev = copy.deepcopy(DEVICE)
    dev["source"]["verified"] = False
    dev["memory"]["capacity_verified"] = True
    return dev


def unverified_capacity_device():
    dev = copy.deepcopy(DEVICE)
    dev["source"]["verified"] = False
    dev["memory"]["capacity_verified"] = False
    return dev


# ------------------------------------------------------------ 解析

def test_parse_reads_section_names(elf):
    parsed = fw.parse_elf32(elf)
    names = [s["name"] for s in parsed["sections"]]
    for expected in (".text", ".rodata", ".data", ".bss", ".shstrtab"):
        assert expected in names


def test_measure_counts_flash_and_ram_correctly(elf):
    m = fw.measure(fw.parse_elf32(elf)["sections"], DEVICE)
    # Flash = .text 100 + .rodata 20 + .data 初值 50
    assert m["flash"]["used_bytes"] == 170
    # RAM = .data 50 + .bss 200
    assert m["ram"]["used_bytes"] == 250
    assert m["ram"]["per_region"]["SRAM1"] == 250
    assert m["unknown_regions"] == []


def test_nobits_does_not_occupy_flash(elf):
    sections = fw.parse_elf32(elf)["sections"]
    flash_with_bss = fw.measure(sections, DEVICE)["flash"]["used_bytes"]
    stripped = [s for s in sections if s["name"] != ".bss"]
    flash_without_bss = fw.measure(stripped, DEVICE)["flash"]["used_bytes"]
    assert flash_with_bss == flash_without_bss == 170


# ------------------------------------------------------------ 结论

def test_verified_and_roomy_passes(elf):
    rep = fw.evaluate(elf, verified_device(), {})
    assert rep["verdict"] == fw.PASS, rep["reasons"]


def test_unverified_capacity_never_passes(elf):
    rep = fw.evaluate(elf, unverified_capacity_device(), {})
    assert rep["verdict"] == fw.PENDING
    assert any("未核实" in r for r in rep["reasons"])


def test_library_capacity_is_enough_for_size_verdict(elf):
    # 容量有出处，就可以对体积下结论；时钟上限未核实不影响这一条。
    rep = fw.evaluate(elf, library_capacity_device(), {})
    assert rep["verdict"] == fw.PASS


def test_clock_verified_does_not_cover_unverified_capacity(elf):
    # 反向也要成立：手册常数核实了，但容量没核实 → 体积仍只能 PENDING。
    dev = copy.deepcopy(DEVICE)
    dev["source"]["verified"] = True
    dev["memory"]["capacity_verified"] = False
    rep = fw.evaluate(elf, dev, {})
    assert rep["verdict"] == fw.PENDING
    assert any("capacity_verified" in r for r in rep["reasons"]), rep["reasons"]


def test_over_budget_fails_when_verified(elf):
    constraints = {"memory_budget": {"flash_bytes": {"capacity": 100}}}
    rep = fw.evaluate(elf, verified_device(), constraints)
    assert rep["verdict"] == fw.FAIL
    assert any("超限" in r for r in rep["reasons"])


def test_over_budget_with_unverified_capacity_is_pending(elf):
    constraints = {"memory_budget": {"flash_bytes": {"capacity": 100}}}
    rep = fw.evaluate(elf, unverified_capacity_device(), constraints)
    assert rep["verdict"] == fw.PENDING


def test_missing_elf_is_pending(tmp_path):
    rep = fw.evaluate(tmp_path / "nope.elf", verified_device(), {})
    assert rep["verdict"] == fw.PENDING
    assert rep["reasons"]


def test_non_elf_file_is_pending(tmp_path):
    bad = tmp_path / "bad.elf"
    bad.write_bytes(b"not an elf at all")
    rep = fw.evaluate(bad, verified_device(), {})
    assert rep["verdict"] == fw.PENDING

# ------------------------------------------------------------ 栈/堆预留段

def test_classify_reserved_names():
    assert fw.classify_reserved(".stack") == "stack"
    assert fw.classify_reserved(".heap") == "heap"
    assert fw.classify_reserved("._user_heap_stack") == "combined"
    assert fw.classify_reserved(".text") is None


def test_reserved_stack_section_is_measured(tmp_path):
    sections = sample_sections() + [
        {"name": ".stack", "type": SHT_NOBITS, "flags": SHF_ALLOC | SHF_WRITE,
         "addr": 0x20000200, "size": 1024},
    ]
    elf = build_elf32(tmp_path / "app.elf", sections)
    rep = fw.evaluate(elf, verified_device(), {})
    res = rep["computed"]["reserved"]
    assert res["stack_bytes"] == 1024
    assert any("预留的栈/堆" in w for w in rep["warnings"])


def test_missing_stack_section_is_reported_as_unmeasurable(elf):
    rep = fw.evaluate(elf, verified_device(), {})
    assert any("没有栈/堆预留段" in w for w in rep["warnings"])


# ------------------------------------------------------------ 预算边界（X / S / AB）与 NOBITS

def case_inputs(name):
    """按案例 case.json 解析出 constraints 与 ELF 路径，不重复写死路径。"""
    case_dir = REPO / "cases" / name
    spec = json.loads((case_dir / "case.json").read_text(encoding="utf-8"))
    return ((case_dir / spec["constraints"]).resolve(),
            (case_dir / spec["elf"]).resolve())


def test_ram_budget_override_and_equal_boundary():
    """X：B 的 ELF 实占 RAM 3072 B；预算 2048 → FAIL，预算 3072 → 等号放行。"""
    constraints_path, elf = case_inputs("case_x_ram_over")
    x_constraints = json.loads(constraints_path.read_text(encoding="utf-8"))
    assert x_constraints["memory_budget"]["ram_bytes"]["capacity"] == 2048

    over = fw.evaluate(elf, verified_device(), x_constraints)
    assert over["verdict"] == fw.FAIL
    ram = over["computed"]["ram"]
    assert (ram["used_bytes"], ram["capacity_bytes"], ram["headroom_bytes"]) == (3072, 2048, -1024)
    assert any("RAM 超限：3072 > 2048 字节（超 1024）" in r for r in over["reasons"]), over
    assert not any("Flash 超限" in r for r in over["reasons"])
    # 预算只覆盖 RAM 总容量：分区明细与 Flash 容量仍来自器件表
    sram1 = next(r for r in over["computed"]["regions"] if r["name"] == "SRAM1")
    assert sram1["capacity_bytes"] == 114688
    assert over["computed"]["flash"]["capacity_bytes"] == 1048576

    exact_constraints = copy.deepcopy(x_constraints)
    exact_constraints["memory_budget"]["ram_bytes"]["capacity"] = 3072
    exact = fw.evaluate(elf, verified_device(), exact_constraints)
    assert exact["verdict"] == fw.PASS, exact["reasons"]
    assert (exact["computed"]["ram"]["used_bytes"],
            exact["computed"]["ram"]["capacity_bytes"],
            exact["computed"]["ram"]["headroom_bytes"]) == (3072, 3072, 0)

    # 不填 RAM 预算时沿用器件表总容量（三块 SRAM 合计 196608 B）
    default = fw.evaluate(elf, verified_device(), {})
    assert default["computed"]["ram"]["capacity_bytes"] == 196608


def test_flash_budget_equal_boundary_passes():
    """S：Flash 容量 = ELF 已用 448 B（余量 0）→ PASS，等号不拦。"""
    constraints_path, elf = case_inputs("case_s_size_exact")
    s_constraints = json.loads(constraints_path.read_text(encoding="utf-8"))
    assert s_constraints["memory_budget"]["flash_bytes"]["capacity"] == 448
    rep = fw.evaluate(elf, verified_device(), s_constraints)
    assert rep["verdict"] == fw.PASS, rep["reasons"]
    flash = rep["computed"]["flash"]
    assert (flash["used_bytes"], flash["capacity_bytes"], flash["headroom_bytes"]) == (448, 448, 0)
    assert rep["reasons"] == []


def test_flash_over_by_one_byte_fails():
    """AB：Flash 容量 447 < 已用 448 → FAIL，恰好超 1 字节也拦。"""
    constraints_path, elf = case_inputs("case_ab_flash_over_by_one")
    ab_constraints = json.loads(constraints_path.read_text(encoding="utf-8"))
    assert ab_constraints["memory_budget"]["flash_bytes"]["capacity"] == 447
    rep = fw.evaluate(elf, verified_device(), ab_constraints)
    assert rep["verdict"] == fw.FAIL
    flash = rep["computed"]["flash"]
    assert (flash["used_bytes"], flash["capacity_bytes"], flash["headroom_bytes"]) == (448, 447, -1)
    assert rep["reasons"] == ["Flash 超限：448 > 447 字节（超 1）"]


def test_nobits_counts_toward_ram_not_flash_budget(tmp_path):
    """SHT_NOBITS（.bss）只占 RAM：Flash 预算正好等于 PROGBITS 合计仍 PASS，RAM 预算少 1 B 即 FAIL。"""
    sections = [
        {"name": ".text", "type": SHT_PROGBITS, "flags": SHF_ALLOC | SHF_EXECINSTR,
         "addr": 0x08000000, "size": 100},
        {"name": ".data", "type": SHT_PROGBITS, "flags": SHF_ALLOC | SHF_WRITE,
         "addr": 0x20000000, "size": 50, "data": b"\xAA" * 50},
        {"name": ".bss", "type": SHT_NOBITS, "flags": SHF_ALLOC | SHF_WRITE,
         "addr": 0x20000032, "size": 5000},
    ]
    elf = build_elf32(tmp_path / "nobits.elf", sections)
    budget = {"memory_budget": {"flash_bytes": {"capacity": 150},
                                 "ram_bytes": {"capacity": 5050}}}
    rep = fw.evaluate(elf, verified_device(), budget)
    assert rep["verdict"] == fw.PASS, rep["reasons"]
    assert rep["computed"]["flash"]["used_bytes"] == 150      # .text 100 + .data 初值 50
    assert rep["computed"]["flash"]["headroom_bytes"] == 0
    assert rep["computed"]["ram"]["used_bytes"] == 5050       # .data 50 + .bss 5000
    assert rep["computed"]["ram"]["headroom_bytes"] == 0

    tight = {"memory_budget": {"flash_bytes": {"capacity": 150},
                                "ram_bytes": {"capacity": 5049}}}
    over = fw.evaluate(elf, verified_device(), tight)
    assert over["verdict"] == fw.FAIL
    assert over["reasons"] == ["RAM 超限：5050 > 5049 字节（超 1）"]
