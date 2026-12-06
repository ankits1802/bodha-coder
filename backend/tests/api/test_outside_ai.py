from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.ai.contracts import EmReview, ReviewReport
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Note
from app.services.attention import OUTSIDE_AI, practice_attention
from app.services.outside_ai_report import count_new_outside_ai
from app.worker import process_one
from tests.batches import NoteFile, note_ids_by_file, pages_pdf, upload_batch
from tests.builders import DOCUMENTED, Practice, analysis_deps, practice_with_provider
from tests.fakes import ScriptedReviewer

REPORT = ReviewReport(em=EmReview(code="99214", basis="Time", time_minutes=35, justification="Time documented."))
DAY = date(2026, 11, 4)
MONTH = {"month": "2026-11"}
COPIED = "/api/compliance/copied-text"
AUDIT_OFF = {"em": True, "icd": True, "cdi": True, "audit": False, "mips": False, "hcc": False}
TITLE = "Signs this note was drafted in an outside AI tool"
HEADER = "12/4/26, 3:41 PM"
FOOTERS = ("https://chatgpt.com/c/6751a2b3-1c2d 1/2", "https://chatgpt.com/c/6751a2b3-1c2d 2/2")
NOTE = [
    "Lakeside Nursing Center progress note",
    "History of present illness:",
    "Seen for follow-up of advanced dementia and weight loss, no falls since the last visit.",
    "Assessment and plan:",
    "Continue the current care plan, offer finger foods at every meal and weigh weekly.",
    "Total time spent on the date of the encounter was 35 minutes.",
    "Electronically signed by the attending provider",
]
DASHED = [
    "Dementia — advanced, dependent in all activities of daily living",
    "Weight — down two pounds since the last visit",
    "Appetite — fair, finger foods offered at every meal",
    "Mood — calm with staff, no new behaviours reported",
    "Skin — sacral wound healing, dressing changed daily",
    "Plan — continue the current care plan and reassess",
]
MARKDOWN = ["### Assessment", "**Plan:** continue the current care plan", "---"]
CANNED = ["Certainly! Here is a progress note for this visit:", "I hope this helps."]


async def _read_one(harness, icd_catalog, practice: Practice, pdf: bytes, marker: str) -> str:
    note = NoteFile(f"{DAY.isoformat()} - Ana Diaz {marker} - 99214 - Progress.pdf", pdf, "99214")
    await upload_batch(harness, practice, practice.provider_id, DAY, [note])
    deps = analysis_deps(harness, icd_catalog, ScriptedReviewer(REPORT))
    assert await process_one(deps, get_settings()) is True
    return (await note_ids_by_file(harness, practice))[note.name]


def _chat_page() -> bytes:
    first = [HEADER, "ChatGPT", *NOTE, FOOTERS[0]]
    second = ["Plan continued on the second page of the printout.", FOOTERS[1]]
    return pages_pdf([first, second])


async def _drafted(harness, practice: Practice, note_id: str) -> list[dict]:
    response = await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)
    assert response.status_code == 200, response.text
    return [item for item in response.json()["findings"] if item["key"] == "outside_ai"]


async def _listed(harness, practice: Practice) -> dict:
    listing = await harness.client.get(COPIED, headers=practice.admin, params=MONTH)
    assert listing.status_code == 200, listing.text
    return listing.json()


async def _sampleable(note_id: str) -> bool:
    async with SessionFactory() as db:
        return (await db.get_one(Note, note_id)).sampleable


