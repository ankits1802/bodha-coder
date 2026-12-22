from __future__ import annotations

from collections.abc import AsyncIterator

import pytest

from app.api.body_limits import FORM_FIELDS, FORM_TEXT_BYTES
from app.core.security import issue_token
from tests.builders import practice_with_provider
from tests.fakes import NOTE_TEXT, text_pdf

SOME_ID = "0b6f4a52-3c1d-4e8f-9a7b-2d5c6e1f0a93"
FORM_ROUTES = (
    "/api/uploads",
    "/api/uploads/preview",
    f"/api/notes/{SOME_ID}/document",
    "/api/remittances",
    "/api/billing/acknowledgments",
)
BROKEN_FORM = {"content-type": "multipart/form-data"}


async def body() -> AsyncIterator[bytes]:
    for _ in range(4):
        yield b"x" * 1024


@pytest.mark.parametrize("path", FORM_ROUTES)
async def test_a_route_that_takes_files_reads_no_form_without_a_sign_in(harness, path):
    missing = await harness.client.post(path, headers=BROKEN_FORM, content=body())
    ended = await harness.client.post(
        path,
        headers={**BROKEN_FORM, "authorization": f"Bearer {issue_token('access', 'someone', -1)}"},
        content=body(),
    )

    assert (missing.status_code, missing.json()["message"]) == (401, "sign in required")
    assert (ended.status_code, ended.json()["message"]) == (401, "session expired")


async def test_a_provider_link_session_is_checked_before_its_signature_is_read(harness):
    refused = await harness.client.post(
        "/api/respond/signature/drafts",
        headers={"content-type": "application/json", "authorization": f"Bearer {issue_token('access', 'x', 5)}"},
        content=body(),
    )
    assert (refused.status_code, refused.json()["message"]) == (401, "verification expired")


async def test_an_upload_form_holds_a_few_short_fields_beside_its_files(harness):
    practice = await practice_with_provider(harness)
    files = [("files", ("visit.pdf", text_pdf(NOTE_TEXT), "application/pdf"))]

    async def preview(fields: dict[str, str]):
        return await harness.client.post("/api/uploads/preview", headers=practice.admin, data=fields, files=files)

    assert (await preview({f"field{n}": "x" for n in range(FORM_FIELDS)})).status_code == 200
    assert (await preview({f"field{n}": "x" for n in range(FORM_FIELDS + 1)})).status_code == 400
    assert (await preview({"field": "x" * (FORM_TEXT_BYTES + 1)})).status_code == 400
