from __future__ import annotations

from collections.abc import Mapping

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code, format_code_list
from app.core.errors import Conflict
from app.core.security import digest
from app.models import Analysis, ApprovedClaim, CodeSet, Note, Provider, utcnow
from app.models.quality import AUDIT_AUTO_REASON, AuditVerdict
from app.services import placement
from app.services.analysis_records import level_unread
from app.services.audit_guard import is_audit_note
from app.services.audit_log import SystemActor, record_system_access
from app.services.audit_verdicts import AUDITED_ACTION, Verdict, record_verdict, verdict_detail
from app.services.autonomy import provider_eligibility
from app.services.billed_from_note import visit_code_from_note
from app.services.claim_problems import needs_a_person
from app.services.claim_snapshots import Approver, write_snapshot
from app.services.code_sets import codes_edited, latest_codes, next_revision
from app.services.finding import MEAT_ELEMENTS_KEY, SEVERE_AUDIT, Finding, has_verified_meat, is_pattern_risk
from app.services.round_members import kept_by_round
from app.services.routing import ACCEPTING_CHOICES, choices_for, claim, open_questions
from app.services.same_visits import open_same_visits
from app.services.several_notes import is_one_note

__all__ = [
    "AUTO_ACTOR_ID",
    "AUTO_ACTOR_NAME",
    "AUTO_REASON",
    "QUALITY_CHECK_EVERY",
    "approve_if_eligible",
    "auto_approve",
    "auto_approve_eligible",
    "held_for_quality_check",
]

QUALITY_CHECK_EVERY = 10
HASH_PREFIX = 8
AUTO_REASON = AUDIT_AUTO_REASON
AUTO_ACTOR_ID = "bodha-auto"
AUTO_ACTOR_NAME = "Bodha (auto)"
AUTO_ACTOR = SystemActor(AUTO_ACTOR_ID, AUTO_ACTOR_NAME)
AUTO_APPROVER = Approver(None, AUTO_ACTOR_NAME, "system")
MATCHES = "matches"
BILLED = "billed"
HELD_ACTIONS = ("review", "raise")
DIAGNOSIS_KIND = "diagnosis"
ADD_ACTION = "add"


def held_for_quality_check(note_id: str) -> bool:
    return int(digest(note_id)[:HASH_PREFIX], 16) % QUALITY_CHECK_EVERY == 0


async def auto_approve_eligible(db: AsyncSession, note: Note) -> bool:
    return await _eligible_but_for_the_visit(db, note) and not await open_same_visits(db, note)


async def auto_approve(db: AsyncSession, note: Note) -> None:
    if not await auto_approve_eligible(db, note):
        raise Conflict("this note is not eligible for auto-approval")
    await _approve_automatically(db, note)


async def approve_if_eligible(db: AsyncSession, note: Note, *, same_visit: bool) -> None:
    if not same_visit and await _eligible_but_for_the_visit(db, note):
        await _approve_automatically(db, note)


async def _eligible_but_for_the_visit(db: AsyncSession, note: Note) -> bool:
    if not _waiting_as_a_match(note) or held_for_quality_check(note.id):
        return False
    provider = await db.get(Provider, note.provider_id)
    if provider is None or provider.practice_id != note.practice_id or not provider.auto_approve:
        return False
    if not await _clean_findings(db, note) or await placement.awaiting_provider(db, note.id):
        return False
    if await kept_by_round(db, note) or await codes_edited(db, note.id, BILLED):
        return False
    if await visit_code_from_note(db, note.id) or await _level_unread(db, note):
        return False
    if await _approved_before(db, note) or not await is_one_note(db, note.practice_id, note.file_sha256):
        return False
    return (await provider_eligibility(db, provider)).eligible


async def _approved_before(db: AsyncSession, note: Note) -> bool:
    current = await db.get(Analysis, note.current_analysis_id) if note.current_analysis_id else None
    if current is None:
        return False
    same = Analysis.id == current.id
    if current.response_key is not None:
        same = or_(same, Analysis.response_key == current.response_key)
    reading = select(Analysis.id).where(Analysis.note_id == note.id, same)
    for record in (ApprovedClaim, AuditVerdict):
        settled = select(record.id).where(record.note_id == note.id, record.analysis_id.in_(reading))
        if await db.scalar(select(settled.exists())):
            return True
    return False


async def _level_unread(db: AsyncSession, note: Note) -> bool:
    return level_unread(await db.get(Analysis, note.current_analysis_id) if note.current_analysis_id else None)


async def _approve_automatically(db: AsyncSession, note: Note) -> None:
    findings = await placement.current_findings(db, note)
    choices = choices_for(findings, await placement.current_decisions(db, note, findings))
    codes = claim(await latest_codes(db, note.id, "billed"), findings, choices)
    if not codes:
        raise Conflict("there are no codes to bill")
    if is_audit_note(note):
        await _audit_automatically(db, note, codes, findings)
        return
    final_set = CodeSet(
        note_id=note.id,
        kind="final",
        revision=await next_revision(db, CodeSet, note.id, kind="final"),
        codes=[code.as_json() for code in codes],
        reason=AUTO_REASON,
        actor_id=None,
    )
    db.add(final_set)
    await db.flush()
    note.status, note.lane, note.lane_reason, note.headline = "approved", None, None, "Approved"
    note.approved_by, note.approved_at = None, utcnow()
    snapshot = await write_snapshot(db, note, final_set, AUTO_APPROVER, findings)
    detail = f"{format_code_list(codes)} · snapshot {snapshot.revision}"
    record_system_access(db, AUTO_ACTOR, note.practice_id, "approved", note_id=note.id, detail=detail[:300])


async def _audit_automatically(db: AsyncSession, note: Note, codes: tuple[Code, ...], findings: list[Finding]) -> None:
    row = await record_verdict(db, note, codes, findings, by=AUTO_APPROVER, verdict=Verdict(AUDIT_AUTO_REASON))
    detail = verdict_detail(row)
    record_system_access(db, AUTO_ACTOR, note.practice_id, AUDITED_ACTION, note_id=note.id, detail=detail)


def _waiting_as_a_match(note: Note) -> bool:
    return (
        note.status == "ready"
        and note.lane == "approve"
        and note.lane_reason == MATCHES
        and note.flag_reason is None
        and note.flagged_by is None
        and note.compliance_cleared_by is None
    )


async def _clean_findings(db: AsyncSession, note: Note) -> bool:
    findings = await placement.current_findings(db, note)
    if any(item.action in HELD_ACTIONS for item in findings):
        return False
    if any(item.kind == "audit_risk" and item.severity in SEVERE_AUDIT for item in findings):
        return False
    if any(is_pattern_risk(item) for item in findings):
        return False
    choices = choices_for(findings, await placement.current_decisions(db, note, findings))
    if any(_needs_reading(item, choices) for item in findings) or open_questions(findings, choices):
        return False
    codes = claim(await latest_codes(db, note.id, BILLED), findings, choices)
    return not await needs_a_person(db, note, codes, findings)


def _needs_reading(item: Finding, choices: Mapping[str, str]) -> bool:
    if item.kind != DIAGNOSIS_KIND:
        return False
    if item.action == ADD_ACTION:
        return choices[item.key] in ACCEPTING_CHOICES
    return MEAT_ELEMENTS_KEY in item.detail and not has_verified_meat(item.detail)
