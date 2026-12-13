from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import VOIDED, AddendumRequest, Decision, Note, ProviderAttestation, Suggestion
from app.models.review_rounds import BILLED_HIGHER, BILLED_LOWER, CHANGED, LEVEL_CORRECT
from app.services.audit_guard import is_audit_note
from app.services.audit_wording import aligned_findings
from app.services.auto_approval import approve_if_eligible
from app.services.auto_assignment import assign_on_placement
from app.services.code_sets import codes_edited, latest_codes
from app.services.estimates import impact_cents
from app.services.findings import Finding
from app.services.override_reasons import agrees_with_bodha
from app.services.round_members import leave_if_moved, lock_open_rounds, sampling_closed
from app.services.routing import choices_for, claim, has_diagnosis_codes, is_sampleable, level_group, place
from app.services.same_visits import open_same_visits, same_visit_partners

SETTLED_STATUSES = ("approved", "exported")
KEPT_ANSWER = "keep"
READY = "ready"
FROZEN_STATUSES = (*SETTLED_STATUSES, VOIDED)
AUDIT_HEADLINES = {BILLED_HIGHER: "Billed too high", BILLED_LOWER: "Billed too low", LEVEL_CORRECT: "Level correct"}
AUDIT_UNLEVELLED = "Visit level not confirmed"


def finding_from(row: Suggestion) -> Finding:
    detail = dict(row.detail)
    default_choice = detail.pop("default_choice", "accept")
    return Finding(
        kind=row.kind,
        key=row.key,
        action=row.action,
        title=row.title,
        reasoning=row.reasoning,
        code_before=row.code_before,
        code_after=row.code_after,
        evidence=tuple(row.evidence),
        severity=row.severity,
        detail=detail,
        default_choice=default_choice,
    )


async def current_findings(db: AsyncSession, note: Note) -> list[Finding]:
    if note.current_analysis_id is None:
        return []
    rows = await db.scalars(select(Suggestion).where(Suggestion.analysis_id == note.current_analysis_id))
    return aligned_findings([finding_from(row) for row in rows])


async def current_decisions(db: AsyncSession, note_id: str) -> dict[str, str]:
    rows = await db.scalars(select(Decision).where(Decision.note_id == note_id).order_by(Decision.created_at))
    return {row.suggestion_key: row.choice for row in rows}


async def awaiting_provider(db: AsyncSession, note_id: str) -> bool:
    found = await db.scalar(
        select(AddendumRequest.id).where(AddendumRequest.note_id == note_id, AddendumRequest.status == "sent").limit(1)
    )
    return found is not None


async def kept_by_provider(db: AsyncSession, note_id: str) -> bool:
    found = await db.scalar(
        select(ProviderAttestation.id)
        .where(ProviderAttestation.note_id == note_id, ProviderAttestation.answer == KEPT_ANSWER)
        .limit(1)
    )
    return found is not None


async def refresh_placement(db: AsyncSession, note: Note) -> None:
    if note.status != READY or note.current_analysis_id is None:
        return
    findings = await current_findings(db, note)
    if is_audit_note(note):
        _place_for_audit(note, findings)
        return
    billed = await latest_codes(db, note.id, "billed")
    diagnoses = has_diagnosis_codes(billed)
    same_visit = bool(await open_same_visits(db, note))
    placement = place(
        findings,
        flagged=note.flag_reason is not None,
        cleared=note.compliance_cleared_by is not None,
        awaiting_provider=await awaiting_provider(db, note.id),
        billed_diagnoses=diagnoses,
        returned=note.returned_at is not None,
        same_visit=same_visit,
    )
    note.lane, note.lane_reason, note.headline = placement.lane, placement.reason, placement.headline
    decisions = await current_decisions(db, note.id)
    departed = not agrees_with_bodha(findings, decisions)
    note.level_group = level_group(findings)
    note.sampleable = is_sampleable(findings, placement, billed_diagnoses=diagnoses) and not (
        departed or await _kept_from_sampling(db, note)
    )
    await leave_if_moved(db, note, CHANGED if departed else None)
    derived = claim(billed, findings, choices_for(findings, decisions))
    note.impact_cents = impact_cents(derived, billed, note.place_code, note.service_date)
    await approve_if_eligible(db, note, same_visit=same_visit)


async def place_read(db: AsyncSession, note: Note) -> None:
    if note.status not in FROZEN_STATUSES:
        note.status = READY
    partners = await locked_visit_partners(db, [note])
    await refresh_placement(db, note)
    await assign_on_placement(db, note)
    await refresh_placements(db, partners)


async def locked_visit_partners(db: AsyncSession, notes: Sequence[Note]) -> list[Note]:
    own = {note.id for note in notes}
    found: dict[str, Note] = {}
    for note in notes:
        partners = await same_visit_partners(db, note)
        found.update({item.id: item for item in partners if item.id not in own})
    await lock_open_rounds(db, sorted(own | set(found)))
    return [found[key] for key in sorted(found)]


async def refresh_placements(db: AsyncSession, notes: Sequence[Note]) -> None:
    for note in notes:
        await refresh_placement(db, note)


def _place_for_audit(note: Note, findings: list[Finding]) -> None:
    note.lane, note.lane_reason, note.sampleable = None, None, False
    note.level_group = level_group(findings)
    note.headline = AUDIT_HEADLINES.get(note.level_group or "", AUDIT_UNLEVELLED)


async def _kept_from_sampling(db: AsyncSession, note: Note) -> bool:
    if await kept_by_provider(db, note.id) or await codes_edited(db, note.id, "billed"):
        return True
    return await sampling_closed(db, note)
