from __future__ import annotations

from dataclasses import dataclass, field

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.adapters.google_drive_auth import DriveAccess, DriveAccount, DriveCodeRefused, DriveGrant, DriveGrantRevoked
from app.core.config import get_settings
from app.main import app
from app.services.drive_connections import DRIVE_FILE_SCOPE

REFRESH_TOKEN = "synthetic-refresh-token-5c1e9a"
CODE = "synthetic-code-4a7b"
REFUSED_CODE = "synthetic-used-code"
MINTED = "synthetic-minted-access"
LIFETIME = 3599
ACCOUNT = DriveAccount("dr.ak@example.com", "07391840274635019283")


@dataclass
class FakeDriveAuth:
    enabled: bool = True
    refresh_token: str | None = REFRESH_TOKEN
    scopes: frozenset[str] = frozenset({DRIVE_FILE_SCOPE})
    who: DriveAccount = ACCOUNT
    issued: list[str] = field(default_factory=list)
    refreshed: list[str] = field(default_factory=list)
    revoked: list[str] = field(default_factory=list)
    refused: set[str] = field(default_factory=set)

    async def exchange(self, code: str) -> DriveGrant:
        if code == REFUSED_CODE:
            raise DriveCodeRefused("Google did not accept the Drive connection")
        self.issued.append(f"synthetic-access-{len(self.issued) + 1}")
        return DriveGrant(self.issued[-1], LIFETIME, self.refresh_token, self.scopes)

    async def refresh(self, refresh_token: str) -> DriveAccess:
        self.refreshed.append(refresh_token)
        if refresh_token in self.refused:
            raise DriveGrantRevoked("Google no longer accepts this Drive connection")
        return DriveAccess(MINTED, LIFETIME)

    async def account(self, access_token: str) -> DriveAccount:
        return self.who

    async def revoke(self, token: str) -> None:
        self.revoked.append(token)


def set_up_drive(monkeypatch: pytest.MonkeyPatch) -> FakeDriveAuth:
    settings = get_settings()
    monkeypatch.setattr(settings, "drive_token_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "google_client_id", "1234-synthetic.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "google_client_secret", SecretStr("synthetic-client-secret"))
    fake = FakeDriveAuth()
    app.state.drive_auth = fake
    return fake
