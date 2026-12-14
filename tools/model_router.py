#!/usr/bin/env python3
"""model_router —— 双厂商模型路由：DeepSeek（OpenAI 兼容）+ MiniMax（Anthropic 兼容）。

为什么要自己写：dsh-model-router 在本机 DSH 0.2.2-rc.3 上会打断子代理委派，且不提供
MiniMax 路由（见 README 5.4）。这里只做一件事——把"哪个角色用哪家模型"变成可复现的
代码，而不是一段承诺。

三条纪律：
  1. 模型不算物理题。本模块只负责文字/代码往返；任何频率、时序、体积都必须来自 tools/。
  2. 每次调用都落盘：请求、响应、用量、耗时、HTTP 状态。密钥永不入库。
  3. 记录里带 prompt / messages 的 SHA-256，改一个字就能看出来。

两种调用形态：
  * ask()       —— 单轮问答（两个厂商都支持）
  * converse()  —— 多轮 + 工具调用（工具循环目前只走 MiniMax 的 Anthropic 接口，
                   这正是 runner 角色的职责；DeepSeek 侧遇到工具块会明确拒绝，
                   而不是悄悄降级。）

用法：
    python tools/model_router.py --check
    python tools/model_router.py --role architect --prompt "..." --run runs/_scratch
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

REPO = Path(__file__).resolve().parent.parent

# ------------------------------------------------------------------ 角色与厂商

#: 角色表是迁移流程的路由真相：哪个角色用哪家。加角色加这里，别在调用点写厂商名。
ROLES: dict[str, dict[str, str]] = {
    # 结构化判断与方案：DeepSeek 负责读约束与判定，产出迁移方案（严格 JSON）。
    "architect": {"provider": "deepseek", "model": "deepseek-flash"},
    # 长链路：MiniMax 强在长程工具调用，负责按步骤执行核算并把结果组织成报告。
    "runner": {"provider": "minimax", "model": "MiniMax-M4"},
}

#: 内置厂商。字段：protocol=openai|anthropic；endpoint=完整 URL；key_env=密钥名；model=模型名。
#: 新增厂商不写进代码：放 providers.local.json（默认在 ~/.dsh/，不进 git），或加在这里并附实测记录。
PROVIDERS: dict[str, dict[str, str]] = {
    "deepseek": {"protocol": "openai",
                 "endpoint": "https://api.deepseek.com/chat/completions",
                 "key_env": "DEEPSEEK_API_KEY", "model": "deepseek-flash"},
    "minimax": {"protocol": "anthropic",
                "endpoint": "https://api.minimaxi.com/anthropic/v1/messages",
                "key_env": "MINIMAX_CN_API_KEY", "model": "MiniMax-M4"},
}

#: 本地厂商配置：默认 ~/.dsh/providers.local.json，可用 DSH_MG_PROVIDERS 指向别处（测试用）。
LOCAL_PROVIDERS = Path(os.environ.get("DSH_MG_PROVIDERS") or (Path.home() / ".dsh" / "providers.local.json"))

CREDENTIALS = Path.home() / ".dsh" / ".credentials.yaml"

#: 思考型模型（Kimi / MiniMax）单次调用更慢，默认总超时上限给 180 s；其余 120 s。
#: 优先级：provider 配置里的 timeout > 这里 > ModelRouter(timeout=...)。
DEFAULT_TIMEOUT = 120.0
VENDOR_TIMEOUTS: dict[str, float] = {"kimi": 180.0, "minimax": 180.0}


def providers() -> dict[str, dict[str, str]]:
    """内置厂商 + 本地配置；同名时本地覆盖内置（换模型名不用改代码）。"""
    merged = {name: dict(conf) for name, conf in PROVIDERS.items()}
    if LOCAL_PROVIDERS.is_file():
        try:
            local = json.loads(LOCAL_PROVIDERS.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise LlmError("config", f"{LOCAL_PROVIDERS} 不是合法 JSON：{exc}")
        if not isinstance(local, dict):
            raise LlmError("config", f"{LOCAL_PROVIDERS} 顶层必须是对象")
        for name, conf in local.items():
            if not isinstance(conf, dict):
                raise LlmError("config", f"厂商 {name} 的配置不是对象")
            merged[name] = {**merged.get(name, {}), **conf}
    return merged


def provider_of(name: str) -> dict[str, str]:
    table = providers()
    if name not in table:
        raise LlmError(name, f"未配置的厂商：{name}（已配置：{', '.join(sorted(table))}）")
    conf = table[name]
    for field in ("protocol", "endpoint", "key_env", "model"):
        if not conf.get(field):
            raise LlmError(name, f"厂商 {name} 缺少字段 {field}（检查 {LOCAL_PROVIDERS}）")
    if conf["protocol"] not in ("openai", "anthropic"):
        raise LlmError(name, f"厂商 {name} 的 protocol 只认 openai / anthropic")
    return conf


class LlmError(RuntimeError):
    """一次调用失败。带上状态码与响应体，便于复现时定位到底是哪一侧的问题。"""

    def __init__(self, provider: str, message: str, status: int | None = None, body: str | None = None):
        super().__init__(f"[{provider}] {message}")
        self.provider = provider
        self.status = status
        self.body = body


# ------------------------------------------------------------------ 密钥

def load_api_key(env_name: str) -> str:
    """按密钥名取值：环境变量优先，其次 DSH 凭据库（只读 refs 段，不碰其它记录）。"""
    value = os.environ.get(env_name)
    if value:
        return value.strip()

    if CREDENTIALS.is_file():
        # 只解析形如 "  KEY: value" 的 refs 行；不引入 YAML 依赖，也不读其它段。
        for line in CREDENTIALS.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if stripped.startswith(env_name + ":"):
                candidate = stripped.split(":", 1)[1].strip()
                if candidate:
                    return candidate
    raise LlmError(env_name, f"缺少密钥：环境变量 {env_name} 未设置，且 {CREDENTIALS} 的 refs 段里没有它")


# ------------------------------------------------------------------ 传输层

Transport = Callable[[str, dict[str, str], dict[str, Any], float], tuple[int, dict[str, Any]]]


def http_transport(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float) -> tuple[int, dict[str, Any]]:
    """默认传输：urllib，不引第三方依赖。测试里换成假传输即可离线跑。"""
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, {"_raw_error": body}
    except (TimeoutError, socket.timeout) as exc:
        # 超时单独标记：predict_ledger 会重试，且要能和 4xx 区分开。
        raise LlmError("transport", f"超时（{timeout}s）：{exc}") from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise LlmError("transport", f"超时（{timeout}s）：{exc.reason}") from exc
        raise LlmError("transport", f"网络不可达：{exc.reason}") from exc


# ------------------------------------------------------------------ 运行记录

@dataclass
class RunRecorder:
    """一次运行的落盘目录。llm/ 放模型往返，events.jsonl 放工具与判定事件。

    并发调用安全：序号分配、记录写入、事件追加都在同一把可重入锁里完成，
    保证多线程调用时文件名不冲突、events.jsonl 不交错。
    """

    root: Path
    label: str
    run_dir: Path = field(init=False)
    _seq: int = field(init=False, default=0)
    _lock: threading.RLock = field(init=False, default_factory=threading.RLock, repr=False, compare=False)

    @classmethod
    def create(cls, root: Path, label: str, extra: dict[str, Any] | None = None) -> "RunRecorder":
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        safe_label = "".join(c if c.isalnum() or c in "-_" else "-" for c in label)[:40] or "run"
        run_dir = root / f"{stamp}-{safe_label}"
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "llm").mkdir(exist_ok=True)
        rec = cls(root=root, label=label)
        rec.run_dir = run_dir
        rec.write_meta(extra or {})
        return rec

    @classmethod
    def open(cls, run_dir: Path, label: str, extra: dict[str, Any] | None = None) -> "RunRecorder":
        """打开指定目录（断点续跑用）：不新建时间戳目录；已有 run.json 时保留 created_at。"""
        run_dir = Path(run_dir)
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "llm").mkdir(exist_ok=True)
        rec = cls(root=run_dir.parent, label=label)
        rec.run_dir = run_dir
        # 续跑时序号接着已有 llm 记录往下排，避免新记录覆盖旧记录（0001-xxx.json）。
        max_seq = 0
        for path in (run_dir / "llm").glob("*.json"):
            match = re.match(r"^(\d+)-", path.name)
            if match:
                max_seq = max(max_seq, int(match.group(1)))
        rec._seq = max_seq
        meta_path = run_dir / "run.json"
        existing: dict[str, Any] = {}
        if meta_path.is_file():
            try:
                loaded = json.loads(meta_path.read_text(encoding="utf-8"))
                existing = loaded if isinstance(loaded, dict) else {}
            except (OSError, json.JSONDecodeError):
                existing = {}
        merged: dict[str, Any] = {**existing, **(extra or {})}
        if existing.get("created_at"):
            merged["created_at"] = existing["created_at"]
        if existing:
            merged["resumed_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        merged["label"] = label
        rec.write_meta(merged)
        return rec

    @property
    def llm_dir(self) -> Path:
        return self.run_dir / "llm"

    def _next_seq(self) -> int:
        with self._lock:
            self._seq += 1
            return self._seq

    def write_meta(self, extra: dict[str, Any]) -> None:
        meta = {
            "label": self.label,
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "cwd": str(REPO),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "argv": sys.argv,
            **extra,
        }
        with self._lock:
            (self.run_dir / "run.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    def record_llm(self, record: dict[str, Any]) -> Path:
        with self._lock:
            seq = self._next_seq()
            path = self.llm_dir / f"{seq:04d}-{record['provider']}.json"
            path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
            return path

    def record_event(self, kind: str, data: dict[str, Any]) -> None:
        line = {
            "time": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "kind": kind,
            "data": data,
        }
        with self._lock:
            with (self.run_dir / "events.jsonl").open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(line, ensure_ascii=False) + "\n")

    def write_artifact(self, name: str, obj: Any) -> Path:
        path = self.run_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
        with self._lock:
            path.write_text(text, encoding="utf-8", newline="\n")
        return path


# ------------------------------------------------------------------ 结果

@dataclass
class LlmResult:
    text: str
    provider: str
    model: str
    usage: dict[str, Any]
    latency_ms: int
    record_path: Path | None = None
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class ConverseResult:
    """多轮调用的返回值。blocks 保留原始内容块，供工具循环解析。"""

    text: str
    blocks: list[dict[str, Any]]
    stop_reason: str | None
    provider: str
    model: str
    usage: dict[str, Any]
    latency_ms: int
    record_path: Path | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


def _sha256(parts: list[str]) -> str:
    h = hashlib.sha256()
    for part in parts:
        h.update(part.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


def prompt_sha256(system: str | None, prompt: str) -> str:
    """题面指纹：system + user，与落盘记录里的 prompt_sha256 同一口径。"""
    return _sha256([system or "", prompt])


class ModelRouter:
    """按角色路由到不同厂商。没有记录器时照常调用，只是不留痕。"""

    def __init__(self, recorder: RunRecorder | None = None, transport: Transport | None = None,
                 timeout: float = DEFAULT_TIMEOUT, vendor_timeouts: dict[str, float] | None = None):
        self.recorder = recorder
        self.transport = transport or http_transport
        self.timeout = float(timeout)
        self.vendor_timeouts: dict[str, float] = {k: float(v) for k, v in VENDOR_TIMEOUTS.items()}
        for vendor, value in (vendor_timeouts or {}).items():
            self.vendor_timeouts[vendor] = float(value)

    def timeout_for(self, vendor: str, conf: dict[str, Any] | None = None) -> float:
        """该厂商本次调用的总超时（秒）：provider 配置 > 厂商默认 > 全局默认。"""
        conf = conf if conf is not None else provider_of(vendor)
        if conf.get("timeout") is not None:
            return float(conf["timeout"])
        if vendor in self.vendor_timeouts:
            return self.vendor_timeouts[vendor]
        return self.timeout

    # ---- 单轮

    def ask(self, role: str, prompt: str, *, system: str | None = None,
            max_tokens: int = 2048, temperature: float = 0.2,
            extra_body: dict[str, Any] | None = None) -> LlmResult:
        return self.ask_vendor(ROLES[role]["provider"], prompt, system=system, max_tokens=max_tokens,
                               temperature=temperature, extra_body=extra_body, role=role)

    def ask_vendor(self, vendor: str, prompt: str, *, system: str | None = None,
                   max_tokens: int = 2048, temperature: float = 0.2,
                   extra_body: dict[str, Any] | None = None, role: str | None = None) -> LlmResult:
        """按厂商名调用；角色只是 ask() 的便利层。"""
        conf = provider_of(vendor)
        # 有的厂商只接受固定 temperature（例如 Kimi 只认 1）；写在厂商配置里就照它。
        if conf.get("temperature") is not None:
            temperature = float(conf["temperature"])
        payload = self._build_ask_payload(conf["protocol"], conf["model"], prompt, system,
                                          max_tokens, temperature)
        if extra_body:
            payload.update(extra_body)
        result = self._dispatch(vendor, conf, payload, role=role,
                                record_extra={"prompt": prompt, "system": system,
                                              "prompt_sha256": prompt_sha256(system, prompt)})
        text, usage = self._parse_text(conf["protocol"], result["body"])
        self._augment_record(result["record_path"], {"response_text": text})
        return LlmResult(text=text, provider=vendor, model=result["body"].get("model") or conf["model"],
                         usage=usage, latency_ms=result["latency_ms"], record_path=result["record_path"],
                         raw=result["body"])

    # ---- 多轮 + 工具

    def converse(self, role: str, messages: list[dict[str, Any]], *, system: str | None = None,
                 tools: list[dict[str, Any]] | None = None, max_tokens: int = 4096,
                 temperature: float = 0.2) -> ConverseResult:
        provider = self._provider_of(role)
        conf = provider_of(provider)
        if conf["protocol"] != "anthropic":
            raise LlmError(provider, "工具循环只走 Anthropic messages 接口（MiniMax）；"
                                     "OpenAI 兼容厂商请用 ask() 或 converse_openai()，不要静默降级")
        payload: dict[str, Any] = {
            "model": self._model_of(role),
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": messages,
        }
        if system:
            payload["system"] = system
        if tools:
            payload["tools"] = tools

        result = self._dispatch(provider, conf, payload, role=role,
                                record_extra={"messages": messages, "system": system, "tools": tools,
                                              "messages_sha256": _sha256(
                                                  [system or "", json.dumps(messages, ensure_ascii=False, sort_keys=True),
                                                   json.dumps(tools or [], ensure_ascii=False, sort_keys=True)])})
        body = result["body"]
        blocks = body.get("content") or []
        if not isinstance(blocks, list):
            raise LlmError(provider, "响应里没有 content 数组", body=json.dumps(body)[:800])
        text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")
        self._augment_record(result["record_path"], {"response_text": text, "stop_reason": body.get("stop_reason")})
        return ConverseResult(text=text, blocks=[b for b in blocks if isinstance(b, dict)],
                              stop_reason=body.get("stop_reason"), provider=provider,
                              model=body.get("model") or conf["model"], usage=body.get("usage", {}),
                              latency_ms=result["latency_ms"], record_path=result["record_path"])

    def converse_openai(self, role: str, messages: list[dict[str, Any]], *, system: str | None = None,
                        tools: list[dict[str, Any]] | None = None, max_tokens: int = 4096,
                        temperature: float = 0.2) -> ConverseResult:
        """OpenAI 兼容接口的多轮调用（DeepSeek 侧用）。工具用 OpenAI 的 function 格式。

        和 converse() 分开是因为两家的工具协议不同：Anthropic 用 content blocks，
        OpenAI 用 message.tool_calls + role=tool。硬揉成一个函数只会两边都别扭。
        """
        provider = self._provider_of(role)
        conf = provider_of(provider)
        if conf["protocol"] != "openai":
            raise LlmError(provider, "converse_openai 只用于 OpenAI 兼容厂商；Anthropic 接口请用 converse()")

        full_messages: list[dict[str, Any]] = []
        if system:
            full_messages.append({"role": "system", "content": system})
        full_messages.extend(messages)

        payload: dict[str, Any] = {
            "model": self._model_of(role),
            "messages": full_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools

        result = self._dispatch(provider, conf, payload, role=role,
                                record_extra={"messages": messages, "system": system, "tools": tools,
                                              "messages_sha256": _sha256(
                                                  [system or "", json.dumps(messages, ensure_ascii=False, sort_keys=True),
                                                   json.dumps(tools or [], ensure_ascii=False, sort_keys=True)])})
        body = result["body"]
        try:
            message = body["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LlmError(provider, f"响应结构异常：{exc}", body=json.dumps(body)[:800]) from exc

        text = message.get("content") or ""
        calls = message.get("tool_calls") or []
        self._augment_record(result["record_path"], {"response_text": text, "tool_calls": calls})
        return ConverseResult(text=text, blocks=[], stop_reason=message.get("finish_reason"),
                              provider=provider, model=body.get("model") or conf["model"],
                              usage=body.get("usage", {}), latency_ms=result["latency_ms"],
                              record_path=result["record_path"], tool_calls=calls)

    def check(self, vendors: list[str] | None = None) -> dict[str, Any]:
        """给每个厂商发一句 PONG，确认密钥、网络、模型名都对。不写记录。"""
        out: dict[str, Any] = {}
        for vendor in (vendors or sorted(providers())):
            try:
                # 64 而不是 16：思考型模型（Kimi/GLM 的思考档）会先用掉十几个 token。
                r = self.ask_vendor(vendor, "Reply with exactly: PONG", max_tokens=64, temperature=0.0)
                text = r.text.strip()
                out[vendor] = {"ok": bool(text), "model": r.model, "text": text[:40],
                               "latency_ms": r.latency_ms, "usage": r.usage}
                if not text:
                    out[vendor]["note"] = "响应为空：思考吃掉了 max_tokens"
            except LlmError as exc:
                out[vendor] = {"ok": False, "error": str(exc)}
        return out

    # ---- 内部

    def _provider_of(self, role: str) -> str:
        if role not in ROLES:
            raise ValueError(f"未知角色 {role}，可选：{', '.join(ROLES)}")
        return ROLES[role]["provider"]

    def _model_of(self, role: str) -> str:
        provider = self._provider_of(role)
        return os.environ.get(f"DSH_MG_{provider.upper()}_MODEL", ROLES[role]["model"])

    def _build_ask_payload(self, protocol: str, model: str, prompt: str, system: str | None,
                           max_tokens: int, temperature: float) -> dict[str, Any]:
        if protocol == "openai":
            messages: list[dict[str, str]] = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})
            return {"model": model, "messages": messages, "max_tokens": max_tokens,
                    "temperature": temperature, "stream": False}
        if protocol == "anthropic":
            payload: dict[str, Any] = {
                "model": model,
                "max_tokens": max_tokens,
                "temperature": temperature,
                "messages": [{"role": "user", "content": prompt}],
            }
            if system:
                payload["system"] = system
            return payload
        raise LlmError(protocol, "未实现的协议（只认 openai / anthropic）")

    def _dispatch(self, vendor: str, conf: dict[str, str], payload: dict[str, Any],
                  role: str | None = None, record_extra: dict[str, Any] | None = None) -> dict[str, Any]:
        key = load_api_key(conf["key_env"])
        headers = self._headers(conf["protocol"], key)
        timeout = self.timeout_for(vendor, conf)

        started = time.time()
        status, body = self.transport(conf["endpoint"], headers, payload, timeout)
        latency_ms = int((time.time() - started) * 1000)
        if status >= 400:
            raise LlmError(vendor, f"HTTP {status}", status=status,
                           body=json.dumps(body, ensure_ascii=False)[:2000])

        record_path = None
        if self.recorder is not None:
            record = {
                "provider": vendor,
                "role": role,
                "model_requested": conf["model"],
                "model_returned": body.get("model"),
                "endpoint": conf["endpoint"],
                "response_raw": body,
                "usage": body.get("usage", {}),
                "latency_ms": latency_ms,
                "http_status": status,
                "timeout_s": timeout,
                "max_tokens": payload.get("max_tokens"),
                "temperature": payload.get("temperature"),
                "started_at": dt.datetime.fromtimestamp(started, dt.timezone.utc).isoformat(timespec="seconds"),
                **(record_extra or {}),
            }
            record_path = self.recorder.record_llm(record)
            self.recorder.record_event("llm", {
                "role": role, "provider": vendor, "model": body.get("model"),
                "usage": body.get("usage", {}), "latency_ms": latency_ms,
                "record": record_path.name,
            })

        return {"provider": vendor, "body": body, "latency_ms": latency_ms,
                "record_path": record_path}

    def _augment_record(self, path: Path | None, extra: dict[str, Any]) -> None:
        """把解析后的文本补进已写的记录。解析失败时记录仍保留原始响应，便于排查。"""
        if path is None or not path.is_file():
            return
        lock = getattr(self.recorder, "_lock", None)
        if lock is None:
            lock = threading.RLock()
        with lock:
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return
            record.update(extra)
            path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    @staticmethod
    def _headers(protocol: str, key: str) -> dict[str, str]:
        if protocol == "openai":
            return {"Authorization": f"Bearer {key}"}
        if protocol == "anthropic":
            return {"x-api-key": key, "anthropic-version": "2023-06-01"}
        raise LlmError(protocol, "未实现的协议（只认 openai / anthropic）")

    @staticmethod
    def _parse_text(protocol: str, body: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        if protocol == "openai":
            try:
                text = body["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError, TypeError) as exc:
                raise LlmError(protocol, f"响应结构异常：{exc}", body=json.dumps(body)[:800]) from exc
            return text, body.get("usage", {})

        if protocol == "anthropic":
            blocks = body.get("content")
            if not isinstance(blocks, list):
                raise LlmError(protocol, "响应里没有 content 数组", body=json.dumps(body)[:800])
            text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")
            return text, body.get("usage", {})

        raise LlmError(protocol, "未实现的协议（只认 openai / anthropic）")


# ------------------------------------------------------------------ 命令行

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="模型路由：角色/厂商 → 协议、端点、密钥、模型")
    ap.add_argument("--check", action="store_true", help="给已配置厂商各发一句，确认可用")
    ap.add_argument("--list", action="store_true", help="列出已配置厂商")
    ap.add_argument("--vendors", default=None, help="只测这些厂商，逗号分隔")
    ap.add_argument("--role", choices=sorted(ROLES), help="按角色调用")
    ap.add_argument("--vendor", default=None, help="按厂商名调用（绕过角色表）")
    ap.add_argument("--prompt", help="用户消息")
    ap.add_argument("--system", default=None)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--run", default=None, help="运行记录根目录；给了就落盘")
    args = ap.parse_args(argv)

    recorder = None
    if args.run:
        recorder = RunRecorder.create(Path(args.run), label="model-router-cli")
        print(f"记录目录：{recorder.run_dir}")
    router = ModelRouter(recorder=recorder)

    if args.list:
        table = providers()
        for name in sorted(table):
            conf = table[name]
            print(f"{name:<12} {conf.get('protocol', '?'):<10} {conf.get('model', '?'):<28} {conf.get('endpoint', '?')}")
        return 0

    if args.check:
        wanted = [x.strip() for x in args.vendors.split(",") if x.strip()] if args.vendors else None
        report = router.check(wanted)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if all(v.get("ok") for v in report.values()) else 1

    if not args.prompt or not (args.role or args.vendor):
        ap.error("要么 --check / --list，要么给 --prompt 加 --role 或 --vendor")

    if args.vendor:
        result = router.ask_vendor(args.vendor, args.prompt, system=args.system, max_tokens=args.max_tokens)
    else:
        result = router.ask(args.role, args.prompt, system=args.system, max_tokens=args.max_tokens)
    print(result.text)
    print(f"\n--- {result.provider}/{result.model}  {result.latency_ms}ms  "
          f"usage={json.dumps(result.usage, ensure_ascii=False)}", file=sys.stderr)
    if result.record_path:
        print(f"--- 记录：{result.record_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
