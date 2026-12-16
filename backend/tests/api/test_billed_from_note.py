import json

from sqlalchemy import select

from app.ai.contracts import BilledCode, ReviewReport
from app.ai.errors import ModelUnavailable
from app.codes.billing_codes import Code
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import AddendumRequest, ApprovedClaim, NoteText
from app.services.code_sets import codes_edited
from app.worker import process_one
from tests.api.review_helpers import approve, note_detail, turn_on_level_confirmation
from tests.builders import (
    DOCUMENTED,
    FILE_NAME,
    SERVICE_DAY,
    analysis_deps,
    marisol_report,
    practice_with_provider,
    read_next_note,
    upload_note,
)
from tests.fakes import NOTE_TEXT, ScriptedReviewer, text_pdf
from tests.file_fakes import FakeFileModel
from tests.scans import pictured_pdf, scanned_pdf

STATED = f"{NOTE_TEXT} CPT coded: 99306"
TWO_CODES = f"{NOTE_TEXT} CPT coded: 99306. Billing: 99309"
NOTE_CODE = [{"code": "99306", "type": "CPT", "modifiers": [], "units": 1}]
AMENDED = f"{NOTE_TEXT} CPT coded: 99305"
OFFICE_STATED = f"{NOTE_TEXT} CPT coded: 99214"
BILLED_HIGHER_STATED = f"{NOTE_TEXT} CPT coded: 99215"
SCAN_NAME = "scan.pdf"


def _written(*codes: tuple[str, str]) -> dict:
    return {"billedCodes": [{"code": code, "quote": quote} for code, quote in codes]}


WRITTEN_99306 = _written(("99306", "CPT coded: 99306"))


async def _only_note(harness, practice) -> str:
    return (await harness.client.get("/api/notes", headers=practice.admin)).json()["items"][0]["id"]


def _billed_sets(detail: dict) -> list[tuple]:
    rows = [row for row in detail["history"]["code_sets"] if row["kind"] == "billed"]
    return [(row["revision"], row["reason"], row["codes"], row["by"]) for row in rows]


async def _edited(note_id: str) -> bool:
    async with SessionFactory() as db:
        return await codes_edited(db, note_id, "billed")


async def _read_with_fields(
    harness, icd_catalog, model: FakeFileModel, report: ReviewReport | None = None
) -> ScriptedReviewer:
    reviewer = ScriptedReviewer(report or marisol_report())
    deps = analysis_deps(harness, icd_catalog, reviewer, fields=model)
    assert await process_one(deps, get_settings()) is True
    return reviewer


async def _scanned_upload(harness, practice, pdf: bytes | None = None, *, billed: str = "") -> None:
    details = [{"provider_id": practice.provider_id, "service_date": SERVICE_DAY, "place_code": "11", "billed": billed}]
    uploaded = await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data={"visit_type": "Established patient", "details": json.dumps(details)},
        files=[("files", (SCAN_NAME, pdf or scanned_pdf([None]), "application/pdf"))],
    )
    assert uploaded.status_code == 200, uploaded.text


async def test_a_note_uploaded_without_billed_codes_takes_the_visit_code_written_in_it(
    harness, icd_catalog, file_model
):
    file_model.answers[FILE_NAME] = WRITTEN_99306
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=STATED, billed="")).status_code == 200

    reviewer = await read_next_note(harness, icd_catalog)
    note_id = await _only_note(harness, practice)
    detail = await note_detail(harness, practice, note_id)

    inputs = reviewer.calls[0]
    assert inputs.billed_codes == (BilledCode("99306", "CPT"),)
    assert (inputs.visit_type, inputs.visit_type_source) == ("Initial visit", "billed_code")
    assert (detail["note"]["billed_source"], detail["note"]["visit_type"]) == ("note", "Initial visit")
    assert _billed_sets(detail) == [(1, "upload", [], "Practice Admin"), (2, "note", NOTE_CODE, None)]
    assert not [row for row in detail["findings"] if row["key"] == "note_code"]
    assert await _edited(note_id) is False


async def test_billed_codes_from_the_upload_are_kept_and_a_different_written_code_is_flagged(
    harness, icd_catalog, file_model
):
    file_model.answers[FILE_NAME] = WRITTEN_99306
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=STATED, billed="99214, I10")).status_code == 200

    reviewer = await read_next_note(harness, icd_catalog)
    detail = await note_detail(harness, practice, await _only_note(harness, practice))

    assert reviewer.calls[0].billed_codes == (BilledCode("99214", "CPT"), BilledCode("I10", "ICD-10"))
    assert detail["note"]["billed_source"] == "upload"
    assert [row[:2] for row in _billed_sets(detail)] == [(1, "upload")]
    flagged = [row["title"] for row in detail["findings"] if row["key"] == "note_code"]
    assert flagged == ["Note documents 99306; claim bills 99214"]


