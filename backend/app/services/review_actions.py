from __future__ import annotations

from collections.abc import Mapping, Sequence

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.contracts import ReviewReport
from app.codes.billing_codes import Code, InvalidPointers, format_code_list, parse_code_list, with_pointers
from app.codes.icd import IcdCatalog, format_icd
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.core.plurals import counted
from app.models import LEVEL_CHANGE_PURPOSE, AddendumRequest, Analysis, CodeSet, Decision, Note, utcnow
from app.models.notes import AUDITED
from app.services.analysis import latest_codes, next_revision, request_analysis
from app.services.analysis_records import billed_context, derive_analysis, level_unread, save_findings
from app.services.audit_guard import in_scope
from app.services.audit_log import record_access
from app.services.billed_from_note import code_waiting_in_note
from app.services.claim_status import claim_states, is_open
from app.services.code_sets import EDITED_BY_PERSON
from app.services.coding_conventions import encounter_of
from app.services.copied_text import is_templated_time
from app.services.findings import Finding, build_findings
from app.services.note_change_history import record_note_change
from app.services.override_reasons import OverrideReason, departs_from_bodha, reason_text
from app.services.pattern_findings import kept_outside_ai, pattern_findings
from app.services.payers import payer_changed
from app.services.placement import current_decisions, current_findings, refresh_placement
from app.services.pointer_decisions import POINTER_CHOICE, POINTER_KEY, pointer_key, read_pointer_key
from app.services.reading_versions import is_outdated
from app.services.repeat_visit_refresh import refresh_later_visits
from app.services.routing import choices_for, claim
from app.services.visit_types import VISIT_TYPE_READ, follow_billed_codes

INFO_KINDS = ("cdi_gap", "audit_risk", "audit_finding", "mips")
REOPENABLE = ("approved", AUDITED)
WITH_CLEARINGHOUSE = "this visit's claim is with the clearinghouse; reopen it if the claim comes back rejected"
RETRY_LIMIT = 500
PAYER_READ = "payer"
PROMPT_READ = "prompt"
NOTE_CODE_READ = "billed code in note"
LEVEL_READ = "visit level"
OVERRIDE_ACTION = "override reason"
BILLED_REASON = "billed_codes"
READ_AGAIN_ACTIONS = {
    PAYER_READ: "read again with payer",
    PROMPT_READ: "read again with the current prompt",
    NOTE_CODE_READ: "read again with the code in the note",
    LEVEL_READ: "read again for the visit level",
}


def allowed_choices(finding: Finding) -> tuple[str, ...]:
    if finding.kind in INFO_KINDS or finding.action in ("keep", "review", "not_applicable", "info"):
        return ("keep",)
    if finding.kind == "cdi_query":
        return ("ask", "skip")
    if finding.action == "add":
        return ("add", "skip") if finding.kind == "diagnosis" else ("accept", "keep")
    if finding.action == "ask":
        return ("ask", "keep") if finding.code_before else ("ask", "skip")
    return ("accept", "keep")


async def note_for(db: AsyncSession, actor: Actor, note_id: str, *, locked: bool = False) -> Note:
    note = await db.get(Note, note_id, with_for_update=locked, populate_existing=locked)
    if note is None or note.practice_id != actor.practice_id:
        raise NotFound("note not found")
    return note


def new_decision(note: Note, actor: Actor, key: str, choice: str, reason: OverrideReason | None) -> Decision:
    return Decision(
        note_id=note.id,
        analysis_id=note.current_analysis_id,
        suggestion_key=key,
        choice=choice,
        actor_id=actor.user.id,
        actor_role=actor.role,
        override_reason=reason.reason if reason else None,
        override_note=reason.note if reason else None,
    )


async def decide(
    db: AsyncSession,
    actor: Actor,
    note_id: str,
    choices: Mapping[str, str],
    reasons: Mapping[str, OverrideReason] | None = None,
) -> Note:
    note = await open_note(db, actor, note_id)
    findings = {finding.key: finding for finding in await current_findings(db, note)}
    given = dict(reasons or {})
    stray = sorted(set(given) - set(choices))
    if stray:
        raise Invalid(f"a reason needs a choice: {', '.join(stray)}")
    for key, choice in choices.items():
        finding = _decidable(findings, key, choice)
        reason = given.get(key)
        if reason is not None and not departs_from_bodha(finding, choice):
            raise Invalid(f"{choice} on {key} follows Bodha and takes no override reason")
        db.add(new_decision(note, actor, key, choice, reason))
        if reason is not None:
            record_access(db, actor, OVERRIDE_ACTION, note_id=note.id, detail=override_detail(key, choice, reason))
    await db.flush()
    await refresh_placement(db, note)
    await db.commit()
    return note


