import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any

import bcrypt
import jwt
import pyotp

from app.core.config import get_settings
from app.core.errors import Unavailable
from app.core.secret_box import SecretBox

ALGORITHM = "HS256"
PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_BYTES = 72
PASSWORD_TOO_SHORT = f"use at least {PASSWORD_MIN_LENGTH} characters"
PASSWORD_TOO_LONG = "use a shorter password, up to 72 characters"
MFA_DRIFT_STEPS = 1
MFA_SECRET_PREFIX = "v1:"
MFA_MISSING = "two-step verification is not set up on this server"
MFA_UNREADABLE = "two-step verification cannot be read on this server"


class TokenError(Exception):
    pass


class MfaKeyUnavailable(Unavailable):
    pass


def password_problem(password: str) -> str | None:
    if len(password) < PASSWORD_MIN_LENGTH:
        return PASSWORD_TOO_SHORT
    return PASSWORD_TOO_LONG if len(password.encode()) > PASSWORD_MAX_BYTES else None


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    offered = password.encode()
    matches = bcrypt.checkpw(offered[:PASSWORD_MAX_BYTES], (password_hash or _unused_password_hash()).encode())
    return matches and bool(password_hash) and len(offered) <= PASSWORD_MAX_BYTES


@lru_cache(maxsize=1)
def _unused_password_hash() -> str:
    return hash_password(random_token())


def random_token() -> str:
    return secrets.token_urlsafe(32)


def next_refresh_token(refresh: str) -> str:
    key = get_settings().secret_key.encode()
    derived = hmac.new(key, f"refresh:{refresh}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(derived).rstrip(b"=").decode()


def random_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def same_digest(value: str, expected_digest: str | None) -> bool:
    return expected_digest is not None and hmac.compare_digest(digest(value), expected_digest)


def issue_token(typ: str, subject: str, minutes: int, **claims: Any) -> str:
    now = datetime.now(UTC)
    payload = {"typ": typ, "sub": subject, "iat": now, "exp": now + timedelta(minutes=minutes), **claims}
    return jwt.encode(payload, get_settings().secret_key, algorithm=ALGORITHM)


def read_token(token: str, typ: str) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM])
    except jwt.PyJWTError as error:
        raise TokenError("invalid token") from error
    if payload.get("typ") != typ:
        raise TokenError("wrong token type")
    return payload


def mfa_setup_secret(setup_token: str) -> str:
    key = get_settings().secret_key.encode()
    digest = hmac.new(key, f"mfa-setup:{setup_token}".encode(), hashlib.sha256).digest()
    return base64.b32encode(digest[:20]).decode()


def mfa_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=get_settings().mfa_issuer)


def mfa_step_for(secret: str, code: str, *, after: int | None) -> int | None:
    totp = pyotp.TOTP(secret)
    current = totp.timecode(datetime.now(UTC))
    for step in range(current - MFA_DRIFT_STEPS, current + MFA_DRIFT_STEPS + 1):
        if (after is None or step > after) and hmac.compare_digest(totp.generate_otp(step), code):
            return step
    return None


def seal_mfa_secret(secret: str) -> str:
    return _mfa_box().seal(secret)


def open_mfa_secret(stored: str) -> str:
    box = _mfa_box()
    return box.open(stored) if box.is_sealed(stored) else stored


def mfa_secret_is_current(stored: str) -> bool:
    return _mfa_box().is_current(stored)


def _mfa_box() -> SecretBox:
    return SecretBox(
        MFA_SECRET_PREFIX, get_settings().mfa_encryption_key, MfaKeyUnavailable, MFA_MISSING, MFA_UNREADABLE
    )
