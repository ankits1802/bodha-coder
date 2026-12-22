from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.core.calendar import zone_named
from app.core.config import get_settings
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.core.plurals import counted
from app.models import QUESTIONS_PURPOSE, AddendumRequest, Note, Practice, Provider, utcnow
from app.services.addendum_text import topic_of
from app.services.answer_options import answer_options
from app.services.audit_guard import refuse_audit_note
from app.services.audit_log import record_access
from app.services.compliance_queries import clear_for_provider, refuse_query_sender
from app.services.fix_choices import FixInput, fix_questions, leave_out, sent_fixes
from app.services.fix_items import question_detail, question_listing
from app.services.note_texts import current_texts, note_texts
from app.services.note_voids import refuse_voided
from app.services.placement import current_decisions, current_findings, refresh_placement
from app.services.provider_channels import require_channel, usable_channel
from app.services.provider_mail import next_daily_send
from app.services.provider_messages import send_now
from app.services.query_governance import refuse_repeat_queries
from app.services.query_options import OTHER_ANSWER, offered_options
from app.services.review_actions import note_for
from app.services.routing import choices_for, open_questions
from app.services.service_tiers import refuse_provider_query
from app.services.written_questions import WrittenInput, free_of_labels, refuse_label_wording, written_questions

__all__ = [
    "NO_QUESTION",
    "NOT_EXPIRED",
    "NOT_OPEN",
    "Outgoing",
    "QuestionEdit",
    "ask_again",
    "create_request",
    "question_payload",
    "provider_wording",
    "send_request",
    "shown_questions",
]

NO_QUESTION = "choose or write at least one question"
NOT_EXPIRED = "only an expired request can be asked again"
NOT_OPEN = "this note is not open for review"
SENT_AND_LEFT_OUT = "an item to fix is either sent or left out"
DIAGNOSIS = "diagnosis"
SHOWN_QUESTION_FIELDS = ("key", "text", "topic", "section", "context", "options")


