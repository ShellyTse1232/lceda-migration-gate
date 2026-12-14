"""model_router 的离线测试。

这里不联网：传输层换成假函数，返回的是夹具，不是真实调用。
真实调用由 python tools/model_router.py --check 负责，输出会进 runs/。
"""

import json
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
