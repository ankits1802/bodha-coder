from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr, ValidationError

from app.core.config import Settings, get_settings
from tests.builders import practice_with_member, practice_with_provider, sign_in

CLIENT_ID = "1234-synthetic.apps.googleusercontent.com"
API_KEY = "synthetic-picker-key"
APP_ID = "123456789012"
VIEWER = "viewer@lakeside.example.com"
DRIVE_KEY = Fernet.generate_key().decode()


def configure(
    monkeypatch,
    *,
    client_id: str | None = CLIENT_ID,
    api_key: str | None = API_KEY,
    app_id: str = APP_ID,
    secret: str | None = "synthetic-client-secret",
    drive_key: str | None = DRIVE_KEY,
):
    settings = get_settings()
    monkeypatch.setattr(settings, "google_client_id", client_id)
    monkeypatch.setattr(settings, "google_picker_api_key", SecretStr(api_key) if api_key is not None else None)
    monkeypatch.setattr(settings, "google_picker_app_id", app_id)
    monkeypatch.setattr(settings, "google_client_secret", SecretStr(secret) if secret is not None else None)
    monkeypatch.setattr(settings, "drive_token_encryption_key", drive_key)


async def test_an_uploader_is_given_the_sign_in_client_the_picker_key_and_the_project_number(harness, monkeypatch):
    configure(monkeypatch)
    practice = await practice_with_provider(harness)

    answer = await harness.client.get("/api/config/picker", headers=practice.admin)

    assert answer.status_code == 200
    assert answer.json() == {"picker": {"client_id": CLIENT_ID, "api_key": API_KEY, "app_id": APP_ID}}


async def test_a_viewer_uploads_so_is_given_the_picker_too(harness, monkeypatch):
    configure(monkeypatch)
    await practice_with_member(harness, name="Vic Viewer", email=VIEWER, role="viewer")
    viewer = await sign_in(harness.client, VIEWER)

    answer = await harness.client.get("/api/config/picker", headers=viewer)

    assert (answer.status_code, answer.json()["picker"]["app_id"]) == (200, APP_ID)


@pytest.mark.parametrize(
    "missing",
    [
        {"client_id": None},
        {"client_id": "  "},
        {"api_key": None},
        {"api_key": " "},
        {"app_id": ""},
        {"secret": None},
        {"secret": " "},
        {"drive_key": None},
        {"drive_key": "not-a-key"},
    ],
)
async def test_the_picker_is_off_while_any_setting_it_needs_is_missing(harness, monkeypatch, missing):
    configure(monkeypatch, **missing)
    practice = await practice_with_provider(harness)

    answer = await harness.client.get("/api/config/picker", headers=practice.admin)

    assert (answer.status_code, answer.json()) == (200, {"picker": None})


async def test_the_picker_settings_are_refused_without_a_session(harness, monkeypatch):
    configure(monkeypatch)

    answer = await harness.client.get("/api/config/picker")

    assert answer.status_code == 401
    assert API_KEY not in answer.text


@pytest.mark.parametrize("value", ["bodha-assure", "12 34", "1234-5678"])
def test_the_app_id_must_be_the_project_number(value):
    with pytest.raises(ValidationError, match="GOOGLE_PICKER_APP_ID must be the Google Cloud project number"):
        Settings(secret_key="x" * 32, s3_bucket="synthetic", google_picker_app_id=value)


def test_a_blank_app_id_leaves_the_picker_off():
    settings = Settings(
        secret_key="x" * 32,
        s3_bucket="synthetic",
        google_client_id=CLIENT_ID,
        google_picker_api_key=SecretStr(API_KEY),
        google_picker_app_id="  ",
    )

    assert (settings.google_picker_app_id, settings.google_picker) == ("", None)
