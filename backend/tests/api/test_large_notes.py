from __future__ import annotations

import json
from datetime import date, timedelta

from app.adapters.fake_ocr import FakePageReader
from app.codes.em import VISIT_RULES_GAP
from app.codes.service_dates import service_date_gap
from app.core.config import get_settings
from app.schedule import read_scanned_pages_once
from app.services.scanned_pages import OCR_PAGE_CAP
from tests.builders import BILLED, SERVICE_DAY, Harness, Practice, practice_with_provider, read_next_note
from tests.large_notes import (
    LONG_SCAN_PAGES,
    blank_pages_pdf,
    long_scan,
    long_text_pdf,
    mixed_scan,
    protected_pdf,
    secured_pdf,
    sized_pdf,
    unmappable_pdf,
)
from tests.scans import SCAN_LINES

PAGE_LIMIT = 1_000


async def _upload(harness: Harness, practice: Practice, name: str, pdf: bytes):
    return await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data={
            "provider_id": practice.provider_id,
            "service_date": SERVICE_DAY,
            "place_code": "11",
            "visit_type": "Established patient",
            "details": json.dumps([{"billed": BILLED}]),
        },
        files=[("files", (name, pdf, "application/pdf"))],
    )


async def _preview(harness: Harness, practice: Practice, name: str, pdf: bytes):
    return await harness.client.post(
        "/api/uploads/preview", headers=practice.admin, files=[("files", (name, pdf, "application/pdf"))]
    )


async def _read_one(harness: Harness, icd_catalog, practice: Practice, name: str, pdf: bytes) -> tuple[str, list]:
    uploaded = await _upload(harness, practice, name, pdf)
    assert uploaded.status_code == 200, uploaded.text
    reviewer = await read_next_note(harness, icd_catalog)
    listing = (await harness.client.get("/api/notes", headers=practice.admin)).json()
    return listing["items"][0]["id"], reviewer.calls


async def _words(harness: Harness, practice: Practice, note_id: str) -> dict:
    response = await harness.client.get(f"/api/notes/{note_id}/document/words", headers=practice.admin)
    assert response.status_code == 200, response.text
    return response.json()


async def test_a_note_over_the_page_limit_fails_before_the_model_reads_it_and_says_why(harness, icd_catalog):
    assert get_settings().gemini_pdf_pages == PAGE_LIMIT
    practice = await practice_with_provider(harness)

    note_id, calls = await _read_one(harness, icd_catalog, practice, "chart.pdf", blank_pages_pdf(PAGE_LIMIT + 1))

    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    assert calls == []
    assert (detail["note"]["status"], detail["failure"]) == ("failed", "Too long to read: 1,001 pages, limit 1,000")


async def test_a_long_text_note_fails_with_an_estimate_and_the_token_limit(harness, icd_catalog, monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_input_tokens", 100_000)
    practice = await practice_with_provider(harness)

    note_id, calls = await _read_one(harness, icd_catalog, practice, "long.pdf", long_text_pdf(200_000))

    failure = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()["failure"]
    assert calls == []
    assert failure.startswith("Too long to read: about ") and failure.endswith(" tokens, limit 100,000")


async def test_the_scanned_pages_past_the_cap_are_named_where_the_note_is_reviewed(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    note_id, calls = await _read_one(harness, icd_catalog, practice, "scan.pdf", long_scan())
    assert len(calls) == 1

    await read_scanned_pages_once(harness.store, FakePageReader(SCAN_LINES))

    words = await _words(harness, practice, note_id)
    assert [page["page"] for page in words["pages"]] == list(range(1, OCR_PAGE_CAP + 1))
    assert (words["unread"], words["unread_pages"]) == (28, list(range(21, LONG_SCAN_PAGES + 1)))


async def test_only_the_pages_without_text_are_named_when_text_and_scans_are_mixed(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    pages = [False, *([True] * 10), False, *([True] * 12)]
    note_id, _ = await _read_one(harness, icd_catalog, practice, "mixed.pdf", mixed_scan(pages))

    await read_scanned_pages_once(harness.store, FakePageReader(SCAN_LINES))

    words = await _words(harness, practice, note_id)
    assert [page["page"] for page in words["pages"]] == [*range(2, 12), *range(13, 23)]
    assert (words["unread"], words["unread_pages"]) == (2, [23, 24])


async def test_a_file_over_the_size_limit_is_refused_with_its_size_and_the_limit(harness, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    practice = await practice_with_provider(harness)

    previewed = await _preview(harness, practice, "big.pdf", sized_pdf(15))
    uploaded = await _upload(harness, practice, "big.pdf", sized_pdf(15))

    expected = (422, "big.pdf is too large: 1.5 MB, limit 1 MB")
    assert (previewed.status_code, previewed.json()["message"]) == expected
    assert (uploaded.status_code, uploaded.json()["message"]) == expected


async def test_the_upload_screen_is_told_the_file_limit(harness, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 25)
    practice = await practice_with_provider(harness)

    limits = await harness.client.get("/api/uploads/limits", headers=practice.admin)

    assert (limits.status_code, limits.json()["max_file_mb"]) == (200, 25)


async def test_the_upload_screen_is_told_the_dates_of_service_a_code_set_covers_as_uploads_refuse_them(harness):
    practice = await practice_with_provider(harness)

    limits = (await harness.client.get("/api/uploads/limits", headers=practice.admin)).json()

    first, last = date.fromisoformat(limits["code_sets_from"]), date.fromisoformat(limits["code_sets_through"])
    assert (service_date_gap(first), service_date_gap(last)) == (None, None)
    assert service_date_gap(first - timedelta(days=1)) is not None
    assert service_date_gap(last + timedelta(days=1)) is not None
    visit_rules_from = date.fromisoformat(limits["visit_rules_from"])
    assert service_date_gap(visit_rules_from - timedelta(days=1)) == VISIT_RULES_GAP
    assert service_date_gap(visit_rules_from) is None


async def test_a_password_protected_pdf_is_refused_when_page_one_is_read(harness):
    practice = await practice_with_provider(harness)

    refused = await _preview(harness, practice, "locked.pdf", protected_pdf())

    assert (refused.status_code, refused.json()["message"]) == (
        422,
        "locked.pdf is password protected; save it without a password",
    )


async def test_a_pdf_secured_only_against_changes_is_read_like_any_other(harness, icd_catalog):
    practice = await practice_with_provider(harness)

    previewed = await _preview(harness, practice, "secured.pdf", secured_pdf())
    note_id, calls = await _read_one(harness, icd_catalog, practice, "secured.pdf", secured_pdf())

    assert previewed.status_code == 200, previewed.text
    detail = (await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)).json()
    assert (detail["note"]["status"], len(calls)) == ("ready", 1)


async def test_a_pdf_the_reader_breaks_on_is_refused_at_page_one_and_taken_by_an_upload(harness):
    practice = await practice_with_provider(harness)

    refused = await _preview(harness, practice, "broken.pdf", unmappable_pdf())
    uploaded = await _upload(harness, practice, "broken.pdf", unmappable_pdf())

    assert (refused.status_code, refused.json()["message"]) == (422, "broken.pdf is not a readable PDF")
    assert uploaded.status_code == 200, uploaded.text
