"""Authentication, ownership and abuse limits. Cross-user access must always fail."""

import base64
import hashlib
import hmac
import json
import sqlite3
import time
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import claim_legacy
from app.core.auth import TokenVerifier
from app.core.config import Settings
from app.core.ratelimit import RateLimiter
from app.main import create_app
from tests.auth_helpers import SECRET, bearer, token

# Shared fixtures: a manual-indexing app with a fake embedder and a fake model.
from tests.test_chat import ask, llm  # noqa: F401
from tests.test_documents_api import TXT, upload
from tests.test_indexing import add, client, drain, embedder, settings  # noqa: F401

A, B = bearer("user-a"), bearer("user-b")
POLICY = b"Refunds are accepted within thirty days of purchase."


def anonymous(client: TestClient) -> TestClient:
    other = TestClient(client.app)
    other.headers.pop("authorization")
    return other


def as_user(client: TestClient, user: str) -> TestClient:
    other = TestClient(client.app)
    other.headers["authorization"] = bearer(user)["Authorization"]
    return other


# --- who may call anything ------------------------------------------------------


def test_every_route_except_health_requires_a_token(client):
    visitor = anonymous(client)
    checked = 0
    for route, methods in client.app.openapi()["paths"].items():
        if route == "/api/health" or route.startswith("/api/demo/"):
            continue  # public on purpose; see test_demo.py
        for method in methods:
            path = route.replace("{document_id}", str(uuid4()))
            response = visitor.request(method.upper(), path)
            assert response.status_code == 401, (method, route)
            assert response.json()["error"]["code"] == "not_authenticated"
            checked += 1
    assert checked >= 8
    assert visitor.get("/api/health").status_code == 200


def forged_tokens() -> dict[str, str]:
    now = int(time.time())
    return {
        "expired": token(exp=now - 10),
        "wrong secret": token(secret="another-secret-another-secret-another-1234"),
        "wrong audience": token(aud="somebody-else"),
        "no subject": token(sub=None),
        "no expiry": token(exp=None),
        "alg none": jwt.encode(
            {"sub": "user-a", "aud": "authenticated", "exp": now + 99}, None, algorithm="none"
        ),
        "garbage": "not.a.jwt",
        "empty subject": token(""),
        "huge subject": token("x" * 65),
    }


@pytest.mark.parametrize("name", list(forged_tokens()))
def test_bad_tokens_are_rejected(client, name):
    visitor = anonymous(client)
    response = visitor.get("/api/documents", headers={"Authorization": f"Bearer {forged_tokens()[name]}"})
    assert response.status_code == 401
    assert response.json() == {"error": {"code": "not_authenticated", "message": "Sign in to continue."}}


def test_a_valid_token_works_and_other_schemes_do_not(client):
    visitor = anonymous(client)
    assert visitor.get("/api/documents", headers=A).status_code == 200
    basic = {"Authorization": "Basic dXNlcjpwYXNz"}
    assert visitor.get("/api/documents", headers=basic).status_code == 401


def test_user_identity_cannot_be_chosen_by_the_client(client):
    response = client.post(
        "/api/documents",
        files={"file": ("a.txt", POLICY, TXT)},
        data={"owner_id": "user-b"},
    )
    assert response.status_code == 201
    assert as_user(client, "user-b").get("/api/documents").json()["total"] == 0
    with client.app.state.session_factory() as session:
        from app.db.tables import Document

        assert [d.owner_id for d in session.query(Document)] == ["user-a"]


def test_rsa_tokens_need_the_jwks_key_and_hs256_cannot_impersonate_it(settings):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    jwks_only = settings.model_copy(
        update={"auth_jwt_secret": None, "auth_jwks_url": "https://auth.example/jwks"}
    )
    verifier = TokenVerifier(jwks_only)

    class Key:
        key = private.public_key()

    class FakeJwks:
        def get_signing_key_from_jwt(self, _token):
            return Key()

    verifier._jwks = FakeJwks()
    claims = {"sub": "user-a", "aud": "authenticated", "exp": int(time.time()) + 60}
    good = jwt.encode(claims, private, algorithm="RS256")
    assert verifier.verify(good).id == "user-a"

    # Classic algorithm confusion: sign with HS256 using the public key as the secret.
    # (PyJWT refuses to build this token, so assemble it by hand.)
    def b64(data: bytes) -> bytes:
        return base64.urlsafe_b64encode(data).rstrip(b"=")

    signing_input = (
        b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
        + b"."
        + b64(json.dumps(claims).encode())
    )
    signature = hmac.new(public_pem, signing_input, hashlib.sha256).digest()
    confused = (signing_input + b"." + b64(signature)).decode()
    with pytest.raises(Exception) as error:
        verifier.verify(confused)
    assert getattr(error.value, "status_code", None) == 401


