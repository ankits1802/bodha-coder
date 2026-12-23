from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.adapters.seal_keys import RecordSigner
from app.core.deps import Actor
from app.core.errors import Conflict
from app.models import Note, Provider, utcnow
from app.models.review_rounds import APPROVABLE, APPROVED, BILLED_LOWER, ReviewRound, RoundNote
from app.services.approval import APPROVED_REASON, ROUND_STATEMENT, SHARED_ROUND_STATEMENT, Signing, approve_in_round
from app.services.audit_log import record_activity
from app.services.billed_from_note import visit_code_from_note
from app.services.claim_problems import needs_a_person
from app.services.code_sets import latest_codes
from app.services.finding import VISIT_KIND, Finding
from app.services.override_reasons import departs_from_bodha
from app.services.placement import current_decisions, current_findings
from app.services.provider_channels import reachable_channel
from app.services.provider_messages import send_now_safely
from app.services.review_actions import new_decision
from app.services.review_rounds import ROUND_PAGE, round_for
from app.services.round_members import live_member, locked_round, skip
from app.services.routing import choices_for, claim
from app.services.same_visits import held_note_ids
from app.services.sealed_records import APPROVAL_EVENT

__all__ = ["NOT_APPROVABLE", "ROUND_APPROVED", "RoundOutcome", "approve_round", "level_waits_for_coder"]

ACCEPT = "accept"
KEEP = "keep"
BILLED = "billed"
ROUND_APPROVED = "review round approved"
NOT_APPROVABLE = "check every sampled note before approving the round"


@dataclass(frozen=True)
class RoundOutcome:
    approved: list[str]
    skipped: list[str]
    more: bool


@dataclass(frozen=True)
class RoundPlan:
    round_id: str
    level_group: str
    signing: Signing
    raise_level: bool
    held: frozenset[str]
    asks_provider: bool


@dataclass(frozen=True)
class MemberOutcome:
    approved: bool
    asked: str | None = None


async def approve_round(
    db: AsyncSession, messenger: Messenger, signer: RecordSigner, actor: Actor, round_id: str
) -> RoundOutcome:
    round_ = await round_for(db, actor, round_id)
    if round_.status != APPROVABLE:
        raise Conflict(NOT_APPROVABLE)
    page = await _page(db, round_.id)
    plan = await _plan(db, actor, round_, page)
    approved, skipped, asked = [], [], set()
    for note_id in page:
        outcome = await _approve_member(db, signer, actor, plan, note_id)
        if outcome is None:
            continue
        (approved if outcome.approved else skipped).append(note_id)
        if outcome.asked is not None:
            asked.add(outcome.asked)
    more = await _finish(db, actor, round_.id, (len(approved), len(skipped)))
    for provider_id in sorted(asked):
        provider = await db.get_one(Provider, provider_id, populate_existing=True)
        await send_now_safely(db, messenger, provider, utcnow())
    return RoundOutcome(approved, skipped, more)


async def _plan(db: AsyncSession, actor: Actor, round_: ReviewRound, page: list[str]) -> RoundPlan:
    checked = await db.scalar(
        select(RoundNote.id).where(RoundNote.round_id == round_.id, RoundNote.checked_by == actor.user.id).limit(1)
    )
    statement = ROUND_STATEMENT if checked is not None else SHARED_ROUND_STATEMENT
    signing = Signing(APPROVED_REASON, APPROVAL_EVENT, statement, basis=f"round {round_.id}", round_id=round_.id)
    audit = round_.project_id is not None
    raise_level = round_.level_group == BILLED_LOWER and (audit or actor.own_practice.ask_raise_approval)
    notes = list((await db.scalars(select(Note).where(Note.id.in_(page)))).all())
    held = frozenset(await held_note_ids(db, notes))
    return RoundPlan(round_.id, round_.level_group, signing, raise_level, held, asks_provider=raise_level and not audit)


