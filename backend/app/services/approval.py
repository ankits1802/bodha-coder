from __future__ import annotations

from collections.abc import Iterable, Mapping, Set
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.adapters.seal_keys import RecordSigner
from app.codes.billing_codes import Code, format_code_list
from app.core.deps import Actor
from app.core.errors import Conflict, Forbidden, Invalid
from app.models import AddendumRequest, CodeSet, Note, Provider, utcnow
from app.models.review_rounds import AGREED, CHANGED
from app.services.audit_guard import is_audit_note
from app.services.audit_log import record_access
from app.services.audit_verdicts import AUDITED_ACTION, Verdict, record_verdict, verdict_detail
from app.services.billed_code_checks import keeps_with_reason
from app.services.claim_problems import needs_a_person
from app.services.claim_snapshots import approver_of, write_snapshot
from app.services.claim_versions import refuse_changed_claim
from app.services.code_sets import next_revision
from app.services.compliance_clearance import clear_note
from app.services.compliance_queries import FLAGGER_REFUSED
from app.services.finding import VISIT_KIND
from app.services.findings import Finding
from app.services.level_changes import level_request
from app.services.note_returns import undecided_items
from app.services.override_reasons import (
    OTHER_REASON,
    OverrideReason,
    Reasoned,
    agrees_with_bodha,
    checked_reason,
    departs_from_bodha,
    missing_reasons,
)
from app.services.placement import current_decisions, current_findings
from app.services.provider_messages import send_now_safely
from app.services.review_actions import allowed_choices, current_claim, new_decision, note_for, open_note
from app.services.round_members import SampleCheck, kept_by_round, on_approved
from app.services.same_visits import held_note_ids, open_same_visits
from app.services.sealed_records import APPROVAL_EVENT, COMPLIANCE_EVENT
from app.services.sealing import person_signer, seal_snapshot
from app.services.signatures import person_signature
from app.services.standing_choices import standing_decisions

__all__ = [
    "APPROVED_REASON",
    "COMPLIANCE_DECISIONS",
    "ROUND_STATEMENT",
    "SAME_VISIT_REFUSAL",
    "SHARED_ROUND_STATEMENT",
    "SIGNED_STATEMENTS",
    "UNCONFIRMED_REFUSAL",
    "Signing",
    "approve",
    "approve_in_round",
    "approve_many",
    "compliance_decision",
    "is_unconfirmed",
    "latest_reasoned",
]

APPROVED_REASON = "approved"
ROUND_REASON = "round"
UNCONFIRMED_REFUSAL = (
    "fix the billed codes Bodha could not confirm before approving; a visit level or a procedure code can be kept "
    "with a reason"
)
MISSING_REASONS = "choose a reason for each choice that departs from Bodha before approving"
UNDECIDED_RETURN = "decide again on what compliance returned before approving"
SAME_VISIT_REFUSAL = "another note holds the same visit; void one of them or confirm separate visits before approving"
RETURNED_ALONE = "a note returned by compliance is approved on its own"
AWAITING_COMPLIANCE = "this note is waiting for compliance, so only compliance can approve it"
COMPLIANCE_DECISIONS = ("confirm", "keep")
APPROVE_LANE = "approve"
ACCEPT = "accept"
ROUND_STATEMENT = "I approve this claim in a review round whose random sample I checked and found right."
SHARED_ROUND_STATEMENT = "I approve this claim in a review round whose random sample was checked and found right."
SIGNED_STATEMENTS = {
    APPROVED_REASON: "I approve this claim as coded from the documentation.",
    "compliance confirm": "I confirm this claim after compliance review.",
    "compliance keep": "I keep the billed visit level after compliance review.",
}


@dataclass(frozen=True)
class Signing:
    reason: str
    event: str
    statement: str
    basis: str | None = None
    round_id: str | None = None
    claim_seen: str | None = None


@dataclass(frozen=True)
class Approval:
    note: Note
    findings: list[Finding]
    request: AddendumRequest | None


async def approve(
    db: AsyncSession,
    messenger: Messenger,
    signer: RecordSigner,
    actor: Actor,
    note_id: str,
    *,
    reason: str = APPROVED_REASON,
    event: str = APPROVAL_EVENT,
    held: Set[str] | None = None,
    claim_seen: str | None = None,
) -> Note:
    signing = Signing(reason, event, SIGNED_STATEMENTS[reason], claim_seen=claim_seen)
    approval = await _approve_one(db, signer, actor, note_id, signing, held=held)
    if approval.request is not None:
        await _ask_providers(db, messenger, {approval.request.provider_id})
        await db.refresh(approval.note)
    return approval.note