async def test_a_note_with_two_different_written_codes_has_no_billed_visit_code(harness, icd_catalog, file_model):
    file_model.answers[FILE_NAME] = _written(("99306", "CPT coded: 99306"), ("99309", "Billing: 99309"))
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=TWO_CODES, billed="")).status_code == 200

    reviewer = await read_next_note(harness, icd_catalog)
    detail = await note_detail(harness, practice, await _only_note(harness, practice))

    assert reviewer.calls[0].billed_codes == ()
    assert (detail["note"]["billed_source"], detail["note"]["visit_type"]) == ("none", "Established patient")
    assert [row[:2] for row in _billed_sets(detail)] == [(1, "upload")]


async def test_a_code_the_read_does_not_quote_from_the_page_or_that_is_not_a_cpt_code_is_not_filled(
    harness, icd_catalog, file_model
):
    unquoted = f"{NOTE_TEXT} Plan reviewed."
    file_model.answers[FILE_NAME] = _written(("99306", "CPT coded: 99306"), ("99999", "Plan reviewed"))
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=unquoted, billed="")).status_code == 200

    reviewer = await read_next_note(harness, icd_catalog)
    detail = await note_detail(harness, practice, await _only_note(harness, practice))

    assert reviewer.calls[0].billed_codes == ()
    assert (detail["note"]["billed_source"], detail["analysis"]["code_in_note"]) == ("none", False)


async def test_a_failed_read_of_the_file_fills_no_visit_code(harness, icd_catalog, file_model):
    file_model.answers[FILE_NAME] = ModelUnavailable("the model is busy")
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=STATED, billed="")).status_code == 200

    reviewer = await read_next_note(harness, icd_catalog)
    detail = await note_detail(harness, practice, await _only_note(harness, practice))

    assert reviewer.calls[0].billed_codes == ()
    assert (detail["note"]["billed_source"], detail["analysis"]["code_in_note"]) == ("none", False)


async def test_a_coders_billed_codes_are_marked_as_entered_and_a_removed_code_is_not_filled_again(
    harness, icd_catalog, file_model
):
    file_model.answers[FILE_NAME] = WRITTEN_99306
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=STATED, billed="")).status_code == 200
    await read_next_note(harness, icd_catalog)
    note_id = await _only_note(harness, practice)
    url = f"/api/notes/{note_id}/billed-codes"

    added = await harness.client.put(url, headers=practice.admin, json={"codes": "99305, I10", "reason": DOCUMENTED})
    assert added.status_code == 200, added.text
    assert added.json()["note"]["billed_source"] == "edited"
    removed = await harness.client.put(url, headers=practice.admin, json={"codes": "I10", "reason": DOCUMENTED})
    assert removed.status_code == 200, removed.text
    assert removed.json()["note"]["billed_source"] == "none"
    assert removed.json()["analysis"]["code_in_note"] is False
    assert await _edited(note_id) is True

    chosen = await harness.client.put(
        f"/api/notes/{note_id}/visit-type", headers=practice.admin, json={"visit_type": "Subsequent visit"}
    )
    assert chosen.status_code == 200, chosen.text
    assert chosen.json() == {"status": "queued"}
    reviewer = await read_next_note(harness, icd_catalog)

    assert reviewer.calls[0].billed_codes == (BilledCode("I10", "ICD-10"),)
    assert (await note_detail(harness, practice, note_id))["note"]["billed_source"] == "none"


async def test_a_scanned_note_takes_the_code_from_its_read_text_and_is_read_again_for_its_visit_type(
    harness, icd_catalog, file_model
):
    file_model.answers[SCAN_NAME] = WRITTEN_99306
    practice = await practice_with_provider(harness)
    await _scanned_upload(harness, practice)

    report = marisol_report().model_copy(update={"extracted_text": STATED})
    first = await _read_with_fields(harness, icd_catalog, file_model, report)
    note_id = await _only_note(harness, practice)
    detail = await note_detail(harness, practice, note_id)

    assert first.calls[0].billed_codes == ()
    assert (detail["note"]["status"], detail["note"]["visit_type"]) == ("queued", "Initial visit")
    assert detail["note"]["billed_source"] == "note"
    assert detail["history"]["analyses"][-1]["reason"] == "visit_type"

    again = await read_next_note(harness, icd_catalog)
    inputs = again.calls[0]
    assert (inputs.note_text, inputs.billed_codes) == (STATED, (BilledCode("99306", "CPT"),))
    assert (inputs.visit_type, inputs.visit_type_source) == ("Initial visit", "billed_code")
    assert len(file_model.asked) == 2
    assert file_model.asked[-1]["pages"] == [STATED]


