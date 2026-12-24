"""Settings that only matter once the app is deployed."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.auth_helpers import SECRET


def hosts(settings: Settings, host: str) -> int:
    client = TestClient(create_app(settings.model_copy(update={"allowed_hosts": ["api.example.com"]})))
    return client.get("/api/health", headers={"Host": host}).status_code


def test_the_health_check_works_by_loopback_but_other_hosts_stay_blocked(settings):
    assert hosts(settings, "api.example.com") == 200
    assert hosts(settings, "127.0.0.1:8000") == 200  # the Docker health check
    assert hosts(settings, "localhost") == 200
    assert hosts(settings, "evil.example") == 400


def test_limits_are_strict_in_production_and_relaxed_while_developing():
    production = Settings(_env_file=None, environment="production", auth_jwt_secret=SECRET)
    assert (production.chat_daily_quota, production.demo_chat_daily_per_ip) == (30, 10)
    assert production.demo_rate_limit_per_minute == 60
    development = Settings(_env_file=None, environment="development")
    assert development.chat_daily_quota > 500 and development.demo_chat_daily_per_ip > 500


def test_limits_set_explicitly_are_kept_even_in_development():
    settings = Settings(_env_file=None, environment="development", chat_daily_quota=3)
    assert settings.chat_daily_quota == 3


# --- the database address pasted from Supabase ---------------------------------------


def database(url: str) -> str:
    return Settings(_env_file=None, database_url=url).sqlalchemy_url


def test_special_characters_in_the_password_are_handled():
    expected = "postgresql+psycopg://postgres.abcd:Alif%402912%2A%23%2F%3A@aws-0-ap.pooler.supabase.com:6543/postgres"
    for typed in (
        "postgresql://postgres.abcd:Alif@2912*#/:@aws-0-ap.pooler.supabase.com:6543/postgres",  # raw, even with @
        "postgres://postgres.abcd:Alif%402912%2A%23%2F%3A@aws-0-ap.pooler.supabase.com:6543/postgres",  # already encoded
        "postgresql://postgres.abcd:[Alif@2912*#/:]@aws-0-ap.pooler.supabase.com:6543/postgres",  # brackets kept by mistake
    ):
        assert database(typed) == expected


def test_a_normal_address_and_other_databases_are_left_alone():
    assert database("postgresql://u:p@h:6543/postgres") == "postgresql+psycopg://u:p@h:6543/postgres"
    assert database("sqlite:///data/app.db") == "sqlite:///data/app.db"
    assert database("postgresql://postgres:@/postgres?host=/tmp/socket").endswith("@/postgres?host=/tmp/socket")


def test_a_broken_address_gets_a_clear_message_and_never_prints_the_password():
    from pydantic import ValidationError

    for broken in ("postgresql://postgres:Alif2912*", "postgresql://aws-0-ap.pooler.supabase.com:Alif2912*/postgres"):
        with pytest.raises(ValidationError) as caught:
            Settings(_env_file=None, database_url=broken)
        shown = str(caught.value)
        assert "Alif2912" not in shown  # the secret stays out of the logs
        assert "DATABASE_URL" in shown and ("incomplete" in shown or "malformed" in shown)