async def _ask_providers(db: AsyncSession, messenger: Messenger, provider_ids: Iterable[str]) -> None:
    for provider_id in sorted(provider_ids):
        provider = await db.get_one(Provider, provider_id, populate_existing=True)
        await send_now_safely(db, messenger, provider, utcnow())


async def _approve_one(
    db: AsyncSession, signer: RecordSigner, actor: Actor, note_id: str, signing: Signing, *, held: Set[str] | None
) -> Approval:
    approval = await _signed_approval(db, signer, actor, note_id, signing, held=held)
    agreed = agrees_with_bodha(approval.findings, await current_decisions(db, approval.note, approval.findings))
    await on_approved(db, approval.note, SampleCheck(AGREED if agreed else CHANGED, actor.user.id))
    await db.commit()
    return approval


async def approve_in_round(
    db: AsyncSession, signer: RecordSigner, actor: Actor, note_id: str, signing: Signing, *, held: Set[str]
) -> AddendumRequest | None:
    approval = await _signed_approval(db, signer, actor, note_id, signing, held=held)
    await on_approved(db, approval.note, None)
    await db.commit()
    return approval.request


async def _signed_approval(
    db: AsyncSession, signer: RecordSigner, actor: Actor, note_id: str, signing: Signing, *, held: Set[str] | None
) -> Approval:
    note = await open_note(db, actor, note_id)
    if note.lane == "compliance" and signing.event == APPROVAL_EVENT:
        raise Conflict(AWAITING_COMPLIANCE)
    signature = await person_signature(db, actor)
    findings = await current_findings(db, note)
    codes = await current_claim(db, note)
    refuse_changed_claim(note, codes, signing.claim_seen)
    await _refuse_unready(db, note, findings, held)
    if not codes:
        raise Conflict("there are no codes to bill")
    if is_audit_note(note):
        await _audit_verdict(db, actor, note, codes, findings, signing=signing)
        return Approval(note, findings, None)
    final_set = await _final_set(db, actor, note, codes, signing.reason)
    note.status, note.lane, note.lane_reason, note.headline = "approved", None, None, "Approved"
    note.approved_by, note.approved_at, note.returned_at = actor.user.id, utcnow(), None
    snapshot = await write_snapshot(db, note, final_set, approver_of(actor), findings)
    signed_by = person_signer(actor, signature)
    await seal_snapshot(db, signer, signed_by, snapshot, event=signing.event, statement=signing.statement)
    parts = (format_code_list(codes), f"snapshot {snapshot.revision}", signing.basis)
    record_access(db, actor, "approved", note_id=note.id, detail=" · ".join(part for part in parts if part)[:300])
    request = await level_request(db, actor, note, snapshot=snapshot, findings=findings)
    return Approval(note, findings, request)


async def _audit_verdict(
    db: AsyncSession, actor: Actor, note: Note, codes: tuple[Code, ...], findings: list[Finding], *, signing: Signing
) -> None:
    verdict = Verdict(ROUND_REASON if signing.round_id else signing.reason, signing.round_id)
    row = await record_verdict(db, note, codes, findings, by=approver_of(actor), verdict=verdict)
    record_access(db, actor, AUDITED_ACTION, note_id=note.id, detail=verdict_detail(row))


async def approve_many(
    db: AsyncSession,
    messenger: Messenger,
    signer: RecordSigner,
    actor: Actor,
    note_ids: list[str],
    *,
    readings: Mapping[str, str] | None = None,
) -> list[str]:
    seen = readings or {}
    await person_signature(db, actor)
    notes = [await note_for(db, actor, note_id) for note_id in dict.fromkeys(note_ids)]
    if any(note.returned_at is not None for note in notes):
        raise Conflict(RETURNED_ALONE)
    held = await held_note_ids(db, notes)
    signing = Signing(APPROVED_REASON, APPROVAL_EVENT, SIGNED_STATEMENTS[APPROVED_REASON])
    approved: list[str] = []
    asked: set[str] = set()
    for note in notes:
        await db.refresh(note)
        reread = note.current_analysis_id != seen.get(note.id, note.current_analysis_id)
        if note.lane != APPROVE_LANE or reread or note.id in held or await kept_by_round(db, note):
            continue
        if await needs_a_person(db, note, await current_claim(db, note), await current_findings(db, note)):
            continue
        approval = await _approve_one(db, signer, actor, note.id, signing, held=held)
        approved.append(note.id)
        if approval.request is not None:
            asked.add(approval.request.provider_id)
    await _ask_providers(db, messenger, asked)
    return approved