async def test_a_scanned_note_billed_at_upload_is_flagged_when_its_transcription_documents_another_code(
    harness, icd_catalog, file_model
):
    file_model.answers[SCAN_NAME] = WRITTEN_99306
    practice = await practice_with_provider(harness)
    await _scanned_upload(harness, practice, billed="99214")

    report = marisol_report().model_copy(update={"extracted_text": STATED})
    first = await _read_with_fields(harness, icd_catalog, file_model, report)
    detail = await note_detail(harness, practice, await _only_note(harness, practice))

    assert first.calls[0].billed_codes == (BilledCode("99214", "CPT"),)
    flagged = [row["title"] for row in detail["findings"] if row["key"] == "note_code"]
    assert flagged == ["Note documents 99306; claim bills 99214"]
    assert (detail["note"]["billed_source"], [row[:2] for row in _billed_sets(detail)]) == ("upload", [(1, "upload")])
    assert len(file_model.asked) == 2
    assert file_model.asked[-1]["pages"] == [STATED]


async def test_a_text_note_with_a_scanned_page_keeps_the_page_read_and_the_code_written_on_it(
    harness, icd_catalog, file_model
):
    file_model.answers[SCAN_NAME] = WRITTEN_99306
    practice = await practice_with_provider(harness)
    await _scanned_upload(harness, practice, pictured_pdf([NOTE_TEXT, None]))
    read = f"{NOTE_TEXT}\nCPT coded: 99306"

    report = marisol_report().model_copy(update={"extracted_text": read})
    first = await _read_with_fields(harness, icd_catalog, file_model, report)
    detail = await note_detail(harness, practice, await _only_note(harness, practice))

    inputs = first.calls[0]
    assert inputs.pdf_layer is not None and inputs.pdf_layer.scanned == (2,)
    assert ((inputs.note_text or "").strip(), inputs.billed_codes) == (NOTE_TEXT, ())
    assert (detail["note"]["billed_source"], detail["note"]["visit_type"]) == ("note", "Initial visit")
    again = (await read_next_note(harness, icd_catalog)).calls[0]
    assert (again.note_text, again.pdf_layer, again.billed_codes) == (read, None, (BilledCode("99306", "CPT"),))


async def test_a_text_note_whose_scanned_page_was_not_transcribed_keeps_its_text_layer(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    await _scanned_upload(harness, practice, pictured_pdf([NOTE_TEXT, None]))

    await read_next_note(harness, icd_catalog)

    note_id = await _only_note(harness, practice)
    async with SessionFactory() as db:
        texts = (await db.scalars(select(NoteText).where(NoteText.note_id == note_id))).all()
    assert [(text.revision, text.source, text.text.strip()) for text in texts] == [(1, "document", NOTE_TEXT)]


async def test_a_note_read_before_the_written_code_was_used_offers_read_again_and_the_new_read_takes_it(
    harness, icd_catalog, monkeypatch, file_model
):
    file_model.answers[FILE_NAME] = WRITTEN_99306
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=STATED, billed="")).status_code == 200
    monkeypatch.setattr("app.services.analysis.note_visit_code", lambda answer: None)
    await read_next_note(harness, icd_catalog)
    note_id = await _only_note(harness, practice)
    monkeypatch.undo()

    before = await note_detail(harness, practice, note_id)
    assert (before["note"]["billed_source"], before["analysis"]["code_in_note"]) == ("none", True)
    again = await harness.client.post(f"/api/notes/{note_id}/retry", headers=practice.admin)
    assert again.json() == {"status": "queued"}
    await read_next_note(harness, icd_catalog)

    after = await note_detail(harness, practice, note_id)
    assert [row["reason"] for row in after["history"]["analyses"]] == ["upload", "billed code in note"]
    assert (after["note"]["billed_source"], after["analysis"]["code_in_note"]) == ("note", False)


