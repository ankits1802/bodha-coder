from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import VOIDED, AddendumRequest, Decision, Note, ProviderAttestation, Suggestion
from app.models.review_rounds import CHANGED
from app.services.auto_approval import auto_approve, auto_approve_eligible
from app.services.code_sets import codes_edited, latest_codes
from app.services.estimates import impact_cents
from app.services.findings import Finding
from app.services.override_reasons import agrees_with_bodha
from app.services.round_members import leave_if_moved, sampling_closed
from app.services.routing import choices_for, claim, has_diagnosis_codes, is_sampleable, level_group, place
from app.services.same_visits import open_same_visits, same_visit_partners

SETTLED_STATUSES = ("approved", "exported")
KEPT_ANSWER = "keep"
FROZEN_STATUSES = (*SETTLED_STATUSES, VOIDED)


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
    return [finding_from(row) for row in rows]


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
    if note.status in FROZEN_STATUSES or note.current_analysis_id is None:
        return
    findings = await current_findings(db, note)
    billed = await latest_codes(db, note.id, "billed")
    diagnoses = has_diagnosis_codes(billed)
    placement = place(
        findings,
        flagged=note.flag_reason is not None,
        cleared=note.compliance_cleared_by is not None,
        awaiting_provider=await awaiting_provider(db, note.id),
        billed_diagnoses=diagnoses,
        returned=note.returned_at is not None,
        same_visit=bool(await open_same_visits(db, note)),
    )
    note.lane, note.lane_reason, note.headline = placement.lane, placement.reason, placement.headline
    decisions = await current_decisions(db, note.id)
    departed = not agrees_with_bodha(findings, decisions)
    note.status = "ready"
    note.level_group = level_group(findings)
    note.sampleable = is_sampleable(findings, placement, billed_diagnoses=diagnoses) and not (
        departed or await _kept_from_sampling(db, note)
    )
    await leave_if_moved(db, note, CHANGED if departed else None)
    derived = claim(billed, findings, choices_for(findings, decisions))
    note.impact_cents = impact_cents(derived, billed, note.place_code, note.service_date)
    if await auto_approve_eligible(db, note):
        await auto_approve(db, note)


async def refresh_visit_partners(db: AsyncSession, note: Note) -> None:
    for partner in await same_visit_partners(db, note):
        await refresh_placement(db, partner)


async def _kept_from_sampling(db: AsyncSession, note: Note) -> bool:
    if await kept_by_provider(db, note.id) or await codes_edited(db, note.id, "billed"):
        return True
    return await sampling_closed(db, note)
