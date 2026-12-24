"""The API client: keys, retries on rate limits and the call log. No network here."""
import json

import pytest

from ips.config import load_llm_config
from ips.llm import Client, LLMError, read_env, seconds

ANSWER = {"labels": [{"n": 1, "level": 2}]}


def reply(status=200, headers=None, data=ANSWER):
    body = {"id": "req-1", "system_fingerprint": "fp-1",
            "choices": [{"message": {"content": json.dumps(data)}}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 100}}
    return status, headers or {}, json.dumps(body)


def client(tmp_path, *replies, env=None, waits=None):
    queue, sent = list(replies), []

    def transport(url, headers, payload, timeout):
        sent.append((url, headers, payload))
        return queue.pop(0)

    made = Client(load_llm_config(), env if env is not None else {"GROQ_API_KEY": "secret"},
                  log_path=tmp_path / "calls.jsonl", transport=transport,
                  sleep=(waits if waits is not None else []).append)
    made.sent = sent
    return made


def ask(made):
    return made.ask("groq", "severity", "rules", '{"messages": []}', {"type": "object"})


def test_only_providers_with_a_key_are_offered(tmp_path):
    assert client(tmp_path).providers() == ["groq"]
    assert client(tmp_path, env={}).providers() == []


def test_request_is_strict_and_repeatable(tmp_path):
    made = client(tmp_path, reply())
    data, call = ask(made)
    payload = made.sent[0][2]
    assert data == ANSWER
    assert payload["temperature"] == 0 and payload["seed"] == 2026
    assert payload["response_format"]["json_schema"]["strict"] is True
    assert call.cost_usd == pytest.approx((1000 * 0.33 + 100 * 0.71) / 1e6)


def test_call_log_records_the_call_but_never_the_key(tmp_path):
    ask(client(tmp_path, reply()))
    log = (tmp_path / "calls.jsonl").read_text(encoding="utf-8")
    assert "req-1" in log and "fp-1" in log and "secret" not in log


def test_waits_and_retries_when_rate_limited(tmp_path):
    waits = []
    made = client(tmp_path, reply(429, {"retry-after": "7"}), reply(), waits=waits)
    assert ask(made)[0] == ANSWER
    assert waits == [7.0]


def test_gives_up_when_the_wait_is_too_long(tmp_path):
    made = client(tmp_path, reply(429, {"retry-after": "3600"}))
    with pytest.raises(LLMError, match="limit"):
        ask(made)
    assert made.providers() == []  # do not try again in this run


def test_slows_down_when_few_tokens_are_left(tmp_path):
    waits = []
    low = {"x-ratelimit-remaining-tokens": "500", "x-ratelimit-reset-tokens": "12.5s"}
    made = client(tmp_path, reply(headers=low), reply(), waits=waits)
    ask(made)
    ask(made)
    assert waits == [12.5]


def test_errors_are_reported(tmp_path):
    with pytest.raises(LLMError, match="401"):
        ask(client(tmp_path, (401, {}, "nope")))
    with pytest.raises(LLMError):
        ask(client(tmp_path, (200, {}, "not json")))


def test_durations_and_env_file(tmp_path):
    assert seconds("7.66s") == pytest.approx(7.66)
    assert seconds("2m59.5s") == pytest.approx(179.5)
    assert seconds("120ms") == pytest.approx(0.12)
    env = tmp_path / ".env"
    env.write_text("# note\nGROQ_API_KEY= abc \nEMPTY=\n", encoding="utf-8")
    assert read_env(env, {}) == {"GROQ_API_KEY": "abc"}
    assert read_env(env, {"GROQ_API_KEY": "outer"}) == {"GROQ_API_KEY": "outer"}


def test_server_and_network_errors_are_tried_again(tmp_path):
    waits = []
    made = client(tmp_path, (503, {}, "busy"), reply(), waits=waits)
    ask(made)
    assert waits == [2]


def test_a_server_error_that_does_not_go_away_is_reported(tmp_path):
    waits = []
    failures = [(500, {}, "down")] * 4
    with pytest.raises(LLMError, match="500"):
        ask(client(tmp_path, *failures, waits=waits))
    assert waits == [2, 4, 8]


def test_call_log_records_the_limits_the_provider_reports(tmp_path):
    limits = {"x-ratelimit-limit-requests": "1000", "x-ratelimit-remaining-requests": "999",
              "x-ratelimit-limit-tokens": "8000", "x-ratelimit-remaining-tokens": "6800"}
    made = client(tmp_path, reply(headers=limits))
    ask(made)
    assert made.calls[-1]["limits"] == {"limit_requests": "1000", "remaining_requests": "999",
                                        "limit_tokens": "8000", "remaining_tokens": "6800"}


def test_a_rate_limit_message_is_kept_without_the_account_id(tmp_path):
    body = json.dumps({"error": {"message": "Rate limit reached in organization `org_abc123XYZ` "
                                            "on tokens per day (TPD): Limit 200000"}})
    made = client(tmp_path, (429, {"retry-after": "3600"}, body))
    with pytest.raises(LLMError):
        ask(made)
    assert "tokens per day (TPD): Limit 200000" in made.calls[-1]["error"]
    assert "org_abc123XYZ" not in (tmp_path / "calls.jsonl").read_text(encoding="utf-8")
