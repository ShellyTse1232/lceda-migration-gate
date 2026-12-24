"""外部盲测包：自包含、无作者答案泄露、先封存后运行、回传可独立复核。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import blind_kit  # noqa: E402

KIT = REPO / "signoff" / "blind_kit" / "external-blind-v1.zip"


def _run(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(root / "blind_review.py"), *args],
                          cwd=str(root), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})


def _make_submission(root: Path) -> Path:
    for cid in ("control-a", "control-b", "no-approval", "scope-overreach", "bad-change"):
        assert _run(root, "new-case", cid).returncode == 0, cid
        cp = root / "blind_cases" / cid / "constraints.json"
        c = json.loads(cp.read_text(encoding="utf-8"))
        if cid == "no-approval":
            c["signoff"].pop("contract_approval", None)
        elif cid == "scope-overreach":
            c["signoff"]["requested_opinion"] = "release"
        elif cid == "bad-change":
            c["signoff"]["change_types"] = ["firmware_rebuild"]
        elif cid == "control-b":
            c["note_for_smoke"] = "顶层说明字段不影响资格"
        cp.write_text(json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        jp = root / "blind_cases" / cid / "case.json"
        case = json.loads(jp.read_text(encoding="utf-8"))
        case["prediction"] = {"expected_eligible": cid.startswith("control"),
                              "expected_check": "PASS",
                              "rationale": "仅用于脚本流程自测",
                              "charter_ref": "§3、§4"}
        jp.write_text(json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    assert _run(root, "seal").returncode == 0
    assert _run(root, "run").returncode == 0
    assert _run(root, "package", "--out", str(root / "submission.zip")).returncode == 0
    return root / "submission.zip"


def test_committed_kit_verifies_and_has_no_author_redteam_material():
    v = blind_kit.verify(KIT)
    assert v["ok"] is True and v["kit_version"] == "external-blind-v1"
    assert v["files"] == 121
    with zipfile.ZipFile(KIT) as zf:
        names = set(zf.namelist())
        assert "START-HERE.md" in names and "CHARTER.md" in names and "blind_review.py" in names
        assert not any("adversarial" in n.lower() or "redteam" in n.lower() for n in names)
        charter = zf.read("CHARTER.md").decode("utf-8")
        assert "P3 当前状态" not in charter and "14/14" not in charter
        assert "作者已自测的具体攻击形状" in charter
    # 当前源码重建应字节一致（固定时间戳、排序、无运行时间）。
    with __import__("tempfile").TemporaryDirectory() as td:
        rebuilt = Path(td) / "rebuilt.zip"
        blind_kit.build(rebuilt)
        assert rebuilt.read_bytes() == KIT.read_bytes()


def test_extracted_kit_runs_baseline_offline_without_repo_paths(tmp_path):
    with zipfile.ZipFile(KIT) as zf:
        zf.extractall(tmp_path)
    r = _run(tmp_path, "baseline")
    assert r.returncode == 0
    assert "检查结论: PASS" in r.stdout and "可签核" in r.stdout and "fixture_only=True" in r.stdout


def test_participant_seal_run_package_and_owner_reverifies(tmp_path):
    with zipfile.ZipFile(KIT) as zf:
        zf.extractall(tmp_path)
    sub = _make_submission(tmp_path)
    res = blind_kit.verify_submission(sub, KIT)
    assert res["ok"] is True and res["rerun_matched"] is True
    assert res["summary"] == {"cases": 5, "matches_prediction": 5, "eligibility_matches": 5,
                              "false_rejects": 0, "missed_false_pass_candidates": 0, "errors": 0}


def test_seal_requires_minimum_cases(tmp_path):
    with zipfile.ZipFile(KIT) as zf:
        zf.extractall(tmp_path)
    assert _run(tmp_path, "new-case", "only-one").returncode == 0
    assert _run(tmp_path, "seal").returncode == 1     # <5 cases, no attack/control minimums
    assert not (tmp_path / "SEALED.json").exists()


def test_run_refuses_case_changed_after_seal(tmp_path):
    with zipfile.ZipFile(KIT) as zf:
        zf.extractall(tmp_path)
    _make_submission(tmp_path)
    jp = tmp_path / "blind_cases" / "control-a" / "case.json"
    d = json.loads(jp.read_text(encoding="utf-8"))
    d["prediction"]["expected_eligible"] = False
    jp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    r = _run(tmp_path, "run")
    assert r.returncode == 1 and "封存后被改动" in r.stdout


def test_tampered_returned_results_fail_owner_recheck(tmp_path):
    with zipfile.ZipFile(KIT) as zf:
        zf.extractall(tmp_path)
    sub = _make_submission(tmp_path)
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(sub) as zin, zipfile.ZipFile(bad, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info)
            if info.filename == "RESULTS.json":
                d = json.loads(data)
                d["cases"][0]["matches_prediction"] = False
                data = json.dumps(d, ensure_ascii=False).encode("utf-8")
            zout.writestr(info.filename, data)
    res = blind_kit.verify_submission(bad, KIT)
    assert res["ok"] is False
    assert "results_sha_mismatch" in res["issues"]
    assert "submitted_results_differ_from_rerun" in res["issues"]
