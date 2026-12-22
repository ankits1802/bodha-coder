from __future__ import annotations

from typing import Any

from app.core.errors import Unauthorized
from app.core.security import TokenError, read_token

__all__ = ["LINK_SESSION_ENDED", "provider_claims", "session_claims"]

LINK_SESSION_ENDED = "verification expired"


def provider_claims(authorization: str | None) -> dict[str, Any]:
    try:
        claims = read_token(bearer(authorization), "provider")
    except TokenError as error:
        raise Unauthorized(LINK_SESSION_ENDED) from error
    if not all(isinstance(claims.get(name), str) for name in ("sub", "prc", "lnk")) or not isinstance(
        claims.get("ath"), int
    ):
        raise Unauthorized(LINK_SESSION_ENDED)
    return claims


def bearer(authorization: str | None) -> str:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise Unauthorized("sign in required")
    return token


def session_claims(authorization: str | None) -> dict[str, Any]:
    try:
        return read_token(bearer(authorization), "access")
    except TokenError as error:
        raise Unauthorized("session expired") from error
