import json
import logging

import pytest

from app.core.config import Settings
from app.core.logging import JsonFormatter

SECRET_VARS = ("GROQ_API_KEY", "DATABASE_URL", "QDRANT_URL", "QDRANT_API_KEY")


def test_runs_without_any_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in SECRET_VARS:
        monkeypatch.delenv(name, raising=False)

    settings = Settings(_env_file=None)

    assert settings.groq_api_key is None
    assert settings.database_url is None


def test_secrets_are_masked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "dummy-value-for-test")

    settings = Settings(_env_file=None)

    assert "dummy-value-for-test" not in repr(settings)
    assert "dummy-value-for-test" not in settings.model_dump_json()


def test_cors_origins_accept_comma_separated_string(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "http://a.test/, http://b.test")

    assert Settings(_env_file=None).cors_origins == ["http://a.test", "http://b.test"]


def test_json_formatter_includes_extra_fields() -> None:
    record = logging.makeLogRecord({"msg": "hello", "request_id": "abc"})

    payload = json.loads(JsonFormatter().format(record))

    assert payload["message"] == "hello"
    assert payload["request_id"] == "abc"