async def test_a_note_printed_from_a_chatbot_page_is_a_high_audit_risk_that_compliance_sees(harness, icd_catalog):
    started = datetime.now(UTC) - timedelta(minutes=1)
    practice = await practice_with_provider(harness)

    note_id = await _read_one(harness, icd_catalog, practice, _chat_page(), "A")

    [risk] = await _drafted(harness, practice, note_id)
    assert (risk["kind"], risk["action"], risk["severity"], risk["title"]) == ("audit_risk", "info", "High", TITLE)
    assert risk["evidence"] == ["ChatGPT", *FOOTERS]
    detail = risk["detail"]
    assert (detail["source"], detail["signals"], detail["chatbots"]) == ("outside_ai", ["header_footer"], ["ChatGPT"])
    assert detail["counts"]["header_footer"] == 3
    note = await harness.client.get(f"/api/notes/{note_id}", headers=practice.admin)
    assert note.json()["note"]["lane"] != "compliance"
    assert await _sampleable(note_id) is False
    listed = await _listed(harness, practice)
    [provider] = listed["providers"]
    assert (provider["provider_name"], provider["patterns"], listed["window_days"]) == ("Elena Varga", [], 90)
    assert [row["id"] for row in provider["outside_ai_notes"]] == [note_id]
    async with SessionFactory() as db:
        assert await count_new_outside_ai(db, practice.id, since=started) == 1
        assert await count_new_outside_ai(db, practice.id, since=datetime.now(UTC) + timedelta(minutes=1)) == 0
        assert (await practice_attention(db, practice.id, now=datetime.now(UTC)))[OUTSIDE_AI] == 1


async def test_a_pdf_titled_after_a_chatbot_is_a_high_audit_risk(harness, icd_catalog):
    practice = await practice_with_provider(harness)

    note_id = await _read_one(harness, icd_catalog, practice, pages_pdf([NOTE], title="ChatGPT"), "A")

    [risk] = await _drafted(harness, practice, note_id)
    assert (risk["severity"], risk["evidence"]) == ("High", [])
    assert (risk["detail"]["signals"], risk["detail"]["metadata_fields"]) == (["pdf_metadata"], ["Title"])


async def test_em_dashes_in_nearly_every_line_alone_raise_nothing(harness, icd_catalog):
    practice = await practice_with_provider(harness)

    note_id = await _read_one(harness, icd_catalog, practice, pages_pdf([[*NOTE[:4], *DASHED, NOTE[6]]]), "A")

    assert await _drafted(harness, practice, note_id) == []


async def test_markdown_boilerplate_and_em_dashes_together_are_a_medium_audit_risk(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    lines = [NOTE[0], CANNED[0], *MARKDOWN, *NOTE[1:4], *DASHED, CANNED[1], NOTE[6]]

    note_id = await _read_one(harness, icd_catalog, practice, pages_pdf([lines]), "A")

    [risk] = await _drafted(harness, practice, note_id)
    assert risk["severity"] == "Medium"
    assert risk["detail"]["signals"] == ["boilerplate", "markdown", "em_dashes"]
    assert risk["evidence"] == [*CANNED, *MARKDOWN, *DASHED[:3]]


async def test_editing_the_billed_codes_keeps_the_risk_and_it_counts_once(harness, icd_catalog):
    started = datetime.now(UTC) - timedelta(minutes=1)
    practice = await practice_with_provider(harness)
    note_id = await _read_one(harness, icd_catalog, practice, _chat_page(), "A")
    [before] = await _drafted(harness, practice, note_id)

    edited = await harness.client.put(
        f"/api/notes/{note_id}/billed-codes", headers=practice.admin, json={"codes": "99214", "reason": DOCUMENTED}
    )

    assert edited.status_code == 200, edited.text
    assert await _drafted(harness, practice, note_id) == [before]
    async with SessionFactory() as db:
        assert await count_new_outside_ai(db, practice.id, since=started) == 1


async def test_with_the_audit_switch_off_nothing_is_raised(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    switched = await harness.client.put("/api/practice/checks", headers=practice.admin, json={"checks": AUDIT_OFF})
    assert switched.status_code == 204, switched.text

    note_id = await _read_one(harness, icd_catalog, practice, _chat_page(), "A")
    edited = await harness.client.put(
        f"/api/notes/{note_id}/billed-codes", headers=practice.admin, json={"codes": "99214", "reason": DOCUMENTED}
    )

    assert edited.status_code == 200, edited.text
    assert await _drafted(harness, practice, note_id) == []
    assert (await _listed(harness, practice))["providers"] == []
    async with SessionFactory() as db:
        assert await count_new_outside_ai(db, practice.id, since=datetime.now(UTC) - timedelta(hours=1)) == 0
