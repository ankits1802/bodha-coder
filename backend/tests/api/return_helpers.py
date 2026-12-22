from __future__ import annotations

from httpx import Response
from sqlalchemy import select

from app.ai.audit import AuditChecklistOutput, RiskArea
from app.ai.contracts import DiagnosisFinding, PatientFacts, ReviewReport
from app.core.db import SessionFactory
from app.models import Note, NoteReturn, User
from app.services.compliance_clearance import clear_note
from app.services.inbox import Notice, notify
from app.services.placement import refresh_placement
from app.services.routing import CHANGE_KINDS
from tests.builders import (
    Harness,
    Practice,
    invite_member,
    practice_with_provider,
    read_next_note,
    sign_in,
    upload_note,
)
from tests.em_reports import em_at

FLAG = "Exam text copied from the last visit"
RETURN = {"reason": "level_not_supported", "note": "Exam repeated from the last visit"}
QUESTION = {"key": "dx:N18.30", "text": "What stage is the kidney disease?"}
COMPLIANCE = {"name": "Jordan Diaz", "email": "jordan@lakeside.example.com", "role": "compliance"}
CODER = {"name": "Priya Nair", "email": "priya@lakeside.example.com", "role": "coder"}


def matching_report_with_critical_risk() -> ReviewReport:
    supported = [
        DiagnosisFinding(name="Hypertension", icd10="I10", status="supported", evidence=["BP 150/92"]),
        DiagnosisFinding(name="Type 2 diabetes", icd10="E11.9", status="supported", evidence=["A1c 7.1"]),
        DiagnosisFinding(name="CKD stage 3", icd10="N18.30", status="supported", evidence=["eGFR 48"]),
    ]
    audit = AuditChecklistOutput(
        requiredElements=[],
        codingCompliance=[],
        cmsCDICompliance=[],
        riskAreas=[RiskArea(id="risk-cloned", risk="Exam cloned from the last visit", severity="Critical")],
        overallComplianceScore=40,
        auditSummary="Cloned exam.",
    )
    return ReviewReport(
        patient=PatientFacts(name="Marisol Reyes", age=67, sex="female"),
        em=em_at("99215", "High", justification="High decision-making.", evidence=["BP 150/92"]),
        diagnoses=supported,
        audit=audit,
    )


async def note_at_risk(harness: Harness, icd_catalog) -> tuple[Practice, str]:
    practice = await practice_with_provider(harness)
    upload = await upload_note(harness, practice)
    assert upload.status_code == 200, upload.text
    await read_next_note(harness, icd_catalog, matching_report_with_critical_risk())
    listing = await harness.client.get("/api/notes", headers=practice.admin)
    return practice, listing.json()["items"][0]["id"]


async def compliance_member(harness: Harness, practice: Practice) -> dict[str, str]:
    await invite_member(harness, practice, **COMPLIANCE)
    return await sign_in(harness.client, COMPLIANCE["email"], secret_box=practice.secrets)


async def flag(harness: Harness, headers: dict[str, str], note_id: str) -> None:
    flagged = await harness.client.post(f"/api/notes/{note_id}/flag", headers=headers, json={"reason": FLAG})
    assert flagged.status_code == 200, flagged.text


async def ask_for_addendum(harness: Harness, headers: dict[str, str], note_id: str) -> Response:
    body = {"questions": [QUESTION], "channel": "email"}
    return await harness.client.post(f"/api/notes/{note_id}/ask", headers=headers, json=body)


def returnable_items(detail: dict) -> list[str]:
    return sorted(
        item["key"]
        for item in detail["findings"]
        if item["kind"] in CHANGE_KINDS and not item["key"].startswith("hcc") and len(item["allowed"]) >= 2
    )


async def returned_before(note_id: str, *, items: list[str], tell: str | None = None) -> None:
    async with SessionFactory() as db:
        note = await db.get_one(Note, note_id)
        returner = await db.scalar(select(User).where(User.email == COMPLIANCE["email"]))
        record = NoteReturn(
            practice_id=note.practice_id,
            note_id=note.id,
            analysis_id=note.current_analysis_id,
            actor_id=returner.id,
            actor_role="compliance",
            reason=RETURN["reason"],
            note=RETURN["note"],
            flag_reason=note.flag_reason,
            finding_keys=items,
        )
        db.add(record)
        await db.flush()
        note.flag_reason, note.returned_at = None, record.created_at
        clear_note(note, returner.id)
        await refresh_placement(db, note)
        notice = Notice("compliance_returned", returner.name, returner.id, note.id, {"reason": RETURN["reason"]})
        await notify(db, note.practice_id, [tell] if tell else [], notice)
        await db.commit()


async def stored_returns(note_id: str) -> list[NoteReturn]:
    async with SessionFactory() as db:
        query = select(NoteReturn).where(NoteReturn.note_id == note_id).order_by(NoteReturn.created_at)
        return list((await db.scalars(query)).all())


async def decide_again(harness: Harness, practice: Practice, detail: dict) -> Response:
    choices = {item["key"]: item["allowed"][0] for item in detail["findings"] if item["decide_again"]}
    note_id = detail["note"]["id"]
    return await harness.client.put(
        f"/api/notes/{note_id}/decisions", headers=practice.admin, json={"choices": choices}
    )
