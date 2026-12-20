"""Verify bearer tokens. The user id always comes from a verified ``sub`` claim."""

from dataclasses import dataclass

import jwt
from jwt import PyJWKClient

from app.core.config import Settings
from app.core.errors import AppError

_SYMMETRIC = ("HS256",)
_ASYMMETRIC = ("RS256", "ES256")


@dataclass(frozen=True)
class CurrentUser:
    id: str
    is_admin: bool = False


def _unauthorized() -> AppError:
    return AppError(401, "not_authenticated", "Sign in to continue.")


class TokenVerifier:
    """Accepts HS256 only with the shared secret and RS256/ES256 only with JWKS keys.

    Each algorithm family is tied to its own key source, which rules out
    algorithm-confusion attacks, and ``alg: none`` is never accepted.
    """

    def __init__(self, settings: Settings) -> None:
        secret = settings.auth_jwt_secret
        self._secret = secret.get_secret_value() if secret else None
        self._jwks = (
            PyJWKClient(settings.auth_jwks_url, cache_keys=True, timeout=5)
            if settings.auth_jwks_url
            else None
        )
        self._audience = settings.auth_audience
        self._issuer = settings.auth_issuer
        self._admins = frozenset(settings.admin_user_ids)
        self._reserved = settings.demo_owner_id

    def verify(self, token: str) -> CurrentUser:
        try:
            algorithm = jwt.get_unverified_header(token).get("alg")
            if algorithm in _SYMMETRIC and self._secret:
                key, allowed = self._secret, _SYMMETRIC
            elif algorithm in _ASYMMETRIC and self._jwks:
                key, allowed = self._jwks.get_signing_key_from_jwt(token).key, _ASYMMETRIC
            else:
                raise _unauthorized()
            claims = jwt.decode(
                token,
                key,
                algorithms=list(allowed),
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "sub"]},
            )
        except jwt.PyJWTError as error:
            raise _unauthorized() from error
        subject = claims.get("sub")
        # The demo workspace's owner id can never be claimed through a token.
        if not isinstance(subject, str) or not 0 < len(subject) <= 64 or subject == self._reserved:
            raise _unauthorized()
        return CurrentUser(id=subject, is_admin=subject in self._admins)
