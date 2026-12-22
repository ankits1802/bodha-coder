from collections.abc import AsyncIterator

from app.adapters.saml_response import MAX_ENCODED_CHARS
from app.adapters.saml_xml import MAX_XML_BYTES
from app.api.bodies import IMPORT_CSV_CHARACTERS
from app.core.config import get_settings
from app.services.signature_images import MAX_IMAGE_DATA_CHARS

MEGABYTE = 1024 * 1024
ENVELOPE = 64 * 1024
WORST_JSON_CHARACTER = 6
WORST_FORM_CHARACTER = 3
JSON = "application/json"
MULTIPART = "multipart/form-data; boundary=limit"
URL_ENCODED = "application/x-www-form-urlencoded"
BODIES = {JSON: b"{}", MULTIPART: b"--limit--\r\n", URL_ENCODED: b""}
SOME_ID = "0b6f4a52-3c1d-4e8f-9a7b-2d5c6e1f0a93"


async def declared(harness, path: str, size: int, kind: str = JSON):
    headers = {"content-type": kind, "content-length": str(size)}
    return await harness.client.post(path, headers=headers, content=BODIES[kind])


async def streamed(total: int) -> AsyncIterator[bytes]:
    left = total
    while left:
        part = min(left, ENVELOPE)
        left -= part
        yield b"x" * part


def larger_limits() -> list[tuple[str, str, int]]:
    file_limit = get_settings().max_upload_mb * MEGABYTE + ENVELOPE
    x12_limit = 15 * MEGABYTE + ENVELOPE
    signature_limit = MAX_IMAGE_DATA_CHARS + ENVELOPE
    csv_limit = IMPORT_CSV_CHARACTERS * WORST_JSON_CHARACTER + ENVELOPE
    metadata_limit = MAX_XML_BYTES * WORST_JSON_CHARACTER + ENVELOPE
    return [
        (f"/api/notes/{SOME_ID}/document", MULTIPART, file_limit),
        ("/api/billing/acknowledgments", MULTIPART, x12_limit),
        ("/api/remittances", MULTIPART, x12_limit),
        ("/api/signature/drafts", JSON, signature_limit),
        ("/api/my-notes/signature/drafts", JSON, signature_limit),
        ("/api/respond/signature/drafts", JSON, signature_limit),
        ("/api/providers/import", JSON, csv_limit),
        ("/api/practice/charges/import", JSON, csv_limit),
        ("/api/practice/sso/metadata", JSON, metadata_limit),
        (f"/api/organizations/{SOME_ID}/sso/metadata", JSON, metadata_limit),
        (f"/api/auth/saml/{SOME_ID}/acs", URL_ENCODED, MAX_ENCODED_CHARS * WORST_FORM_CHARACTER + ENVELOPE),
    ]


async def test_a_request_body_over_1_mb_is_refused_before_it_is_read(harness):
    for path in ("/api/auth/login", "/api/team", "/api/billing-webhooks/stripe", "/api/billing-webhooks/paypal"):
        refused = await declared(harness, path, MEGABYTE + 1)
        assert refused.status_code == 413, path

    taken = await declared(harness, "/api/auth/login", MEGABYTE)
    assert taken.status_code == 422


async def test_a_webhook_body_without_a_declared_length_is_refused_once_it_passes_1_mb(harness):
    refused = await harness.client.post("/api/billing-webhooks/stripe", content=streamed(MEGABYTE + 1))
    assert refused.status_code == 413


async def test_routes_that_take_files_or_long_text_accept_up_to_their_own_limit_and_no_more(harness):
    for path, kind, limit in larger_limits():
        taken = await declared(harness, path, limit, kind)
        refused = await declared(harness, path, limit + 1, kind)
        assert taken.status_code != 413, path
        assert refused.status_code == 413, path
