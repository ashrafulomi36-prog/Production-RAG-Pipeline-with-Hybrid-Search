"""Tokens for tests, signed the way Supabase signs them (HS256)."""

import time

import jwt

SECRET = "test-secret-test-secret-test-secret-0123456789"


def token(user: str = "user-a", *, secret: str = SECRET, **overrides: object) -> str:
    claims: dict[str, object] = {
        "sub": user,
        "aud": "authenticated",
        "exp": int(time.time()) + 3600,
        **overrides,
    }
    claims = {key: value for key, value in claims.items() if value is not None}
    return jwt.encode(claims, secret, algorithm="HS256")


def bearer(user: str = "user-a", **overrides: object) -> dict[str, str]:
    return {"Authorization": f"Bearer {token(user, **overrides)}"}
