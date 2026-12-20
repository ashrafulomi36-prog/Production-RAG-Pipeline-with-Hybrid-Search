"""Settings that only matter once the app is deployed."""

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