def override_detail(subject: str, choice: str | None, reason: OverrideReason) -> str:
    said = reason_text(reason.reason, reason.note) or ""
    return " · ".join(part for part in (subject, choice, said) if part)[:300]


def _decidable(findings: Mapping[str, Finding], key: str, choice: str) -> Finding:
    finding = findings.get(key)
    if finding is None:
        raise Invalid(f"unknown suggestion {key}")
    if choice not in allowed_choices(finding):
        raise Invalid(f"{choice} is not allowed for {key}")
    return finding


async def current_claim(db: AsyncSession, note: Note) -> tuple[Code, ...]:
    findings = await current_findings(db, note)
    choices = choices_for(findings, await current_decisions(db, note.id))
    derived = claim(await latest_codes(db, note.id, "billed"), findings, choices)
    return with_pointers(derived, await stored_pointers(db, note.id))


async def stored_pointers(db: AsyncSession, note_id: str) -> dict[str, tuple[str, ...]]:
    keys = await db.scalars(
        select(Decision.suggestion_key)
        .where(Decision.note_id == note_id, Decision.suggestion_key.startswith(POINTER_KEY))
        .order_by(Decision.created_at)
    )
    return dict(parsed for key in keys if (parsed := read_pointer_key(key)) is not None)


async def save_pointers(
    db: AsyncSession, actor: Actor, note_id: str, lines: Sequence[tuple[str, Sequence[str]]], reason: OverrideReason
) -> Note:
    note = await open_note(db, actor, note_id)
    linked = _checked_pointers(await current_claim(db, note), lines)
    for code, pointers in linked.items():
        db.add(new_decision(note, actor, pointer_key(code, pointers), POINTER_CHOICE, reason))
    detail = "; ".join(f"{code} {' '.join(pointers)}".strip() for code, pointers in linked.items())
    record_access(db, actor, "linked diagnoses", note_id=note.id, detail=override_detail(detail, None, reason))
    await db.commit()
    return note


async def flag(db: AsyncSession, actor: Actor, note_id: str, reason: str) -> Note:
    note = await open_note(db, actor, note_id)
    flagged = reason.strip()[:2000]
    record_note_change(db, actor, note, "flag", old=note.flag_reason, new=flagged)
    note.flag_reason, note.flagged_by, note.compliance_cleared_by = flagged, actor.user.id, None
    note.returned_at = None
    await refresh_placement(db, note)
    record_access(db, actor, "flagged for compliance", note_id=note.id, detail=reason.strip()[:300])
    await db.commit()
    return note


async def update_billed(
    db: AsyncSession, actor: Actor, note_id: str, text: str, icd: IcdCatalog, *, reason: OverrideReason
) -> Note:
    note = await open_note(db, actor, note_id)
    parsed = parse_code_list(text)
    if parsed.invalid:
        raise Invalid(f"not valid codes: {', '.join(parsed.invalid)}")
    db.add(
        CodeSet(
            note_id=note.id,
            kind="billed",
            revision=await next_revision(db, CodeSet, note.id, kind="billed"),
            codes=[code.as_json() for code in parsed.codes],
            reason=EDITED_BY_PERSON,
            actor_id=actor.user.id,
            actor_role=actor.role,
            override_reason=reason.reason,
            override_note=reason.note,
        )
    )
    current = await db.get(Analysis, note.current_analysis_id) if note.current_analysis_id else None
    if current is None or current.report is None:
        raise Conflict("Bodha has not finished reading this note")
    retyped = await follow_billed_codes(db, note, parsed.codes)
    await _rederive(db, note, current, parsed.codes, icd)
    if retyped:
        note.status = "queued"
        await request_analysis(db, note, reason=VISIT_TYPE_READ)
    labels = format_code_list(parsed.codes)
    record_access(db, actor, "edited billed codes", note_id=note.id, detail=override_detail(labels, None, reason))
    await db.commit()
    return note


async def _rederive(db: AsyncSession, note: Note, current: Analysis, billed: tuple[Code, ...], icd: IcdCatalog) -> None:
    context = {**current.context, "billed": billed_context(billed)}
    derived = await derive_analysis(db, note, current, reason=BILLED_REASON, context=context)
    findings = build_findings(
        ReviewReport.model_validate(current.report),
        billed,
        icd.for_service_date(note.service_date),
        encounter=await encounter_of(db, note),
        templated_time=await is_templated_time(db, note.id),
        failed_sections=current.context.get("failed_sections", ()),
    )
    patterns = await pattern_findings(db, note, derived, billed, at=utcnow())
    drafted = await kept_outside_ai(db, current, derived)
    save_findings(db, derived, [*findings, *patterns, *drafted])
    await db.flush()
    await refresh_placement(db, note)
    await refresh_later_visits(db, note)


