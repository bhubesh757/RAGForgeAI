"""Secret redaction rules (contracts §4.5)."""

import pytest

from app.observability.redaction import REDACTED, is_secret_key, redact


@pytest.mark.parametrize(
    "key",
    [
        "api_key",
        "API_KEY",
        "apiKey",
        "openai_api_key",
        "secret",
        "client_secret",
        "token",
        "access_token",
        "password",
        "password_hash",
    ],
)
def test_secret_keys_are_detected(key: str) -> None:
    assert is_secret_key(key)


@pytest.mark.parametrize(
    "key", ["max_tokens", "prompt_tokens", "total_tokens", "text", "question", "tokenizer"]
)
def test_benign_keys_are_not_secret(key: str) -> None:
    assert not is_secret_key(key)


def test_redact_is_deep_and_respects_explicit_fields() -> None:
    value = {
        "api_key": "sk-1",
        "nested": [{"access_token": "t"}, {"ok": 1}],
        "credential": "c",
        "max_tokens": 10,
    }
    result = redact(value, ["credential"])
    assert result == {
        "api_key": REDACTED,
        "nested": [{"access_token": REDACTED}, {"ok": 1}],
        "credential": REDACTED,
        "max_tokens": 10,
    }
    assert value["api_key"] == "sk-1"  # original untouched
