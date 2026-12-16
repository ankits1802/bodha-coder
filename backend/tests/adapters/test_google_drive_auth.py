from collections.abc import Callable
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr

from app.adapters.google_drive_auth import (
    ABOUT_URL,
    REVOKE_URL,
    TOKEN_URL,
    DriveAuthUnavailable,
    DriveClient,
    DriveCodeRefused,
    DriveGrantRevoked,
    DriveRedirectRefused,
    GoogleDriveAuth,
    build_drive_authorizer,
)
from app.core.config import Settings

CLIENT = DriveClient("1234-synthetic.apps.googleusercontent.com", "synthetic-secret", "https://app.test")
DRIVE_FILE = "https://www.googleapis.com/auth/drive.file"
GRANT = {"access_token": "access-1", "expires_in": 3599, "refresh_token": "refresh-1", "scope": DRIVE_FILE}


class Google:
    def __init__(self, answer: Callable[[httpx.Request], httpx.Response]) -> None:
        self.answer = answer
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answer(request)

    def form(self) -> dict[str, str]:
        return {key: values[0] for key, values in parse_qs(self.requests[-1].content.decode()).items()}


def answering(status: int, body: dict | None = None) -> Google:
    return Google(lambda request: httpx.Response(status, json=body or {}))


def auth(google: Google) -> GoogleDriveAuth:
    return GoogleDriveAuth(CLIENT, transport=httpx.MockTransport(google))


async def test_the_code_is_exchanged_with_the_secret_and_the_page_origin():
    google = answering(200, GRANT)

    grant = await auth(google).exchange("code-1")

    assert (grant.access_token, grant.refresh_token, grant.expires_in) == ("access-1", "refresh-1", 3599)
    assert grant.scopes == frozenset({DRIVE_FILE})
    assert str(google.requests[-1].url) == TOKEN_URL
    assert google.form() == {
        "code": "code-1",
        "client_id": CLIENT.client_id,
        "client_secret": CLIENT.client_secret,
        "redirect_uri": "https://app.test",
        "grant_type": "authorization_code",
    }


async def test_a_grant_without_a_lasting_token_says_so():
    google = answering(200, {**GRANT, "refresh_token": None})

    assert (await auth(google).exchange("code-1")).refresh_token is None


@pytest.mark.parametrize(
    ("body", "refusal"),
    [
        ({"error": "redirect_uri_mismatch"}, DriveRedirectRefused),
        ({"error": "invalid_grant"}, DriveCodeRefused),
        ({"error": "invalid_client"}, DriveAuthUnavailable),
    ],
)
async def test_a_refused_exchange_names_its_cause(body, refusal):
    with pytest.raises(refusal):
        await auth(answering(400, body)).exchange("code-1")


async def test_refreshing_sends_the_lasting_token_in_the_form():
    google = answering(200, {"access_token": "access-2", "expires_in": 3599})

    access = await auth(google).refresh("refresh-1")

    assert (access.access_token, access.expires_in) == ("access-2", 3599)
    assert google.form()["grant_type"] == "refresh_token"
    assert google.form()["refresh_token"] == "refresh-1"
    assert "refresh-1" not in str(google.requests[-1].url)


async def test_an_ended_grant_is_told_apart_from_an_outage():
    with pytest.raises(DriveGrantRevoked):
        await auth(answering(400, {"error": "invalid_grant"})).refresh("refresh-1")
    with pytest.raises(DriveAuthUnavailable):
        await auth(answering(503)).refresh("refresh-1")


async def test_an_unreachable_google_is_unavailable():
    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(DriveAuthUnavailable):
        await auth(Google(broken)).refresh("refresh-1")


async def test_the_account_comes_from_drive_about():
    google = answering(200, {"user": {"emailAddress": "Dr.AK@Example.com", "permissionId": "0739"}})

    account = await auth(google).account("access-1")

    assert (account.email, account.subject) == ("dr.ak@example.com", "0739")
    assert google.requests[-1].url.copy_with(query=None) == httpx.URL(ABOUT_URL)
    assert google.requests[-1].headers["authorization"] == "Bearer access-1"


async def test_an_account_without_a_name_is_unavailable():
    with pytest.raises(DriveAuthUnavailable):
        await auth(answering(200, {"user": {}})).account("access-1")


async def test_revoking_sends_the_token_in_the_body_and_accepts_one_already_gone():
    google = answering(200)
    await auth(google).revoke("refresh-1")
    assert (str(google.requests[-1].url), google.form()) == (REVOKE_URL, {"token": "refresh-1"})

    await auth(answering(400, {"error": "invalid_token"})).revoke("refresh-1")
    with pytest.raises(DriveAuthUnavailable):
        await auth(answering(400, {"error": "unsupported_token_type"})).revoke("refresh-1")


def settings(**values) -> Settings:
    return Settings(secret_key="x" * 32, s3_bucket="synthetic", app_url="https://app.test/review", **values)


def test_the_redirect_is_the_page_origin_unless_set():
    assert settings().drive_redirect_uri == "https://app.test"
    assert settings(google_drive_redirect_uri=" postmessage ").drive_redirect_uri == "postmessage"


def test_without_the_client_secret_the_authorizer_is_off():
    assert build_drive_authorizer(settings(google_client_id=CLIENT.client_id)).enabled is False
    ready = settings(google_client_id=CLIENT.client_id, google_client_secret=SecretStr("synthetic-secret"))
    assert build_drive_authorizer(ready).enabled is True
