"""model_router 的离线测试。

这里不联网：传输层换成假函数，返回的是夹具，不是真实调用。
真实调用由 python tools/model_router.py --check 负责，输出会进 runs/。
"""

import json
import threading
from pathlib import Path

import pytest

import model_router
from model_router import LlmError, ModelRouter, RunRecorder, ROLES


DEEPSEEK_OK = {
    "id": "chatcmpl-test",
    "model": "deepseek-flash",
    "choices": [{"index": 0, "message": {"role": "assistant", "content": "PONG"}}],
    "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
}

MINIMAX_OK = {
    "id": "msg-test",
    "model": "MiniMax-M4",
    "content": [
        {"type": "thinking", "thinking": "thinking...", "signature": "sig"},
        {"type": "text", "text": "PONG"},
    ],
    "usage": {"input_tokens": 80, "output_tokens": 10},
}


@pytest.fixture
def api_key(monkeypatch, tmp_path):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-deepseek")
    monkeypatch.setenv("MINIMAX_CN_API_KEY", "sk-test-minimax")
    # 环境变量优先，凭据库指向一个不存在的路径，防止误读本机真凭据。
    monkeypatch.setattr(model_router, "CREDENTIALS", tmp_path / "absent.yaml")
    # 本机的 providers.local.json 不参与测试：测试要能复现「只有内置两家」。
    monkeypatch.setattr(model_router, "LOCAL_PROVIDERS", tmp_path / "absent-providers.json")


def fake_transport(captured):
    def _transport(url, headers, payload, timeout):
        captured.append({"url": url, "headers": headers, "payload": payload})
        if "deepseek" in url:
            return 200, DEEPSEEK_OK
        return 200, MINIMAX_OK
    return _transport


def test_roles_map_two_vendors():
    assert ROLES["architect"]["provider"] == "deepseek"
    assert ROLES["runner"]["provider"] == "minimax"


def test_deepseek_payload_carries_system_as_message(api_key):
    captured = []
    router = ModelRouter(transport=fake_transport(captured))
    router.ask("architect", "hello", system="you are terse", max_tokens=32, temperature=0.0)

    sent = captured[0]
    assert sent["url"] == "https://api.deepseek.com/chat/completions"
    assert sent["headers"]["Authorization"] == "Bearer sk-test-deepseek"
    assert sent["payload"]["messages"][0] == {"role": "system", "content": "you are terse"}
    assert sent["payload"]["messages"][1] == {"role": "user", "content": "hello"}
    assert sent["payload"]["stream"] is False


def test_minimax_payload_carries_system_at_top_level(api_key):
    captured = []
    router = ModelRouter(transport=fake_transport(captured))
    router.ask("runner", "hello", system="you are terse", max_tokens=32)

    sent = captured[0]
    assert sent["url"] == "https://api.minimaxi.com/anthropic/v1/messages"
    assert sent["headers"]["x-api-key"] == "sk-test-minimax"
    assert sent["headers"]["anthropic-version"] == "2023-06-01"
    assert sent["payload"]["system"] == "you are terse"
    assert "system" not in sent["payload"]["messages"][0]


def test_minimax_parse_skips_thinking_blocks(api_key):
    router = ModelRouter(transport=fake_transport([]))
    result = router.ask("runner", "hello", max_tokens=16)
    assert result.text == "PONG"
    assert result.model == "MiniMax-M4"
    assert result.usage["input_tokens"] == 80


def test_missing_key_raises(monkeypatch, tmp_path):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setattr(model_router, "CREDENTIALS", tmp_path / "absent.yaml")
    router = ModelRouter(transport=fake_transport([]))
    with pytest.raises(LlmError) as exc:
        router.ask("architect", "hello")
    assert "DEEPSEEK_API_KEY" in str(exc.value)


def test_http_error_raises_with_status(api_key):
    def transport(url, headers, payload, timeout):
        return 401, {"_raw_error": "unauthorized"}

    router = ModelRouter(transport=transport)
    with pytest.raises(LlmError) as exc:
        router.ask("architect", "hello")
    assert exc.value.status == 401