def test_admin_flag_comes_from_configuration_only(settings):
    verifier = TokenVerifier(settings)
    assert verifier.verify(token("admin")).is_admin is True
    assert verifier.verify(token("user-a", role="admin", is_admin=True)).is_admin is False


def test_production_refuses_to_start_without_a_way_to_verify_users():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, environment="production")
    assert Settings(_env_file=None, environment="production", auth_jwt_secret=SECRET)


def test_cors_allows_the_authorization_header(client):
    response = client.options(
        "/api/documents",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert response.status_code == 200
    assert "authorization" in response.headers["access-control-allow-headers"].lower()


# --- whose documents are whose ---------------------------------------------------


def test_documents_are_private_to_their_owner(client):
    mine = add(client, "mine.txt", POLICY)
    other = as_user(client, "user-b")

    assert other.get("/api/documents").json()["total"] == 0
    assert client.get("/api/documents").json()["total"] == 1
    for call in (
        lambda: other.get(f"/api/documents/{mine}"),
        lambda: other.delete(f"/api/documents/{mine}"),
        lambda: other.post(f"/api/documents/{mine}/index"),
        lambda: other.post(f"/api/documents/{mine}/ocr"),
    ):
        response = call()
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "document_not_found"
    # The same answer as for an id that never existed: nothing to enumerate.
    missing = other.get(f"/api/documents/{uuid4()}")
    assert missing.json() == other.get(f"/api/documents/{mine}").json()
    assert client.get(f"/api/documents/{mine}").status_code == 200


def test_search_never_returns_another_users_passages(client):
    mine = add(client, "mine.txt", POLICY)
    drain(client)
    other = as_user(client, "user-b")

    assert client.post("/api/search", json={"query": "refunds"}).json()["results"]
    for body in (
        {"query": "refunds"},
        {"query": "refunds", "document_ids": [str(mine)]},
        {"query": "refunds", "document_ids": []},
    ):
        assert other.post("/api/search", json=body).json()["results"] == []

    # Having documents of their own must not widen the search either.
    add_other = other.post("/api/documents", files={"file": ("b.txt", b"Unrelated notes.", TXT)})
    assert add_other.status_code == 201
    drain(client)
    ids = {r["document_id"] for r in other.post("/api/search", json={"query": "refunds"}).json()["results"]}
    assert str(mine) not in ids
    forced = other.post("/api/search", json={"query": "refunds", "document_ids": [str(mine)]})
    assert forced.json()["results"] == []


def test_chat_never_reads_another_users_documents(client, llm):
    mine = add(client, "mine.txt", POLICY)
    drain(client)
    other = as_user(client, "user-b")

    assert ask(client).json()["answered"] is True
    sent = len(llm.prompts)
    for extra in ({}, {"document_ids": [str(mine)]}):
        body = other.post("/api/chat", json={"question": "How long are refunds accepted?", **extra}).json()
        assert body["answered"] is False and body["citations"] == []
    assert len(llm.prompts) == sent  # nothing of user A's reached the model

    # Page-specific questions read chunks directly, so they are checked too.
    pages = other.post("/api/chat", json={"question": "Summarise page 1", "document_ids": [str(mine)]})
    assert pages.json()["answered"] is False
    assert len(llm.prompts) == sent


def test_index_status_counts_only_your_documents_and_rebuild_is_admin_only(client):
    add(client, "mine.txt", POLICY)
    drain(client)
    other = as_user(client, "user-b")

    assert client.get("/api/index/status").json()["completed"] == 1
    assert other.get("/api/index/status").json()["completed"] == 0
    assert other.post("/api/index/rebuild").status_code == 403
    assert client.post("/api/index/rebuild").status_code == 403
    assert as_user(client, "admin").post("/api/index/rebuild").status_code == 202


# --- abuse limits ----------------------------------------------------------------


def test_requests_are_rate_limited_per_user(client):
    client.app.state.rate_limiter = RateLimiter(3)
    assert [client.get("/api/documents").status_code for _ in range(3)] == [200, 200, 200]
    limited = client.get("/api/documents")
    assert limited.status_code == 429 and limited.json()["error"]["code"] == "rate_limited"
    assert as_user(client, "user-b").get("/api/documents").status_code == 200


def test_rate_limit_window_slides():
    now = [0.0]
    limiter = RateLimiter(2, window=10, clock=lambda: now[0])
    limiter.check("u")
    limiter.check("u")
    with pytest.raises(Exception):
        limiter.check("u")
    now[0] = 10.5
    limiter.check("u")


def test_chat_quota_is_per_user_and_stops_before_the_model(client, llm):
    client.app.state.settings = client.app.state.settings.model_copy(update={"chat_daily_quota": 2})
    add(client, "mine.txt", POLICY)
    drain(client)
    assert [ask(client).status_code for _ in range(2)] == [200, 200]
    calls = len(llm.prompts)
    over = ask(client)
    assert over.status_code == 429 and over.json()["error"]["code"] == "quota_exceeded"
    assert len(llm.prompts) == calls
    assert as_user(client, "user-b").post("/api/chat", json={"question": "hello"}).status_code == 200


def test_upload_and_search_quotas_and_document_limit(client):
    client.app.state.settings = client.app.state.settings.model_copy(
        update={"upload_daily_quota": 1, "search_daily_quota": 1}
    )
    assert upload(client, "a.txt", POLICY, TXT).status_code == 201
    assert upload(client, "b.txt", POLICY, TXT).status_code == 429
    assert client.post("/api/search", json={"query": "x"}).status_code == 200
    assert client.post("/api/search", json={"query": "x"}).status_code == 429


def test_a_user_cannot_store_unlimited_documents(client):
    client.app.state.settings = client.app.state.settings.model_copy(update={"max_documents_per_user": 1})
    assert upload(client, "a.txt", POLICY, TXT).status_code == 201
    response = upload(client, "b.txt", POLICY, TXT)
    assert (response.status_code, response.json()["error"]["code"]) == (409, "document_limit")
    assert as_user(client, "user-b").post(
        "/api/documents", files={"file": ("c.txt", POLICY, TXT)}
    ).status_code == 201


# --- databases from before authentication ---------------------------------------


def test_old_databases_are_upgraded_and_their_documents_stay_hidden_until_claimed(
    settings, monkeypatch, capsys
):
    path = settings.sqlalchemy_url.removeprefix("sqlite:///")
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    legacy_id = uuid4()
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE documents (id CHAR(32) PRIMARY KEY, original_filename VARCHAR(255), "
            "stored_filename VARCHAR(64) UNIQUE, file_type VARCHAR(8), file_size BIGINT, "
            "status VARCHAR(16), uploaded_at DATETIME, page_count INTEGER, "
            "pages_without_text INTEGER, error_message VARCHAR(500))"
        )
        db.execute(
            "INSERT INTO documents VALUES (?, 'old.txt', ?, 'txt', 4, 'ready', "
            "'2026-01-01 00:00:00', NULL, NULL, NULL)",
            (legacy_id.hex, f"{legacy_id.hex}.txt"),
        )

    with TestClient(create_app(settings)) as app:
        assert app.get("/api/documents").json()["total"] == 0
        assert app.get(f"/api/documents/{legacy_id}").status_code == 404

    monkeypatch.setattr(claim_legacy, "get_settings", lambda: settings)
    assert claim_legacy.main(["user-a"]) == 0
    assert "1 document(s) assigned" in capsys.readouterr().out
    assert claim_legacy.main(["user-a"]) == 0  # safe to repeat

    with TestClient(create_app(settings)) as app:
        assert app.get("/api/documents").json()["total"] == 1
        assert as_user(app, "user-b").get("/api/documents").json()["total"] == 0
