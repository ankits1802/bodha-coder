from __future__ import annotations

import io
import zipfile

from pypdf import PdfReader
from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import SigningEvent
from tests.api.review_helpers import (
    answered_lower_level,
    asked_about_lower_level,
    level_request,
    sign_answers,
)


def _text(content: bytes) -> str:
    return " ".join(" ".join((page.extract_text() or "").split()) for page in PdfReader(io.BytesIO(content)).pages)


async def test_the_packet_names_the_accepted_lower_level_and_each_step_that_led_to_it(harness, icd_catalog):
    practice, note_id = await answered_lower_level(harness, icd_catalog, "accept")

    packet = await harness.client.get(f"/api/notes/{note_id}/defense-packet", headers=practice.admin)

    text = _text(packet.content)
    assert "Visit level change · Accepted the lower level" in text
    assert "asked provider about the visit level" in text
    assert "accepted the approved visit level" in text


async def test_an_addendum_answer_is_named_in_the_packet_with_the_reopening(harness, icd_catalog):
    practice, note_id = await answered_lower_level(harness, icd_catalog, "addendum")

    packet = await harness.client.get(f"/api/notes/{note_id}/defense-packet", headers=practice.admin)

    text = _text(packet.content)
    assert "Visit level change · Added an addendum" in text
    assert "chose to add an addendum" in text
    assert "reopened after the provider's answer" in text


async def test_the_certificate_of_the_provider_statement_names_the_answer(harness, icd_catalog):
    practice, note_id = await answered_lower_level(harness, icd_catalog, "accept")
    async with SessionFactory() as db:
        event = await db.scalar(select(SigningEvent).where(SigningEvent.event == "provider_level_change"))

    response = await harness.client.post(f"/api/notes/{note_id}/audit-package", headers=practice.admin)

    certificate = _text(zipfile.ZipFile(io.BytesIO(response.content)).read(f"certificates/{event.code}.pdf"))
    assert "Answer Accepted the lower level" in certificate


async def test_a_visit_level_question_cannot_be_signed_as_an_addendum(harness, icd_catalog):
    _, _, provider = await asked_about_lower_level(harness, icd_catalog)
    level = await level_request(harness, provider)

    refused = await sign_answers(harness, provider, level["id"], [{"key": "level_change", "choice": "Yes"}])

    assert refused.status_code == 409
    assert refused.json()["message"] == "answer the visit level question with its own choices instead"