def shown_questions(questions: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return [_shown(question) for question in questions]


def _shown(question: dict[str, Any]) -> dict[str, Any]:
    shown = {field: question[field] for field in SHOWN_QUESTION_FIELDS if field in question}
    detail = question_detail(question)
    listing = question_listing(question)
    return {
        **shown,
        "options": answer_options(question),
        **({"detail": detail} if detail else {}),
        **({"listing": asdict(listing)} if listing else {}),
    }


@dataclass(frozen=True)
class QuestionEdit:
    key: str
    text: str


@dataclass(frozen=True)
class Outgoing:
    questions: list[dict[str, Any]]
    channel: str
    hold: bool


async def create_request(
    db: AsyncSession,
    messenger: Messenger,
    actor: Actor,
    note_id: str,
    *,
    edits: list[QuestionEdit],
    written: Sequence[WrittenInput] = (),
    left_out: Sequence[str] = (),
    channel: str,
    hold: bool,
) -> AddendumRequest:
    note = await _askable_note(db, actor, note_id)
    if set(left_out) & {item.key for item in written if isinstance(item, FixInput)}:
        raise Invalid(SENT_AND_LEFT_OUT)
    questions = await _request_questions(db, note, edits, written)
    await leave_out(db, actor, note, left_out)
    request = await send_request(db, messenger, actor, note, Outgoing(questions, channel, hold))
    record_access(
        db, actor, "asked provider", note_id=note.id, detail=f"{counted(len(questions), 'question')} by {channel}"
    )
    await db.commit()
    return request


async def ask_again(
    db: AsyncSession, messenger: Messenger, actor: Actor, note_id: str, request_id: str
) -> AddendumRequest:
    note = await _askable_note(db, actor, note_id)
    earlier = await db.get(AddendumRequest, request_id)
    if earlier is None or earlier.note_id != note.id or earlier.purpose != QUESTIONS_PURPOSE:
        raise NotFound("request not found")
    if earlier.status != "expired":
        raise Conflict(NOT_EXPIRED)
    await refuse_repeat_queries(db, note, [str(question["key"]) for question in earlier.questions])
    questions = [provider_wording(question) for question in earlier.questions]
    provider = await db.get_one(Provider, note.provider_id)
    channel = usable_channel(earlier.channel, name=provider.name, email=provider.email)
    request = await send_request(db, messenger, actor, note, Outgoing(questions, channel, earlier.hold_claim))
    detail = f"{len(earlier.questions)} questions again by {channel}"
    record_access(db, actor, "asked provider again", note_id=note.id, detail=detail)
    await db.commit()
    return request


async def send_request(
    db: AsyncSession, messenger: Messenger, actor: Actor, note: Note, outgoing: Outgoing
) -> AddendumRequest:
    refuse_audit_note(note)
    practice = await db.get_one(Practice, note.practice_id)
    provider = await db.get_one(Provider, note.provider_id)
    require_channel(provider, outgoing.channel)
    now = utcnow()
    request = AddendumRequest(
        practice_id=note.practice_id,
        note_id=note.id,
        analysis_id=note.current_analysis_id,
        provider_id=provider.id,
        questions=outgoing.questions,
        channel=outgoing.channel,
        expires_at=now + timedelta(hours=get_settings().addendum_link_hours),
        hold_claim=outgoing.hold,
        sent_by=actor.user.id,
        notify_at=now if outgoing.hold else next_daily_send(now, zone_named(practice.time_zone)),
    )
    db.add(request)
    await db.flush()
    clear_for_provider(db, actor, note)
    await refresh_placement(db, note)
    if outgoing.hold:
        await send_now(db, messenger, provider, now)
    return request


async def _askable_note(db: AsyncSession, actor: Actor, note_id: str) -> Note:
    note = await note_for(db, actor, note_id, locked=True)
    refuse_audit_note(note)
    refuse_voided(note)
    refuse_query_sender(actor, note)
    refuse_provider_query(await db.get_one(Practice, note.practice_id))
    if note.status != "ready":
        raise Conflict(NOT_OPEN)
    return note


async def _request_questions(
    db: AsyncSession, note: Note, edits: list[QuestionEdit], written: Sequence[WrittenInput]
) -> list[dict[str, Any]]:
    note_text = "\n".join(text.text for text in current_texts(await note_texts(db, note.id)))
    own = written_questions(written, open_option=OTHER_ANSWER, note_text=note_text)
    if not edits and not own:
        raise Invalid(NO_QUESTION)
    fixes = await sent_fixes(db, note, written)
    asked = [key for item in fixes.values() for key in item.asked_keys]
    await refuse_repeat_queries(db, note, [edit.key for edit in edits] + [item["key"] for item in own] + asked)
    return await _chosen_questions(db, note, edits) + fix_questions(written, own, fixes)


async def _chosen_questions(db: AsyncSession, note: Note, edits: list[QuestionEdit]) -> list[dict[str, Any]]:
    if not edits:
        return []
    findings = await current_findings(db, note)
    choices = choices_for(findings, await current_decisions(db, note, findings))
    open_items = {item.key: item for item in open_questions(findings, choices)}
    if any(edit.key not in open_items for edit in edits):
        raise Invalid("choose at least one open question")
    return [question_payload(open_items[edit.key], edit.text) for edit in edits]


def question_payload(finding: Any, text: str) -> dict[str, Any]:
    wording = " ".join(text.split()) or finding.title
    payload = {
        "key": finding.key,
        "text": wording,
        "topic": finding.title if finding.kind == DIAGNOSIS else topic_of(wording),
        "section": finding.detail.get("section"),
        "context": list(finding.evidence),
        "options": offered_options(finding.detail),
    }
    return provider_wording(payload)


def provider_wording(question: dict[str, Any]) -> dict[str, Any]:
    text = str(question["text"])
    refuse_label_wording(text)
    topic = str(question.get("topic") or "")
    options = [str(option) for option in question.get("options") or []]
    return {
        **question,
        "topic": topic if topic and free_of_labels(topic) else topic_of(text),
        "options": [option for option in options if free_of_labels(option)],
    }
