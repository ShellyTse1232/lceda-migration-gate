"""eval_cases.py：评测集 40（20 门禁 A–T + 20 受控变体）的生成、分布与 ground truth 校验。

这里刻意不复用 eval_cases 内部的 expect 生成逻辑：ground truth 用真实 gate.run 独立重算，
--check 只是在真实产物上再核对一遍。所有测试离线，不调网、不调模型。
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import eval_cases as ec  # noqa: E402
import gate as gate_mod  # noqa: E402
import predict_ledger as pl  # noqa: E402

EVAL = REPO / "eval_cases"
GATES = ec.GATE_CASE_IDS
VARIANTS = ec.VARIANT_IDS
ALL_IDS = set(GATES) | set(VARIANTS)

#: PLAN §19.3 / §20.5 的固定口径。
GATE_EXPECTED = {"PASS": 5, "FAIL": 11, "PENDING": 4}
VARIANT_EXPECTED = {"PASS": 5, "FAIL": 9, "PENDING": 6}
TOTAL_EXPECTED = {"PASS": 10, "FAIL": 20, "PENDING": 10}


def load_spec(case_id: str, root: Path = EVAL) -> dict:
    return json.loads((root / case_id / "case.json").read_text(encoding="utf-8"))


def resolve(case_dir: Path, rel: str | None) -> Path | None:
    return (case_dir / rel).resolve() if rel else None


def run_gate(case_dir: Path, spec: dict) -> dict:
    """用真实门禁独立重算（路径解析规则与 predict_ledger.load_case 相同）。"""
    device = resolve(case_dir, spec.get("device")) or ec.DEFAULT_DEVICE
    return gate_mod.run(resolve(case_dir, spec.get("constraints")),
                        resolve(case_dir, spec.get("old")),
                        resolve(case_dir, spec.get("elf")),
                        device, resolve(case_dir, spec.get("new")))


def actual_expect(report: dict) -> dict:
    """独立于 eval_cases：verdict + 所有非 skipped 环节 + skipped 名单。"""
    stages = {s["stage"]: s["verdict"] for s in report["stages"] if not s.get("skipped")}
    skipped = [s["stage"] for s in report["stages"] if s.get("skipped")]
    out: dict = {"verdict": report["verdict"], "stages": stages}
    if skipped:
        out["skipped"] = skipped
    return out


def disk_ids() -> list[str]:
    return sorted(p.name for p in EVAL.iterdir() if p.is_dir())


def disk_records() -> list[dict]:
    out = []
    for cid in disk_ids():
        spec = load_spec(cid)
        out.append({"id": cid, "kind": spec["eval"]["kind"],
                    "verdict": spec["expect"]["verdict"]})
    return out


# ---------------------------------------------------------------- 1. 目录与元数据

def test_eval_dir_has_40_cases_with_20_gate_wrappers_and_20_variants():
    assert EVAL.is_dir()
    ids = disk_ids()
    assert len(ids) == 40
    assert set(ids) == ALL_IDS

    gates = [i for i in ids if not i.startswith("var_")]
    variants = [i for i in ids if i.startswith("var_")]
    assert gates == sorted(GATES), "门禁封装目录名必须与 cases/ 下 A–T 的 id 完全相同"
    assert variants == sorted(VARIANTS)
    assert len(gates) == 20 and len(variants) == 20

    # A–T 全覆盖（且 U–AD 不进本轮评测集）。
    assert len(GATES) == 20
    for gid in GATES:
        assert (REPO / "cases" / gid / "case.json").is_file(), f"cases/ 缺少门禁案例 {gid}"
        assert gid in ids
    for excluded in ("case_u_declared_net_wrong", "case_x_ram_over", "case_ab_flash_over_by_one",
                     "case_ad_hse_fallback"):
        assert excluded not in ALL_IDS and excluded not in ids

    required = {"title", "description", "constraints", "old", "new", "elf", "device", "expect", "eval"}
    for cid in ids:
        spec = load_spec(cid)
        assert required <= set(spec), f"{cid} 缺字段：{sorted(required - set(spec))}"
        assert spec["title"] and spec["description"]
        assert (EVAL / cid / "case.json").is_file()
        meta = spec["eval"]
        if spec["eval"]["kind"] == "gate":
            assert meta["kind"] == "gate" and meta["source_case"] == cid
            orig = json.loads((REPO / "cases" / cid / "case.json").read_text(encoding="utf-8"))
            assert spec["title"] == orig["title"], "门禁封装的 title 应保留"
            assert spec["description"] == orig["description"], "门禁封装的 description 应保留"
        else:
            assert meta["kind"] == "variant"
            assert meta["source_case"] in GATES
            assert meta["change"] and meta["notes"]
    # 变体 id 不得与 A–T 冲突
    assert not (set(VARIANTS) & set(GATES))


# ---------------------------------------------------------------- 2. 分布

def test_distribution_is_pass10_fail20_pending10_variants_5_9_6():
    records = disk_records()
    gates = [r for r in records if r["kind"] == "gate"]
    variants = [r for r in records if r["kind"] == "variant"]
    assert len(records) == 40 and len(gates) == 20 and len(variants) == 20

    total = Counter(r["verdict"] for r in records)
    gate_counts = Counter(r["verdict"] for r in gates)
    variant_counts = Counter(r["verdict"] for r in variants)
    assert total == Counter(TOTAL_EXPECTED), f"总分布 {dict(total)} 未达 10/20/10"
    assert gate_counts == Counter(GATE_EXPECTED), f"门禁分布 {dict(gate_counts)} 未达 5/11/4"
    assert variant_counts == Counter(VARIANT_EXPECTED), f"变体分布 {dict(variant_counts)} 未达 5/9/6"
    # 「各 ≥10」是硬要求；上面 == 固定目标已同时覆盖。
    assert all(total[v] >= 10 for v in ("PASS", "FAIL", "PENDING"))
    assert ec.validate_distribution(records) == []


def test_validate_distribution_rejects_bad_shapes():
    records = disk_records()
    assert ec.validate_distribution(records) == []

    # 把一条 PASS 变体改成 FAIL：PASS 9 < 10，必须报「各 ≥10」不达标。
    bad = [dict(r) for r in records]
    pass_variant = next(r for r in bad if r["kind"] == "variant" and r["verdict"] == "PASS")
    pass_variant["verdict"] = "FAIL"
    errs = ec.validate_distribution(bad)
    assert errs and any("≥10" in e for e in errs), errs
    assert any("10/20/10" in e for e in errs), errs
    assert any("5/9/6" in e for e in errs), errs

    # 把一条 FAIL 变体改成 PASS：PASS 11 / FAIL 19 都 ≥10，但偏离固定目标，也必须报错。
    off_target = [dict(r) for r in records]
    fail_variant = next(r for r in off_target if r["kind"] == "variant" and r["verdict"] == "FAIL")
    fail_variant["verdict"] = "PASS"
    errs = ec.validate_distribution(off_target)
    assert errs and any("目标" in e for e in errs), errs

    # 少一条 / 重复 id / 变体冒充门禁 id
    assert any("总数" in e for e in ec.validate_distribution(records[:-1]))
    dup = [dict(r) for r in records] + [dict(records[0])]
    assert any("重复" in e for e in ec.validate_distribution(dup))
    clash = [dict(r) for r in records]
    next(r for r in clash if r["kind"] == "variant")["id"] = GATES[0]
    assert any("冲突" in e for e in ec.validate_distribution(clash))


# ---------------------------------------------------------------- 3. ground truth

def test_every_case_expect_matches_real_gate_and_design_intent():
    variant_intents = {v["id"]: v["intent"] for v in ec.VARIANTS}
    for cid in disk_ids():
        case_dir = EVAL / cid
        spec = load_spec(cid)
        report = run_gate(case_dir, spec)
        actual = actual_expect(report)
        assert spec["expect"] == actual, f"{cid}: expect 与真实 gate.run 不一致"
        assert spec["expect"]["verdict"] in ("PASS", "FAIL", "PENDING")
        assert set(spec["expect"]["stages"]) <= set(ec.STAGES)

        if spec["eval"]["kind"] == "gate":
            # 门禁封装的 ground truth 还要与 cases/<id>/case.json 的 expect 对得上。
            orig = json.loads((REPO / "cases" / cid / "case.json").read_text(encoding="utf-8"))
            assert spec["expect"]["verdict"] == orig["expect"]["verdict"], cid
            full = dict(spec["expect"]["stages"])
            full.update({s: "跳过" for s in spec["expect"].get("skipped", [])})
            for stage, verdict in (orig["expect"].get("stages") or {}).items():
                assert full.get(stage) == verdict, f"{cid}/{stage}: 与 cases 预期不一致"
        else:
            intent = variant_intents[cid]
            assert actual["verdict"] == intent["verdict"], f"{cid}: 判决偏离设计意图"
            nonpass = {k: v for k, v in actual["stages"].items() if v != "PASS"}
            assert nonpass == intent["stages"], f"{cid}: 非 PASS 环节偏离设计意图 {nonpass}"


# ---------------------------------------------------------------- 4. --check

def test_check_passes_and_does_not_write():
    snapshot = {p.relative_to(EVAL).as_posix(): p.read_bytes()
                for p in EVAL.rglob("*") if p.is_file()}
    ok, errs = ec.check(EVAL, quiet=True)
    assert ok, errs
    assert ec.main(["--check", "--quiet"]) == 0
    after = {p.relative_to(EVAL).as_posix(): p.read_bytes()
             for p in EVAL.rglob("*") if p.is_file()}
    assert after == snapshot, "--check 不应修改任何文件"


def test_check_detects_tampering_and_force_rebuilds(tmp_path):
    root = tmp_path / "eval_cases_test"
    # 生成到仓库外目录：路径会退回绝对路径，但生成/校验逻辑应完全自洽。
    assert ec.main(["--root", str(root), "--quiet"]) == 0
    ok, errs = ec.check(root, quiet=True)
    assert ok, errs
    baseline = {p.relative_to(root).as_posix(): p.read_bytes()
                for p in root.rglob("*") if p.is_file()}

    # 幂等：再生成一次，字节不变。
    assert ec.generate(root, quiet=True) == 0
    assert {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file()} == baseline

    # 篡改 expect → --check 必须失败并指出案例。
    case_path = root / "var_b_flash_over_one" / "case.json"
    spec = json.loads(case_path.read_text(encoding="utf-8"))
    spec["expect"]["verdict"] = "PASS"
    case_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8", newline="\n")
    ok, errs = ec.check(root, quiet=True)
    assert not ok and any("var_b_flash_over_one" in e for e in errs), errs

    # 篡改变体输入（把 RAM 预算改回 3072）→ 必须失败（内容不一致 / 设计意图）。
    cpath = root / "var_b_ram_over" / "constraints.json"
    c = json.loads(cpath.read_text(encoding="utf-8"))
    c["memory_budget"]["ram_bytes"]["capacity"] = 3072
    cpath.write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8", newline="\n")
    ok, errs = ec.check(root, quiet=True)
    assert not ok and any("var_b_ram_over" in e for e in errs), errs

    # 多出文件 → 必须失败。
    (root / "stray.txt").write_text("x\n", encoding="utf-8")
    ok, errs = ec.check(root, quiet=True)
    assert not ok and any("多出文件" in e and "stray.txt" in e for e in errs), errs

    # --force 重建后恢复干净。
    assert ec.main(["--root", str(root), "--force", "--quiet"]) == 0
    ok, errs = ec.check(root, quiet=True)
    assert ok, errs
    assert {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file()} == baseline


# ---------------------------------------------------------------- 5. MANIFEST

def test_manifest_contains_40_rows_stats_and_coverage_gaps():
    text = (EVAL / "MANIFEST.md").read_text(encoding="utf-8")
    assert "# 评测集 MANIFEST" in text
    assert "U–AD 不进本轮评测集" in text

    # 40 行表：id 齐全、一一对应。
    rows = [ln for ln in text.splitlines()
            if ln.startswith("| `case_") or ln.startswith("| `var_")]
    assert len(rows) == 40, f"40 行表实际 {len(rows)} 行"
    row_ids = {ln.split("|")[1].strip().strip("`") for ln in rows}
    assert row_ids == ALL_IDS
    assert sum(1 for ln in rows if "| gate |" in ln) == 20
    assert sum(1 for ln in rows if "| variant |" in ln) == 20

    # 分布统计与磁盘实测一致。
    records = disk_records()
    total = Counter(r["verdict"] for r in records)
    assert "| **10** | **20** | **10** | **40** |" in text
    assert "| 门禁 A–T | 5 | 11 | 4 | 20 |" in text
    assert "| 变体 | 5 | 9 | 6 | 20 |" in text
    assert "分布校验：**未通过**" not in text
    assert "分布校验：**通过**" in text
    assert "10/20/10" in text and "5/9/6" in text

    # 按来源：20 个源案例都在表里；变体 id 都挂到其来源行。
    for src in GATES:
        assert f"| {src} | 1 |" in text
    for vid in VARIANTS:
        assert f"`{vid}`" in text

    # 按环节覆盖矩阵：数字与案例清单必须与真实 expect 对得上。
    assert "### 2.3 按环节 FAIL / PENDING 覆盖" in text
    for stage in ec.STAGES:
        fails = sorted(r["id"] for r in records if load_spec(r["id"])["expect"]["stages"].get(stage) == "FAIL")
        pends = sorted(r["id"] for r in records if load_spec(r["id"])["expect"]["stages"].get(stage) == "PENDING")
        line = next((ln for ln in text.splitlines() if ln.startswith(f"| {stage} |")), None)
        assert line is not None, f"MANIFEST 缺环节行：{stage}"
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert int(cells[1]) == len(fails), f"{stage} FAIL 数不一致"
        assert int(cells[3]) == len(pends), f"{stage} PENDING 数不一致"
        listed_fails = set() if cells[2] == "—" else set(cells[2].split("、"))
        listed_pends = set() if cells[4] == "—" else set(cells[4].split("、"))
        assert listed_fails == set(fails), f"{stage} FAIL 清单不一致"
        assert listed_pends == set(pends), f"{stage} PENDING 清单不一致"

    # 覆盖缺口与偏差说明必须写明。
    assert "### 2.4 覆盖缺口" in text
    assert "**FAIL 缺口**" in text and "**PENDING 缺口**" in text
    assert "## 3. 相对建议清单的偏差与构造说明" in text
    assert "B 的固件 examples/f407_minimal/main.c" in text
    assert "old_device.board_pins" in text
    assert "## 4. 复现与契约" in text
    assert "predict_ledger.py --cases-dir eval_cases" in text
    # 本轮总 verdict 分布与统计表一致
    assert "**合计**" in text and "**10**" in text and "**20**" in text
    assert total["PASS"] == 10 and total["FAIL"] == 20 and total["PENDING"] == 10


# ---------------------------------------------------------------- 6. 变体构造

def test_variant_metadata_controlled_change_and_minimal_dirs():
    variants_by_id = {v["id"]: v for v in ec.VARIANTS}
    local_old, local_new = [], []
    for vid in VARIANTS:
        spec = load_spec(vid)
        v = variants_by_id[vid]
        meta = spec["eval"]
        assert meta["kind"] == "variant"
        assert meta["source_case"] == v["source"]
        assert meta["change"] == v["change"] and meta["change"]
        assert meta["notes"] == v["notes"] and meta["notes"]
        assert meta["source_case"] in GATES

        # 变体说明只描述受控改动，不泄露判决（门禁封装保留原 description，不在此断言）。
        text = spec["title"] + spec["description"]
        for word in ("PASS", "FAIL", "PENDING", "跳过"):
            assert word not in text, f"{vid} 的 title/description 不应出现判决词 {word}"

        # 变体约束是本地副本；firmware 相对路径必须仍能解析到与源案例相同的文件。
        assert spec["constraints"] == "constraints.json"
        vc = json.loads((EVAL / vid / "constraints.json").read_text(encoding="utf-8"))
        assert vc["case_id"] == vid
        src_dir = REPO / "cases" / v["source"]
        src_spec = json.loads((src_dir / "case.json").read_text(encoding="utf-8"))
        src_c = json.loads((src_dir / src_spec["constraints"]).read_text(encoding="utf-8"))
        fw = (vc.get("firmware") or {}).get("pins")
        src_fw = (src_c.get("firmware") or {}).get("pins")
        if src_fw:
            assert fw, f"{vid} 丢了 firmware.pins"
            assert fw.startswith("../../"), f"{vid}: firmware.pins 应写成 ../../ 相对路径，实际 {fw}"
            fw_target = Path(fw) if Path(fw).is_absolute() else (EVAL / vid / fw)
            src_fw_target = (src_dir / src_spec["constraints"]).parent / src_fw
            assert fw_target.resolve() == src_fw_target.resolve(), f"{vid} firmware 指向变了"
            assert fw_target.resolve().is_relative_to(REPO)

        # 受控改动：约束（去掉 case_id/firmware 元数据）或 old/new/elf 引用至少要有一处真的变了。
        def slim(c: dict) -> dict:
            out = {k: val for k, val in c.items() if k not in ("case_id", "firmware")}
            return out

        def refs(spec_obj: dict, d: Path) -> dict:
            out = {}
            for key in ("old", "new", "elf"):
                rel = spec_obj.get(key)
                out[key] = str((d / rel).resolve()) if rel else None
            return out

        changed = slim(vc) != slim(src_c) or refs(spec, EVAL / vid) != refs(src_spec, src_dir)
        assert changed, f"{vid}: 相对源案例 {v['source']} 没有任何受控改动"

        # 目录保持最小：只有 case.json + constraints.json；确实改了旧板/新板才带本地文件。
        expected = {"case.json", "constraints.json"}
        if spec["old"] == "old_device.json":
            expected.add("old_device.json")
            local_old.append(vid)
            assert (EVAL / vid / "old_device.json").is_file()
        if spec["new"] == "new_board.json":
            expected.add("new_board.json")
            local_new.append(vid)
            assert (EVAL / vid / "new_board.json").is_file()
        actual = {p.name for p in (EVAL / vid).iterdir() if p.is_file()}
        assert actual == expected, f"{vid}: 变体目录多/少文件 {actual ^ expected}"
        for key, rel in (("old", spec["old"]), ("new", spec["new"]), ("elf", spec["elf"])):
            if rel is None:
                continue
            if rel not in ("old_device.json", "new_board.json"):
                assert rel.startswith("../../"), f"{vid}: {key} 应写成 ../../ 相对路径，实际 {rel}"
            target = (EVAL / vid / rel).resolve()
            assert target.is_file(), f"{vid}: {key} 不存在"
            assert target.is_relative_to(REPO), f"{vid}: {key} 指向仓库外"

    # 只有确实改了旧板/新板事实的两个变体带本地文件。
    assert local_old == ["var_g_no_crystal_record", "var_g_new_board_old_pins_missing"]
    assert local_new == ["var_g_new_board_old_pins_missing"]


# ---------------------------------------------------------------- 7. 门禁封装

def test_gate_wrappers_delegate_to_original_cases():
    for gid in GATES:
        spec = load_spec(gid)
        orig_dir = REPO / "cases" / gid
        orig = json.loads((orig_dir / "case.json").read_text(encoding="utf-8"))
        assert spec["title"] == orig["title"]
        assert spec["description"] == orig["description"]
        if orig.get("source_note"):
            assert spec.get("source_note") == orig["source_note"]

        # 路径解析后与 cases/<id> 指向同一份文件（不复制、不改写原案例）。
        def target(d: Path, rel: str | None) -> Path | None:
            return (d / rel).resolve() if rel else None

        assert spec["constraints"] == f"../../cases/{gid}/constraints.json"
        assert spec["device"].startswith("../../devices/")
        assert target(EVAL / gid, spec["constraints"]) == (orig_dir / "constraints.json").resolve()
        for key in ("old", "new", "elf", "device"):
            value = spec["device"] if key == "device" else spec[key]
            assert value is None or value.startswith("../../"), f"{gid}: {key} 应为 ../../ 相对路径"
            assert target(EVAL / gid, value) == target(orig_dir, orig.get(key))
        assert {p.name for p in (EVAL / gid).iterdir()} == {"case.json"}, f"{gid} 只应有 case.json"


# ---------------------------------------------------------------- 8. predict_ledger 契约

def test_predict_ledger_loads_all_40_cases_and_resolves_inputs():
    dirs = pl.case_dirs(EVAL)
    assert [d.name for d in dirs] == sorted(ALL_IDS)
    for d in dirs:
        case = pl.load_case(d)
        spec = load_spec(d.name)
        assert case["id"] == d.name
        assert case["constraints"] and case["constraints_path"].is_file()
        for key in ("old", "new", "elf"):
            path = case[key]
            assert path is None or path.is_file(), f"{d.name}: {key} 未解析到文件"
        assert case["device_path"].is_file()
        fw = (case["constraints"].get("firmware") or {}).get("pins")
        if fw:
            fw_path = Path(fw) if Path(fw).is_absolute() else (case["constraints_path"].parent / fw)
            assert fw_path.is_file(), f"{d.name}: firmware 未解析到文件"

        # 模型可见输入只含题面：不含 eval 元数据（source_case/change/notes）。
        visible = pl.visible_input(case)
        assert set(visible["case"]) == {"id", "title", "description"}
        blob = json.dumps(visible, ensure_ascii=False)
        assert "source_case" not in blob
        assert spec["eval"]["notes"] not in blob
        system, user = pl.build_prompt(case)
        assert system and d.name in user
        assert "source_case" not in user
        assert spec["eval"]["notes"] not in user

        # predict_ledger 自己重跑门禁得到的实际判决/环节，应与 case.json 的 expect 一致。
        actual = pl.actual_view(case)
        assert actual["verdict"] == spec["expect"]["verdict"], d.name
        for stage, verdict in spec["expect"]["stages"].items():
            assert actual["stages"].get(stage) == verdict, f"{d.name}/{stage}"
        for stage in spec["expect"].get("skipped", []):
            assert actual["stages"].get(stage) == "SKIPPED", f"{d.name}/{stage}"
