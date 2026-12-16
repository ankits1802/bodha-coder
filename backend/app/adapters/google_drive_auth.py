from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.core.config import Settings
from app.core.errors import Conflict, Invalid, Unavailable

__all__ = [
    "DriveAccess",
    "DriveAccount",
    "DriveAuthUnavailable",
    "DriveAuthorizer",
    "DriveClient",
    "DriveCodeRefused",
    "DriveGrant",
    "DriveGrantRevoked",
    "DriveRedirectRefused",
    "GoogleDriveAuth",
    "build_drive_authorizer",
]

TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
ABOUT_URL = "https://www.googleapis.com/drive/v3/about"
ABOUT_FIELDS = "user(emailAddress,permissionId)"
TIMEOUT_SECONDS = 15
SERVER_ERROR = 500
INVALID_GRANT = "invalid_grant"
INVALID_TOKEN = "invalid_token"
REDIRECT_MISMATCH = "redirect_uri_mismatch"
UNREACHABLE = "Google could not be reached; try again"
CLIENT_REFUSED = "Google refused Bodha's Drive client; check GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET"
CODE_REFUSED = "Google did not accept the Drive connection; connect Google Drive again"
REDIRECT_REFUSED = "Google refused the Drive redirect address; check GOOGLE_DRIVE_REDIRECT_URI"
GRANT_REVOKED = "Google no longer accepts this Drive connection"
NO_ACCOUNT = "Google Drive did not name the account"
NOT_SET_UP = "Google Drive connections need GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET"


class DriveAuthUnavailable(Unavailable):
    pass


class DriveCodeRefused(Invalid):
    pass


class DriveRedirectRefused(Invalid):
    pass


class DriveGrantRevoked(Conflict):
    pass


@dataclass(frozen=True)
class DriveGrant:
    access_token: str
    expires_in: int
    refresh_token: str | None
    scopes: frozenset[str]


@dataclass(frozen=True)
class DriveAccess:
    access_token: str
    expires_in: int


@dataclass(frozen=True)
class DriveAccount:
    email: str
    subject: str


@dataclass(frozen=True)
class DriveClient:
    client_id: str
    client_secret: str
    redirect_uri: str


class DriveAuthorizer(Protocol):
    @property
    def enabled(self) -> bool: ...

    async def exchange(self, code: str) -> DriveGrant: ...

    async def refresh(self, refresh_token: str) -> DriveAccess: ...

    async def account(self, access_token: str) -> DriveAccount: ...

    async def revoke(self, token: str) -> None: ...


@dataclass(frozen=True)
class _Answer:
    status: int
    body: dict[str, Any]

    @property
    def error(self) -> str:
        return str(self.body.get("error") or "")


class GoogleDriveAuth:
    def __init__(self, client: DriveClient | None, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._client = client
        self._transport = transport

    @property
    def enabled(self) -> bool:
        return self._client is not None

    async def exchange(self, code: str) -> DriveGrant:
        client = self._configured()
        form = {
            "code": code,
            "client_id": client.client_id,
            "client_secret": client.client_secret,
            "redirect_uri": client.redirect_uri,
            "grant_type": "authorization_code",
        }
        answer = await self._send("POST", TOKEN_URL, data=form)
        if answer.error == REDIRECT_MISMATCH:
            raise DriveRedirectRefused(REDIRECT_REFUSED)
        _refuse_client(answer)
        if answer.status >= 400:
            raise DriveCodeRefused(CODE_REFUSED)
        return _grant_of(answer.body)

    async def refresh(self, refresh_token: str) -> DriveAccess:
        client = self._configured()
        form = {
            "refresh_token": refresh_token,
            "client_id": client.client_id,
            "client_secret": client.client_secret,
            "grant_type": "refresh_token",
        }
        answer = await self._send("POST", TOKEN_URL, data=form)
        if answer.error == INVALID_GRANT:
            raise DriveGrantRevoked(GRANT_REVOKED)
        _refuse_client(answer)
        if answer.status >= 400:
            raise DriveAuthUnavailable(UNREACHABLE)
        grant = _grant_of(answer.body)
        return DriveAccess(grant.access_token, grant.expires_in)

    async def account(self, access_token: str) -> DriveAccount:
        headers = {"Authorization": f"Bearer {access_token}"}
        answer = await self._send("GET", ABOUT_URL, params={"fields": ABOUT_FIELDS}, headers=headers)
        user = answer.body.get("user") if answer.status < 400 else None
        email = user.get("emailAddress") if isinstance(user, dict) else None
        subject = user.get("permissionId") if isinstance(user, dict) else None
        if not (isinstance(email, str) and email and isinstance(subject, str) and subject):
            raise DriveAuthUnavailable(NO_ACCOUNT)
        return DriveAccount(email.strip().lower(), subject)

    async def revoke(self, token: str) -> None:
        answer = await self._send("POST", REVOKE_URL, data={"token": token})
        if answer.status < 400 or answer.error in (INVALID_TOKEN, INVALID_GRANT):
            return
        raise DriveAuthUnavailable(UNREACHABLE)

    def _configured(self) -> DriveClient:
        if self._client is None:
            raise DriveAuthUnavailable(NOT_SET_UP)
        return self._client

    async def _send(self, method: str, url: str, **request: Any) -> _Answer:
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, transport=self._transport) as http:
                response = await http.request(method, url, **request)
            body = response.json() if response.content else {}
        except (httpx.HTTPError, ValueError) as error:
            raise DriveAuthUnavailable(UNREACHABLE) from error
        if response.status_code >= SERVER_ERROR:
            raise DriveAuthUnavailable(UNREACHABLE)
        return _Answer(response.status_code, body if isinstance(body, dict) else {})


def _refuse_client(answer: _Answer) -> None:
    if answer.error in ("invalid_client", "unauthorized_client"):
        raise DriveAuthUnavailable(CLIENT_REFUSED)


def _grant_of(body: dict[str, Any]) -> DriveGrant:
    access_token = body.get("access_token")
    expires_in = body.get("expires_in")
    refresh_token = body.get("refresh_token")
    if not (isinstance(access_token, str) and access_token and isinstance(expires_in, int) and expires_in > 0):
        raise DriveAuthUnavailable(UNREACHABLE)
    scopes = frozenset(str(body.get("scope") or "").split())
    kept = refresh_token if isinstance(refresh_token, str) and refresh_token else None
    return DriveGrant(access_token, expires_in, kept, scopes)


def build_drive_authorizer(settings: Settings) -> GoogleDriveAuth:
    client_id = (settings.google_client_id or "").strip()
    secret = settings.google_client_secret.get_secret_value().strip() if settings.google_client_secret else ""
    if not (client_id and secret):
        return GoogleDriveAuth(None)
    return GoogleDriveAuth(DriveClient(client_id, secret, settings.drive_redirect_uri))
