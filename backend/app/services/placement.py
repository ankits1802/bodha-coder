from __future__ import annotations

from collections.abc import Iterable, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.billing_codes import Code
from app.models import VOIDED, AddendumRequest, Analysis, CodeSet, Note, ProviderAttestation, Suggestion
from app.models.notes import AUDITED, SETTLED_STATUSES
from app.models.review_rounds import CHANGED
from app.services.audit_guard import is_audit_note
from app.services.audit_wording import aligned_findings
from app.services.auto_approval import approve_if_eligible
from app.services.auto_assignment import assign_on_placement
from app.services.billed_from_note import visit_code_from_note
from app.services.claim_problems import needs_a_person
from app.services.code_sets import codes_edited, latest_codes, received_revision
from app.services.compliance_clearance import carry_clearance, clearance_holds
from app.services.estimates import impact_cents
from app.services.finding import VISIT_KIND
from app.services.findings import Finding
from app.services.override_reasons import agrees_with_bodha
from app.services.round_members import leave_if_moved, lock_open_rounds, sampling_closed
from app.services.routing import (
    choices_for,
    claim,
    has_diagnosis_codes,
    is_sampleable,
    level_group,
    levels_above,
    place,
    without_provider,
)
from app.services.same_visits import open_same_visits, same_visit_partners
from app.services.standing_choices import finding_from, standing_decisions
from app.services.visit_level import billed_visit

KEPT_ANSWER = "keep"
READY = "ready"
FROZEN_STATUSES = (*SETTLED_STATUSES, VOIDED, AUDITED)


async def current_findings(db: AsyncSession, note: Note) -> list[Finding]:
    if note.current_analysis_id is None:
        return []
    rows = await db.scalars(select(Suggestion).where(Suggestion.analysis_id == note.current_analysis_id))
    return aligned_findings([finding_from(row) for row in rows])


async def current_decisions(db: AsyncSession, note: Note, findings: Iterable[Finding]) -> dict[str, str]:
    return {row.suggestion_key: row.choice for row in await standing_decisions(db, note, findings)}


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
    audit = is_audit_note(note)
    billed = await latest_codes(db, note.id, "billed")
    diagnoses = has_diagnosis_codes(billed)
    same_visit = bool(await open_same_visits(db, note))
    placement = place(
        findings,
        flagged=note.flag_reason is not None,
        cleared=await clearance_holds(db, note, findings),
        awaiting_provider=not audit and await awaiting_provider(db, note.id),
        billed_diagnoses=diagnoses,
        returned=note.returned_at is not None,
        same_visit=same_visit,
        uploaded_gap=await _uploaded_gap(db, note, findings),
    )
    placed = without_provider(placement) if audit else placement
    note.lane, note.lane_reason, note.headline = placed.lane, placed.reason, placed.headline
    decisions = await current_decisions(db, note, findings)
    departed = not agrees_with_bodha(findings, decisions)
    derived = claim(billed, findings, choices_for(findings, decisions))
    note.level_group = level_group(findings)
    note.sampleable = is_sampleable(findings, placement, billed_diagnoses=diagnoses) and not (
        departed or await _kept_from_sampling(db, note) or await needs_a_person(db, note, derived, findings)
    )
    await leave_if_moved(db, note, CHANGED if departed else None)
    note.impact_cents = impact_cents(derived, billed, note.place_code, note.service_date)
    await approve_if_eligible(db, note, same_visit=same_visit)


async def received_codes(db: AsyncSession, note_id: str) -> tuple[Code, ...]:
    billed = select(CodeSet).where(CodeSet.note_id == note_id, CodeSet.kind == "billed").order_by(CodeSet.revision)
    rows = list((await db.scalars(billed)).all())
    return tuple(Code.from_json(item) for item in received_revision(rows).codes) if rows else ()


async def _uploaded_gap(db: AsyncSession, note: Note, findings: Iterable[Finding]) -> int:
    if not await codes_edited(db, note.id, "billed"):
        return 0
    uploaded = billed_visit(await received_codes(db, note.id))
    if uploaded is None:
        return 0
    current = select(Analysis.response_key).where(Analysis.id == note.current_analysis_id).scalar_subquery()
    reading = select(Analysis.id).where(Analysis.note_id == note.id, Analysis.response_key == current)
    first = await db.scalars(
        select(Suggestion).where(
            Suggestion.analysis_id.in_(reading), Suggestion.kind == VISIT_KIND, Suggestion.code_before == uploaded
        )
    )
    visits = [*(item for item in findings if item.kind == VISIT_KIND), *(finding_from(row) for row in first)]
    return max((levels_above(uploaded, visit) for visit in visits), default=0)


async def place_read(db: AsyncSession, note: Note) -> None:
    if note.status not in FROZEN_STATUSES:
        note.status = READY
    partners = await locked_visit_partners(db, [note])
    await carry_clearance(db, note, await current_findings(db, note))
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


async def _kept_from_sampling(db: AsyncSession, note: Note) -> bool:
    if await kept_by_provider(db, note.id) or await codes_edited(db, note.id, "billed"):
        return True
    if await visit_code_from_note(db, note.id):
        return True
    return await sampling_closed(db, note)
