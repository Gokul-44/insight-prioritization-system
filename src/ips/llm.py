"""Calls to the open-weight model. Every call is strict JSON, logged, and never shows a key."""
import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from ips.config import LLMConfig

LOW_TOKENS = 2500  # pause before the next call when fewer than this remain in the minute
LIMIT_HEADERS = ("limit_requests", "remaining_requests", "reset_requests",
                 "limit_tokens", "remaining_tokens")


class LLMError(Exception):
    """The model could not give a usable answer. The caller falls back."""

    def __init__(self, message: str, bad_reply: bool = False):
        super().__init__(message)
        self.bad_reply = bad_reply  # this request failed; a smaller one may work


@dataclass(frozen=True)
class Call:
    provider: str
    model: str
    request_id: str = ""
    system_fingerprint: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    cost_usd: float = 0.0  # at list price; a free tier charges nothing


def read_env(path: Path, environ=os.environ) -> dict[str, str]:
    """KEY=VALUE lines from a .env file. Real environment variables win."""
    found = {}
    if Path(path).exists():
        for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.partition("=")
            if sep and value.strip() and not line.lstrip().startswith("#"):
                found[name.strip()] = value.strip().strip("\"'")
    return {**found, **{name: environ[name] for name in found if environ.get(name)}}


def seconds(text: str) -> float:
    """'2m59.5s' or '120ms' or '7' as seconds."""
    units = {"h": 3600, "m": 60, "s": 1, "ms": 0.001, "": 1}
    return sum(float(amount) * units[unit]
               for amount, unit in re.findall(r"([\d.]+)(ms|h|m|s|)", text or ""))


def limits(headers: dict) -> dict:
    """What the provider says is allowed and left, from its response headers."""
    found = {name: headers.get("x-ratelimit-" + name.replace("_", "-")) for name in LIMIT_HEADERS}
    return {name: value for name, value in found.items() if value is not None}


def no_account_ids(text: str) -> str:
    """Error messages name the account. Saved logs and results must not."""
    return re.sub(r"org_\w+", "org_[hidden]", text)


def http_post(url: str, headers: dict, payload: dict, timeout: float):
    request = urllib.request.Request(url, json.dumps(payload).encode(), headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, {k.lower(): v for k, v in response.headers.items()}, \
                response.read().decode()
    except urllib.error.HTTPError as error:
        return error.code, {k.lower(): v for k, v in error.headers.items()}, \
            error.read().decode(errors="replace")


class Client:
    def __init__(self, cfg: LLMConfig, env: dict[str, str], log_path: Path | None = None,
                 transport=http_post, sleep=time.sleep):
        self.cfg, self.env, self.log_path = cfg, env, log_path
        self.transport, self.sleep = transport, sleep
        self.stopped: set[str] = set()  # providers that hit a long limit or refused the key
        self.pause: dict[str, float] = {}
        self.calls: list[dict] = []  # every attempt made by this client

    def providers(self) -> list[str]:
        return [p.name for p in self.cfg.providers
                if self.env.get(p.key_env) and p.name not in self.stopped]

    def ask(self, name: str, purpose: str, system: str, user: str,
            schema: dict) -> tuple[dict, Call]:
        provider = next(p for p in self.cfg.providers if p.name == name)
        headers = {"Authorization": f"Bearer {self.env.get(provider.key_env, '')}",
                   "Content-Type": "application/json", "User-Agent": "ips/0.1"}
        payload = {
            "model": self.cfg.model,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}],
            "temperature": self.cfg.temperature, "seed": self.cfg.seed,
            "max_completion_tokens": self.cfg.max_completion_tokens,
            "response_format": {"type": "json_schema", "json_schema": {
                "name": purpose, "strict": True, "schema": schema}},
            **provider.extra,
        }
        if name == "groq":
            payload["reasoning_effort"] = self.cfg.reasoning_effort
        else:
            payload["reasoning"] = {"effort": self.cfg.reasoning_effort}

        for attempt in range(self.cfg.max_retries + 1):
            if self.pause.get(name):
                self.sleep(self.pause.pop(name))
            started = time.monotonic()
            try:
                status, answered, body = self.transport(
                    provider.url, headers, payload, self.cfg.timeout_seconds)
            except (OSError, TimeoutError) as error:
                self._log(purpose, Call(name, self.cfg.model), f"network: {error}")
                if attempt == self.cfg.max_retries:
                    raise LLMError(f"network error: {error}") from error
                self.pause[name] = 2 ** (attempt + 1)
                continue
            latency = int((time.monotonic() - started) * 1000)
            if status == 429:
                wait = seconds(answered.get("retry-after", "")) or 10.0
                self._log(purpose, Call(name, self.cfg.model),
                          f"429, wait {wait:.0f}s: {no_account_ids(body)[:300]}", answered)
                if wait > self.cfg.longest_wait_seconds or attempt == self.cfg.max_retries:
                    self.stopped.add(name)
                    raise LLMError(f"{name}: rate limit reached")
                self.pause[name] = wait
                continue
            if status != 200:
                self._log(purpose, Call(name, self.cfg.model, latency_ms=latency),
                          f"HTTP {status}: {no_account_ids(body)[:200]}", answered)
                if status >= 500 and attempt < self.cfg.max_retries:
                    self.pause[name] = 2 ** (attempt + 1)
                    continue
                if status in (401, 403):
                    self.stopped.add(name)
                raise LLMError(f"{name}: HTTP {status}", bad_reply=status == 400)
            return self._read(name, purpose, answered, body, latency)
        raise LLMError(f"{name}: no answer")

    def _read(self, name, purpose, headers, body, latency):
        try:
            answer = json.loads(body)
            data = json.loads(answer["choices"][0]["message"]["content"])
            usage = answer.get("usage", {})
        except (ValueError, KeyError, IndexError, TypeError) as error:
            self._log(purpose, Call(name, self.cfg.model, latency_ms=latency), "unreadable answer")
            raise LLMError(f"{name}: unreadable answer", bad_reply=True) from error
        sent, got = usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        price = self.cfg.price_per_million_tokens
        call = Call(name, self.cfg.model, str(answer.get("id", "")),
                    str(answer.get("system_fingerprint", "")), sent, got, latency,
                    (sent * price["input"] + got * price["output"]) / 1e6)
        self._log(purpose, call, "", headers)
        remaining = headers.get("x-ratelimit-remaining-tokens")
        if remaining is not None and float(remaining) < LOW_TOKENS:
            reset = seconds(headers.get("x-ratelimit-reset-tokens", ""))
            self.pause[name] = min(reset, self.cfg.longest_wait_seconds)
        return data, call

    def _log(self, purpose: str, call: Call, error: str, headers: dict | None = None) -> None:
        line = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "purpose": purpose, "error": error, **asdict(call)}
        if found := limits(headers or {}):
            line["limits"] = found
        self.calls.append(line)
        if self.log_path is None:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(line) + "\n")