def test_ask_records_request_and_response(api_key, tmp_path):
    recorder = RunRecorder.create(tmp_path / "runs", label="unit")
    router = ModelRouter(recorder=recorder, transport=fake_transport([]))
    result = router.ask("runner", "把时钟算出来", system="不许算物理题", max_tokens=64)

    assert result.record_path is not None and result.record_path.is_file()
    record = json.loads(result.record_path.read_text(encoding="utf-8"))
    assert record["provider"] == "minimax"
    assert record["role"] == "runner"
    assert record["prompt"] == "把时钟算出来"
    assert record["response_text"] == "PONG"
    assert record["http_status"] == 200
    assert len(record["prompt_sha256"]) == 64
    # 密钥绝不能进记录
    blob = result.record_path.read_text(encoding="utf-8")
    assert "sk-test-minimax" not in blob
    assert "sk-test-deepseek" not in blob

    events = (recorder.run_dir / "events.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert json.loads(events[0])["kind"] == "llm"


def test_record_files_are_numbered_in_order(api_key, tmp_path):
    recorder = RunRecorder.create(tmp_path / "runs", label="unit")
    router = ModelRouter(recorder=recorder, transport=fake_transport([]))
    router.ask("architect", "one", max_tokens=16)
    router.ask("runner", "two", max_tokens=16)
    names = sorted(p.name for p in recorder.llm_dir.glob("*.json"))
    assert names == ["0001-deepseek.json", "0002-minimax.json"]


def test_check_reports_both_vendors(api_key):
    router = ModelRouter(transport=fake_transport([]))
    report = router.check()
    assert set(report) == {"deepseek", "minimax"}
    assert all(v["ok"] for v in report.values())


# ------------------------------------------------------------ 多厂商

def test_local_providers_merge_and_override(monkeypatch, tmp_path):
    local = tmp_path / "providers.json"
    local.write_text(json.dumps({
        "glm": {"protocol": "openai", "endpoint": "https://example.test/v4/chat/completions",
                "key_env": "GLM_API_KEY", "model": "glm-test"},
        "minimax": {"model": "MiniMax-test"},
    }), encoding="utf-8")
    monkeypatch.setattr(model_router, "LOCAL_PROVIDERS", local)

    table = model_router.providers()
    assert table["glm"]["model"] == "glm-test"
    assert table["minimax"]["model"] == "MiniMax-test"      # 本地覆盖
    assert table["minimax"]["protocol"] == "anthropic"      # 其余字段保留
    assert {"deepseek", "minimax", "glm"} <= set(table)


def test_ask_vendor_uses_its_own_endpoint_and_key(monkeypatch, tmp_path):
    local = tmp_path / "providers.json"
    local.write_text(json.dumps({
        "glm": {"protocol": "openai", "endpoint": "https://example.test/v4/chat/completions",
                "key_env": "GLM_API_KEY", "model": "glm-test"},
    }), encoding="utf-8")
    monkeypatch.setattr(model_router, "LOCAL_PROVIDERS", local)
    monkeypatch.setenv("GLM_API_KEY", "sk-test-glm")

    captured = []

    def transport(url, headers, payload, timeout):
        captured.append({"url": url, "headers": headers, "payload": payload})
        return 200, {"model": "glm-test", "choices": [{"message": {"content": "PONG"}}]}

    router = ModelRouter(transport=transport)
    result = router.ask_vendor("glm", "hi", max_tokens=8, temperature=0.0)
    assert captured[0]["url"] == "https://example.test/v4/chat/completions"
    assert captured[0]["headers"]["Authorization"] == "Bearer sk-test-glm"
    assert captured[0]["payload"]["model"] == "glm-test"
    assert result.text == "PONG" and result.provider == "glm"


def test_unknown_vendor_raises():
    with pytest.raises(LlmError):
        model_router.provider_of("no-such-vendor")


def test_provider_missing_field_is_reported(monkeypatch, tmp_path):
    local = tmp_path / "providers.json"
    local.write_text(json.dumps({"kimi": {"protocol": "openai", "endpoint": "https://x.test",
                                          "model": "kimi-test"}}), encoding="utf-8")
    monkeypatch.setattr(model_router, "LOCAL_PROVIDERS", local)
    with pytest.raises(LlmError) as exc:
        model_router.provider_of("kimi")
    assert "key_env" in str(exc.value)


def test_vendor_can_pin_temperature(monkeypatch, tmp_path):
    """Kimi 只接受 temperature=1：写在厂商配置里，调用方传 0 也要被覆盖。"""
    local = tmp_path / "providers.json"
    local.write_text(json.dumps({
        "kimi": {"protocol": "openai", "endpoint": "https://example.test/v1/chat/completions",
                 "key_env": "KIMI_KEY", "model": "kimi-test", "temperature": 1.0},
    }), encoding="utf-8")
    monkeypatch.setattr(model_router, "LOCAL_PROVIDERS", local)
    monkeypatch.setenv("KIMI_KEY", "sk-test-kimi")
    captured = []

    def transport(url, headers, payload, timeout):
        captured.append(payload)
        return 200, {"model": "kimi-test", "choices": [{"message": {"content": "PONG"}}]}

    ModelRouter(transport=transport).ask_vendor("kimi", "hi", max_tokens=8, temperature=0.0)
    assert captured[0]["temperature"] == 1.0


# ------------------------------------------------------------ 并发 / 续跑 / 超时

def test_run_recorder_is_thread_safe(tmp_path):
    """多线程同时 record_llm / record_event：序号不重、文件不冲突、事件不丢。"""
    recorder = RunRecorder.create(tmp_path / "runs", label="unit")
    paths = []
    errors = []
    lock = threading.Lock()

    def worker(index):
        try:
            for j in range(10):
                path = recorder.record_llm({"provider": "deepseek" if j % 2 else "kimi",
                                            "n": index * 10 + j})
                with lock:
                    paths.append(path)
                recorder.record_event("llm", {"i": index, "j": j})
        except Exception as exc:  # pragma: no cover - 只有锁失效才会走到
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(paths) == 80 and len(set(paths)) == 80
    seqs = sorted(int(p.name.split("-", 1)[0]) for p in paths)
    assert seqs == list(range(1, 81))
    ns = sorted(json.loads(p.read_text(encoding="utf-8"))["n"] for p in paths)
    assert ns == list(range(80))
    events = (recorder.run_dir / "events.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(events) == 80
    assert all(json.loads(line)["kind"] == "llm" for line in events)


def test_concurrent_router_asks_write_unique_records(api_key, tmp_path):
    """并发 ask：记录文件名不冲突、response_text 都补写成功、prompt SHA 与 entry 同口径。"""
    recorder = RunRecorder.create(tmp_path / "runs", label="unit")
    router = ModelRouter(recorder=recorder, transport=fake_transport([]))
    results = []
    errors = []
    lock = threading.Lock()

    def worker(index):
        try:
            result = router.ask("architect" if index % 2 == 0 else "runner",
                                f"prompt {index}", max_tokens=8, temperature=0.0)
            with lock:
                results.append(result)
        except Exception as exc:  # pragma: no cover
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(16)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(results) == 16
    paths = [r.record_path for r in results]
    assert all(p is not None and p.is_file() for p in paths)
    assert len(set(paths)) == 16
    assert sorted(int(p.name.split("-", 1)[0]) for p in paths) == list(range(1, 17))
    seen_prompts = set()
    for result in results:
        record = json.loads(result.record_path.read_text(encoding="utf-8"))
        assert record["response_text"] == "PONG"        # _augment_record 并发下也写进去了
        assert record["prompt_sha256"] == model_router.prompt_sha256(None, record["prompt"])
        seen_prompts.add(record["prompt"])
    assert seen_prompts == {f"prompt {i}" for i in range(16)}
    events = (recorder.run_dir / "events.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(events) == 16 and all(json.loads(line)["kind"] == "llm" for line in events)


def test_run_recorder_open_continues_sequence_and_preserves_meta(api_key, tmp_path):
    """续跑同一 run-dir：序号接着旧记录排，旧记录不被覆盖，created_at 保留。"""
    rec1 = RunRecorder.create(tmp_path / "runs", label="unit", extra={"tag": "a"})
    router1 = ModelRouter(recorder=rec1, transport=fake_transport([]))
    router1.ask("architect", "one", max_tokens=8)
    router1.ask("runner", "two", max_tokens=8)
    first_dir = rec1.run_dir
    meta1 = json.loads((first_dir / "run.json").read_text(encoding="utf-8"))
    assert sorted(p.name for p in rec1.llm_dir.glob("*.json")) == \
        ["0001-deepseek.json", "0002-minimax.json"]

    rec2 = RunRecorder.open(first_dir, label="unit", extra={"tag": "b"})
    assert rec2.run_dir == first_dir
    router2 = ModelRouter(recorder=rec2, transport=fake_transport([]))
    result = router2.ask("architect", "three", max_tokens=8)
    assert result.record_path.name == "0003-deepseek.json"
    assert sorted(p.name for p in first_dir.joinpath("llm").glob("*.json")) == \
        ["0001-deepseek.json", "0002-minimax.json", "0003-deepseek.json"]
    # 旧记录内容不被覆盖
    record1 = json.loads((first_dir / "llm" / "0001-deepseek.json").read_text(encoding="utf-8"))
    assert record1["prompt"] == "one"
    meta2 = json.loads((first_dir / "run.json").read_text(encoding="utf-8"))
    assert meta2["created_at"] == meta1["created_at"]
    assert meta2["tag"] == "b" and "resumed_at" in meta2

    # 崩溃留下的序号空洞：从已有最大序号继续，不覆盖 0009
    (first_dir / "llm" / "0009-kimi.json").write_text("{}\n", encoding="utf-8")
    rec3 = RunRecorder.open(first_dir, label="unit")
    router3 = ModelRouter(recorder=rec3, transport=fake_transport([]))
    result3 = router3.ask("runner", "four", max_tokens=8)
    assert result3.record_path.name == "0010-minimax.json"
    assert (first_dir / "llm" / "0009-kimi.json").read_text(encoding="utf-8") == "{}\n"

    # open 一个全新目录也建目录与 llm/，序号从 1 开始
    fresh = RunRecorder.open(tmp_path / "fresh", label="unit")
    assert (fresh.run_dir / "llm").is_dir() and (fresh.run_dir / "run.json").is_file()
    router4 = ModelRouter(recorder=fresh, transport=fake_transport([]))
    assert router4.ask("architect", "x", max_tokens=8).record_path.name == "0001-deepseek.json"


def test_provider_timeout_and_max_tokens_are_read_and_recorded(tmp_path, monkeypatch):
    """provider 配置的 timeout / max_tokens / temperature 真正生效，并落进 llm 记录。"""
    local = tmp_path / "providers.json"
    local.write_text(json.dumps({
        "glm": {"protocol": "openai", "endpoint": "https://example.test/glm",
                "key_env": "GLM_API_KEY", "model": "glm-test"},
        "kimi": {"protocol": "openai", "endpoint": "https://example.test/kimi",
                 "key_env": "MOONSHOT_API_KEY", "model": "kimi-test",
                 "temperature": 1.0, "max_tokens": 4000, "timeout": 180},
        "minimax": {"protocol": "anthropic", "endpoint": "https://example.test/minimax",
                    "key_env": "MINIMAX_CN_API_KEY", "model": "mm-test",
                    "max_tokens": 4096, "timeout": 180},
    }), encoding="utf-8")
    monkeypatch.setattr(model_router, "LOCAL_PROVIDERS", local)
    monkeypatch.setattr(model_router, "CREDENTIALS", tmp_path / "absent.yaml")
    for env in ("DEEPSEEK_API_KEY", "GLM_API_KEY", "MOONSHOT_API_KEY", "MINIMAX_CN_API_KEY"):
        monkeypatch.setenv(env, "sk-test")

    captured = []

    def transport(url, headers, payload, timeout):
        captured.append({"url": url, "payload": payload, "timeout": timeout})
        if "minimax" in url:
            return 200, MINIMAX_OK
        return 200, {"model": payload["model"],
                     "choices": [{"message": {"content": "PONG"}}], "usage": {}}

    recorder = RunRecorder.create(tmp_path / "runs", label="unit")
    router = ModelRouter(recorder=recorder, transport=transport)
    assert [router.timeout_for(v) for v in ("glm", "kimi", "minimax", "deepseek")] == \
        [120.0, 180.0, 180.0, 120.0]

    router.ask_vendor("glm", "hi", max_tokens=1200, temperature=0.0)
    router.ask_vendor("kimi", "hi", max_tokens=4000, temperature=0.0)
    router.ask_vendor("minimax", "hi", max_tokens=4096, temperature=0.0)
    router.ask_vendor("deepseek", "hi", max_tokens=1200, temperature=0.0)
    assert [c["timeout"] for c in captured] == [120.0, 180.0, 180.0, 120.0]
    assert [c["payload"]["max_tokens"] for c in captured] == [1200, 4000, 4096, 1200]
    assert captured[1]["payload"]["temperature"] == 1.0      # Kimi 固定 temperature=1

    records = [json.loads(p.read_text(encoding="utf-8"))
               for p in sorted((recorder.run_dir / "llm").glob("*.json"))]
    assert [r["provider"] for r in records] == ["glm", "kimi", "minimax", "deepseek"]
    assert [r["timeout_s"] for r in records] == [120.0, 180.0, 180.0, 120.0]
    assert [r["max_tokens"] for r in records] == [1200, 4000, 4096, 1200]
    assert [r["temperature"] for r in records] == [0.0, 1.0, 0.0, 0.0]
    assert all(r["prompt_sha256"] == model_router.prompt_sha256(None, "hi") for r in records)


def test_timeout_priority_provider_config_beats_defaults_and_global(tmp_path, monkeypatch):
    local = tmp_path / "providers.json"
    local.write_text(json.dumps({
        "glm": {"protocol": "openai", "endpoint": "https://example.test/glm",
                "key_env": "GLM_API_KEY", "model": "glm-test"},
        "kimi": {"protocol": "openai", "endpoint": "https://example.test/kimi",
                 "key_env": "MOONSHOT_API_KEY", "model": "kimi-test"},
        "minimax": {"protocol": "anthropic", "endpoint": "https://example.test/minimax",
                    "key_env": "MINIMAX_CN_API_KEY", "model": "mm-test", "timeout": 90},
    }), encoding="utf-8")
    monkeypatch.setattr(model_router, "LOCAL_PROVIDERS", local)
    monkeypatch.setattr(model_router, "CREDENTIALS", tmp_path / "absent.yaml")
    for env in ("DEEPSEEK_API_KEY", "GLM_API_KEY", "MOONSHOT_API_KEY", "MINIMAX_CN_API_KEY"):
        monkeypatch.setenv(env, "sk-test")

    router = ModelRouter(timeout=60.0)
    assert router.timeout_for("glm") == 60.0             # 全局默认
    assert router.timeout_for("deepseek") == 60.0
    assert router.timeout_for("kimi") == 180.0           # Kimi 内置默认 180
    assert router.timeout_for("minimax") == 90.0         # provider 配置覆盖内置 180
    assert ModelRouter(vendor_timeouts={"kimi": 200.0}).timeout_for("kimi") == 200.0

    captured = []

    def transport(url, headers, payload, timeout):
        captured.append(timeout)
        if "minimax" in url:
            return 200, MINIMAX_OK
        return 200, {"model": "x", "choices": [{"message": {"content": "PONG"}}]}

    r = ModelRouter(transport=transport, timeout=60.0, vendor_timeouts={"kimi": 200.0})
    r.ask_vendor("kimi", "hi", max_tokens=8)
    r.ask_vendor("minimax", "hi", max_tokens=8)
    r.ask_vendor("glm", "hi", max_tokens=8)
    assert captured == [200.0, 90.0, 60.0]


def test_http_transport_marks_timeouts_for_retry(monkeypatch):
    """传输层超时统一包成 LlmError（带「超时」标记），predict_ledger 才能识别并重试。"""
    def raise_timeout(req, timeout):
        raise TimeoutError("read timed out")

    monkeypatch.setattr(model_router.urllib.request, "urlopen", raise_timeout)
    with pytest.raises(LlmError) as exc:
        model_router.http_transport("https://x.test", {}, {}, 1.0)
    assert exc.value.status is None and "超时" in str(exc.value)

    def raise_url_timeout(req, timeout):
        raise model_router.urllib.error.URLError(TimeoutError("timed out"))

    monkeypatch.setattr(model_router.urllib.request, "urlopen", raise_url_timeout)
    with pytest.raises(LlmError) as exc2:
        model_router.http_transport("https://x.test", {}, {}, 180.0)
    assert "超时" in str(exc2.value) and "180" in str(exc2.value)

    def raise_network(req, timeout):
        raise model_router.urllib.error.URLError("connection refused")

    monkeypatch.setattr(model_router.urllib.request, "urlopen", raise_network)
    with pytest.raises(LlmError) as exc3:
        model_router.http_transport("https://x.test", {}, {}, 1.0)
    assert "网络不可达" in str(exc3.value) and "超时" not in str(exc3.value)