async def _page(db: AsyncSession, round_id: str) -> list[str]:
    live = select(RoundNote.note_id).where(RoundNote.round_id == round_id, RoundNote.released_at.is_(None))
    return list(await db.scalars(live.order_by(RoundNote.note_id).limit(ROUND_PAGE)))


async def _approve_member(
    db: AsyncSession, signer: RecordSigner, actor: Actor, plan: RoundPlan, note_id: str
) -> MemberOutcome | None:
    note = await db.get_one(Note, note_id, with_for_update=True, populate_existing=True)
    round_ = await locked_round(db, plan.round_id)
    member = await live_member(db, plan.round_id, note_id)
    if member is None or round_.status != APPROVABLE:
        await db.commit()
        return None
    if not await _approvable(db, note, member, plan):
        skip(member)
        await db.commit()
        return MemberOutcome(approved=False)
    if plan.level_group == BILLED_LOWER:
        await _record_level(db, note, actor, plan)
    request = await approve_in_round(db, signer, actor, note_id, plan.signing, held=plan.held)
    return MemberOutcome(approved=True, asked=request.provider_id if request is not None else None)


async def _record_level(db: AsyncSession, note: Note, actor: Actor, plan: RoundPlan) -> None:
    findings = await current_findings(db, note)
    chosen = await current_decisions(db, note, findings)
    if VISIT_KIND in chosen and (not plan.raise_level or chosen[VISIT_KIND] == ACCEPT):
        return
    choice = ACCEPT if plan.raise_level else choices_for(findings, chosen)[VISIT_KIND]
    db.add(new_decision(note, actor, VISIT_KIND, choice, None))
    await db.flush()


async def _approvable(db: AsyncSession, note: Note, member: RoundNote, plan: RoundPlan) -> bool:
    same = note.current_analysis_id == member.analysis_id and note.level_group == plan.level_group
    if note.status != "ready" or not note.sampleable or not same or note.id in plan.held:
        return False
    if await visit_code_from_note(db, note.id) or await _claim_has_a_problem(db, note, plan):
        return False
    findings = await current_findings(db, note)
    if plan.raise_level and level_waits_for_coder(findings, await current_decisions(db, note, findings)):
        return False
    return not plan.asks_provider or reachable_channel(await db.get_one(Provider, note.provider_id)) is not None


def level_waits_for_coder(findings: Iterable[Finding], decisions: Mapping[str, str]) -> bool:
    chosen = decisions.get(VISIT_KIND)
    needs_reason = any(item.kind == VISIT_KIND and departs_from_bodha(item, ACCEPT) for item in findings)
    return chosen == KEEP or (needs_reason and chosen != ACCEPT)


async def _claim_has_a_problem(db: AsyncSession, note: Note, plan: RoundPlan) -> bool:
    findings = await current_findings(db, note)
    choices = choices_for(findings, await current_decisions(db, note, findings))
    if plan.raise_level:
        choices = {**choices, VISIT_KIND: ACCEPT}
    codes = claim(await latest_codes(db, note.id, BILLED), findings, choices)
    return await needs_a_person(db, note, codes, findings)


async def _finish(db: AsyncSession, actor: Actor, round_id: str, counts: tuple[int, int]) -> bool:
    round_ = await locked_round(db, round_id)
    live = select(func.count()).select_from(RoundNote)
    left = await db.scalar(live.where(RoundNote.round_id == round_id, RoundNote.released_at.is_(None))) or 0
    if not left and round_.status == APPROVABLE:
        round_.status, round_.approved_by, round_.approved_at = APPROVED, actor.user.id, utcnow()
    approved, skipped = counts
    more = ", more to approve" if left else ""
    detail = f"{round_.level_group} round {round_.id}: {approved} approved, {skipped} left for review{more}"
    record_activity(db, actor, ROUND_APPROVED, practice_id=round_.practice_id, detail=detail)
    await db.commit()
    return left > 0