async def retry(db: AsyncSession, actor: Actor, note_id: str) -> Note:
    note = await note_for(db, actor, note_id, locked=True)
    reason = await _read_again_reason(db, actor, note)
    note.status = "queued"
    await request_analysis(db, note, reason=reason)
    if reason in READ_AGAIN_ACTIONS:
        record_access(db, actor, READ_AGAIN_ACTIONS[reason], note_id=note.id)
    await db.commit()
    return note


async def _read_again_reason(db: AsyncSession, actor: Actor, note: Note) -> str:
    if note.status == "failed":
        return "retry"
    if note.status != "ready":
        raise Conflict("only notes that could not be read can be retried")
    analysis = await db.get(Analysis, note.current_analysis_id) if note.current_analysis_id else None
    if payer_changed(actor.practice, note, analysis):
        return PAYER_READ
    if is_outdated(analysis):
        return PROMPT_READ
    if await code_waiting_in_note(db, note):
        return NOTE_CODE_READ
    if level_unread(analysis):
        return LEVEL_READ
    raise Conflict("the payor has not changed since this note was read")


async def reopen(db: AsyncSession, actor: Actor, note_id: str) -> Note:
    note = await note_for(db, actor, note_id, locked=True)
    await reopen_note(db, actor, note)
    await db.commit()
    return note


async def reopen_many(db: AsyncSession, actor: Actor, note_ids: list[str]) -> list[str]:
    notes = [await note_for(db, actor, note_id, locked=True) for note_id in sorted(set(note_ids))]
    for note in notes:
        await reopen_note(db, actor, note)
    await db.commit()
    return [note.id for note in notes]


async def reopen_note(db: AsyncSession, actor: Actor, note: Note) -> None:
    if note.status not in REOPENABLE:
        raise Conflict("only an approved note that has not been exported can be reopened")
    if not is_open((await claim_states(db, [note.id], utcnow())).get(note.id)):
        raise Conflict(WITH_CLEARINGHOUSE)
    note.status, note.approved_by, note.approved_at = "ready", None, None
    await cancel_level_confirmations(db, note.id)
    await refresh_placement(db, note)
    record_access(db, actor, "reopened", note_id=note.id)


async def cancel_level_confirmations(db: AsyncSession, note_id: str) -> None:
    await db.execute(
        update(AddendumRequest)
        .where(
            AddendumRequest.note_id == note_id,
            AddendumRequest.purpose == LEVEL_CHANGE_PURPOSE,
            AddendumRequest.status == "sent",
        )
        .values(status="cancelled", cancelled_at=utcnow())
    )


async def retry_failed(
    db: AsyncSession, actor: Actor, note_ids: list[str] | None, *, project_id: str | None = None
) -> list[str]:
    chosen = in_scope(project_id) if note_ids is None else Note.id.in_(note_ids)
    query = (
        select(Note)
        .where(Note.practice_id == actor.practice_id, Note.status == "failed", chosen)
        .order_by(Note.due_at, Note.id)
        .limit(RETRY_LIMIT)
        .with_for_update()
    )
    notes = list((await db.scalars(query)).all())
    for note in notes:
        note.status = "queued"
        await request_analysis(db, note, reason="retry")
    if notes:
        record_access(db, actor, "asked to read again", detail=counted(len(notes), "note"))
    await db.commit()
    return [note.id for note in notes]


def _checked_pointers(
    codes: tuple[Code, ...], lines: Sequence[tuple[str, Sequence[str]]]
) -> dict[str, tuple[str, ...]]:
    procedures = {code.code for code in codes if code.type == "CPT"}
    diagnoses = {code.code for code in codes if code.type == "ICD-10"}
    checked: dict[str, tuple[str, ...]] = {}
    for named, pointers in lines:
        code = named.strip().upper()
        if code not in procedures:
            raise Invalid(f"{code} is not a procedure line of the claim")
        if code in checked:
            raise Invalid(f"{code} is listed twice")
        linked = tuple(format_icd(pointer) for pointer in pointers)
        unknown = [pointer for pointer in linked if pointer not in diagnoses]
        if unknown:
            raise Invalid(f"{', '.join(unknown)} is not a diagnosis on the claim")
        try:
            checked[code] = Code(code, "CPT", pointers=linked).pointers
        except InvalidPointers as error:
            raise Invalid(str(error)) from error
    return checked


async def open_note(db: AsyncSession, actor: Actor, note_id: str) -> Note:
    note = await note_for(db, actor, note_id, locked=True)
    if note.status != "ready":
        raise Conflict("this note is not open for review")
    return note
