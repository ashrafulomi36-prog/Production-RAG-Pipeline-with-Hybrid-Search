import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, base_url="http://localhost")


def test_health_returns_ok() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.headers["x-request-id"]


@pytest.mark.parametrize(
    ("origin", "allowed"),
    [("http://localhost:3000", True), ("http://untrusted.example", False)],
)
def test_cors_only_allows_configured_origins(origin: str, allowed: bool) -> None:
    response = client.get("/api/health", headers={"Origin": origin})

    assert (response.headers.get("access-control-allow-origin") == origin) is allowed