async def test_a_note_with_two_written_codes_is_not_offered_a_read_again_for_them(harness, icd_catalog, file_model):
    file_model.answers[FILE_NAME] = _written(("99306", "CPT coded: 99306"), ("99309", "Billing: 99309"))
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=TWO_CODES, billed="")).status_code == 200
    await read_next_note(harness, icd_catalog)
    note_id = await _only_note(harness, practice)

    assert (await note_detail(harness, practice, note_id))["analysis"]["code_in_note"] is False
    refused = await harness.client.post(f"/api/notes/{note_id}/retry", headers=practice.admin)
    assert refused.status_code == 409


async def test_a_procedure_billed_at_upload_wins_over_a_visit_code_in_the_note(harness, icd_catalog, file_model):
    file_model.answers[FILE_NAME] = WRITTEN_99306
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=STATED, billed="20610")).status_code == 200

    reviewer = await read_next_note(harness, icd_catalog)
    detail = await note_detail(harness, practice, await _only_note(harness, practice))

    assert reviewer.calls[0].billed_codes == (BilledCode("20610", "CPT"),)
    assert [row[:2] for row in _billed_sets(detail)] == [(1, "upload")]
    assert (detail["note"]["billed_source"], detail["analysis"]["code_in_note"]) == ("none", False)


async def test_replacing_the_pdf_withdraws_the_code_read_from_the_old_one_and_reads_the_new_one(
    harness, icd_catalog, file_model
):
    file_model.answers[FILE_NAME] = WRITTEN_99306
    file_model.answers["amended.pdf"] = _written(("99305", "CPT coded: 99305"))
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=STATED, billed="")).status_code == 200
    await read_next_note(harness, icd_catalog)
    note_id = await _only_note(harness, practice)

    replaced = await harness.client.post(
        f"/api/notes/{note_id}/document",
        headers=practice.admin,
        files={"file": ("amended.pdf", text_pdf(AMENDED), "application/pdf")},
    )
    assert replaced.status_code == 200, replaced.text
    withdrawn = await note_detail(harness, practice, note_id)
    assert _billed_sets(withdrawn)[1:] == [(2, "note", NOTE_CODE, None), (3, "document", [], None)]
    assert withdrawn["note"]["billed_source"] == "none"

    reviewer = await _read_with_fields(harness, icd_catalog, file_model)
    after = await note_detail(harness, practice, note_id)

    amended_code = [{"code": "99305", "type": "CPT", "modifiers": [], "units": 1}]
    assert reviewer.calls[0].billed_codes == (BilledCode("99305", "CPT"),)
    assert _billed_sets(after)[3:] == [(4, "note", amended_code, None)]
    assert after["note"]["billed_source"] == "note"
    assert await _edited(note_id) is False


async def test_project_rules_of_a_scanned_note_see_the_visit_code_read_from_its_text(
    harness, icd_catalog, monkeypatch, file_model
):
    file_model.answers[SCAN_NAME] = _written(("99214", "CPT coded: 99214"))
    seen: list[tuple[Code, ...]] = []

    async def evaluate(db, note, text, billed, audit):
        seen.append(tuple(billed))

    monkeypatch.setattr("app.services.analysis.evaluate_read_note", evaluate)
    practice = await practice_with_provider(harness)
    await _scanned_upload(harness, practice)

    report = marisol_report().model_copy(update={"extracted_text": OFFICE_STATED})
    await _read_with_fields(harness, icd_catalog, file_model, report)

    assert seen == [(Code("99214", "CPT"),)]


async def test_a_lower_level_than_the_code_read_from_the_note_asks_the_provider_to_accept_the_lower_level(
    harness, icd_catalog, file_model
):
    file_model.answers[FILE_NAME] = _written(("99215", "CPT coded: 99215"))
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=BILLED_HIGHER_STATED, billed="")).status_code == 200
    await read_next_note(harness, icd_catalog)
    note_id = await _only_note(harness, practice)
    assert (await turn_on_level_confirmation(harness, practice)).status_code == 200

    approved = await approve(harness, practice, note_id)
    assert approved.status_code == 200, approved.text

    async with SessionFactory() as db:
        request = await db.scalar(
            select(AddendumRequest).where(AddendumRequest.note_id == note_id, AddendumRequest.purpose == "level_change")
        )
        snapshot = await db.get_one(ApprovedClaim, request.approved_claim_id)
    assert [item["code"] for item in snapshot.content["billed_original"]] == ["99215"]
    assert snapshot.content["em"]["code"] == "99214"
    assert request.questions[0]["direction"] == "lower"