async def compliance_decision(
    db: AsyncSession,
    messenger: Messenger,
    signer: RecordSigner,
    actor: Actor,
    note_id: str,
    *,
    decision: str,
    reason: str | None,
    override: OverrideReason | None = None,
    claim_seen: str | None = None,
) -> Note:
    if decision not in COMPLIANCE_DECISIONS:
        raise Invalid(f"{decision} is not a compliance decision")
    note = await open_note(db, actor, note_id)
    if note.lane != "compliance":
        raise Conflict("this note is not waiting for compliance")
    if note.flagged_by == actor.user.id:
        raise Forbidden(FLAGGER_REFUSED)
    refuse_changed_claim(note, await current_claim(db, note), claim_seen)
    given = override or (checked_reason(OTHER_REASON, reason) if reason else None)
    if decision == "confirm":
        await _confirm_visit(db, actor, note, given)
    elif given is None or not reason:
        raise Invalid("explain why the billed level is kept")
    else:
        db.add(new_decision(note, actor, VISIT_KIND, "keep", given))
    await db.flush()
    if reason:
        record_access(db, actor, f"compliance {decision}", note_id=note.id, detail=reason)
    clear_note(note, actor.user.id)
    reason_given = f"compliance {decision}"
    return await approve(db, messenger, signer, actor, note_id, reason=reason_given, event=COMPLIANCE_EVENT)


async def _confirm_visit(db: AsyncSession, actor: Actor, note: Note, reason: OverrideReason | None) -> None:
    findings = await current_findings(db, note)
    visit = next((item for item in findings if item.kind == VISIT_KIND), None)
    if visit is None or ACCEPT not in allowed_choices(visit):
        return
    if (await current_decisions(db, note, findings)).get(VISIT_KIND) == ACCEPT:
        return
    needed = reason if departs_from_bodha(visit, ACCEPT) else None
    db.add(new_decision(note, actor, VISIT_KIND, ACCEPT, needed))


def is_unconfirmed(finding: Finding, reasoned: Mapping[str, Reasoned]) -> bool:
    if finding.action != "review" or not finding.code_before:
        return False
    decided = reasoned.get(finding.key)
    kept = decided is not None and decided.choice == "keep" and decided.reason is not None
    return not (kept and keeps_with_reason(finding))


async def latest_reasoned(db: AsyncSession, note: Note, findings: list[Finding]) -> dict[str, Reasoned]:
    rows = await standing_decisions(db, note, findings)
    return {row.suggestion_key: Reasoned(row.suggestion_key, row.choice, row.override_reason) for row in rows}


async def _refuse_unready(db: AsyncSession, note: Note, findings: list[Finding], held: Set[str] | None) -> None:
    reasoned = await latest_reasoned(db, note, findings)
    if any(is_unconfirmed(item, reasoned) for item in findings):
        raise Conflict(UNCONFIRMED_REFUSAL)
    if await _held_for_provider(db, note.id):
        raise Conflict("this claim is held until the provider answers")
    missing = missing_reasons(findings, reasoned)
    if missing:
        raise Conflict(f"{MISSING_REASONS}: {', '.join(missing)}")
    if await undecided_items(db, note, findings):
        raise Conflict(UNDECIDED_RETURN)
    if await _same_visit(db, note, held):
        raise Conflict(SAME_VISIT_REFUSAL)


async def _same_visit(db: AsyncSession, note: Note, held: Set[str] | None) -> bool:
    if held is not None:
        return note.id in held
    return bool(await open_same_visits(db, note))


async def _final_set(db: AsyncSession, actor: Actor, note: Note, codes: tuple[Code, ...], reason: str) -> CodeSet:
    final_set = CodeSet(
        note_id=note.id,
        kind="final",
        revision=await next_revision(db, CodeSet, note.id, kind="final"),
        codes=[code.as_json() for code in codes],
        reason=reason,
        actor_id=actor.user.id,
        actor_role=actor.role,
    )
    db.add(final_set)
    await db.flush()
    return final_set


async def _held_for_provider(db: AsyncSession, note_id: str) -> bool:
    held = await db.scalar(
        select(AddendumRequest.id).where(
            AddendumRequest.note_id == note_id, AddendumRequest.status == "sent", AddendumRequest.hold_claim.is_(True)
        )
    )
    return held is not None
