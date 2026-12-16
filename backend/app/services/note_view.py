from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore, word_original_key
from app.codes.documentation import DocumentationMeasures, measure_documentation
from app.core.config import get_settings
from app.core.deps import Actor
from app.core.errors import NotFound, Unavailable
from app.models import AddendumRequest, Analysis, Decision, Note, NoteText, Provider, User
from app.models.quality import AuditProject
from app.services.addenda import shown_questions
from app.services.audit_log import record_access
from app.services.audit_scope import OUTSIDE_CODES, SCOPE_ACTOR
from app.services.audit_verdicts import current_verdict, verdict_view
from app.services.audit_wording import aligned_audit
from app.services.billed_from_note import billed_source, code_waiting_in_note
from app.services.code_sets import latest_codes
from app.services.estimates import note_estimate
from app.services.finding import VISIT_KIND, Finding
from app.services.finding_impacts import ClaimContext, amount_changes
from app.services.fix_choices import fix_states
from app.services.fix_items import fix_items
from app.services.level_card import visit_ladder_for
from app.services.note_files import ServedDocument, served_pdf
from app.services.note_history import note_history
from app.services.note_returns import open_return, return_records, undecided_items
from app.services.note_rules import note_rules
from app.services.note_texts import current_texts
from app.services.override_reasons import departing_choices, departs_from_bodha
from app.services.page_words import SCAN_TEXT_ACTION, document_words, shows_words
from app.services.passage_index import document_text
from app.services.payers import payer_changed
from app.services.placement import current_findings
from app.services.provider_channels import reachable_channel
from app.services.queue_batches import note_batch
from app.services.reading_versions import is_outdated
from app.services.request_activity import MessageFacts, message_facts, remind_after
from app.services.request_askers import asker_in
from app.services.review_actions import allowed_choices, current_claim, note_for
from app.services.round_members import live_membership
from app.services.routing import choices_for
from app.services.same_visits import open_same_visits
from app.services.worklists import assignee_name, summary

PROVIDER_FIELDS = ("id", "name", "credential", "specialty", "channel")
WORD_FILE_OPENED = "opened original Word file"
NO_WORD_FILE = "this note did not arrive as a Word file"


@dataclass(frozen=True)
class FindingMarks:
    latest: Mapping[str, Decision]
    again: set[str]
    amounts: Mapping[str, float | None]


async def note_detail(db: AsyncSession, store: ObjectStore, actor: Actor, note_id: str) -> dict[str, Any]:
    note = await note_for(db, actor, note_id)
    provider = await db.get_one(Provider, note.provider_id)
    findings = await current_findings(db, note)
    latest = await _latest_decisions(db, note.id)
    choices = choices_for(findings, {key: row.choice for key, row in latest.items()})
    analysis = await db.get(Analysis, note.current_analysis_id) if note.current_analysis_id else None
    claim = await current_claim(db, note) if analysis else ()
    record_access(db, actor, "opened note", note_id=note.id)
    await db.commit()
    marks = FindingMarks(
        latest=latest,
        again=set(await undecided_items(db, note, findings)),
        amounts=amount_changes(await _claim_context(db, note, findings, choices)),
    )
    visit = next((finding for finding in findings if finding.kind == VISIT_KIND), None)
    audit = aligned_audit((analysis.report or {}).get("audit"), visit) if analysis else None
    return {
        "note": {**await _header(db, note, provider), "word_original": await _has_word_file(store, note)},
        "failure": await _latest_failure(db, note.id) if note.status == "failed" else None,
        "texts": await _texts(db, note.id),
        "analysis": _analysis(
            analysis,
            audit,
            changed=payer_changed(actor.practice, note, analysis),
            code_in_note=analysis is not None and await code_waiting_in_note(db, note.id),
        ),
        "findings": [_finding(finding, choices[finding.key], marks) for finding in findings],
        "visit_ladder": visit_ladder_for(visit.code_before, visit.code_after) if visit else None,
        "claim": [code.label() for code in claim],
        "estimate": await note_estimate(db, note, claim) if analysis else None,
        "history": {**await note_history(db, note.id, note.practice_id), "returns": await return_records(db, note.id)},
        "requests": await _requests(db, note.id),
        "sample": await _sample(db, note.id),
        "same_visits": await _same_visits(db, note),
        "fixes": await _fixes(db, note, findings, audit),
        "documentation": await _documentation(db, note.id),
        "rules": await note_rules(db, note),
        "batch": await note_batch(db, note, actor.zone),
    }


async def _fixes(
    db: AsyncSession, note: Note, findings: list[Finding], audit: dict[str, Any] | None
) -> list[dict[str, Any]]:
    return [
        {
            "key": state.item.key,
            "group": state.item.group,
            "text": state.item.text,
            "finding_key": state.item.finding_key,
            "detail": state.item.detail,
            "provider_detail": state.item.provider_detail,
            "listing": asdict(state.item.listing) if state.item.listing else None,
            "asked": state.asked,
            "left_out": state.left_out,
        }
        for state in await fix_states(db, note, fix_items(findings, audit))
    ]


async def _documentation(db: AsyncSession, note_id: str) -> dict[str, Any] | None:
    text = await document_text(db, note_id)
    if text is None or not text.text.strip():
        return None
    return _documentation_view(measure_documentation(text.text))


def _documentation_view(measures: DocumentationMeasures) -> dict[str, Any]:
    return {"ros": _ros_view(measures), "exam": _exam_view(measures)}


def _ros_view(measures: DocumentationMeasures) -> dict[str, Any] | None:
    systems = measures.ros_systems
    if systems is None:
        return None
    return {"systems": list(systems), "count": len(systems), "minimal": measures.ros_minimal}


def _exam_view(measures: DocumentationMeasures) -> dict[str, Any] | None:
    systems = measures.exam_systems
    if systems is None:
        return None
    return {
        "systems": list(systems),
        "count": len(systems),
        "vitals_only": list(measures.vitals_only_systems),
        "minimal": measures.exam_minimal,
    }


async def _same_visits(db: AsyncSession, note: Note) -> list[dict[str, Any]]:
    if note.status != "ready":
        return []
    return [
        {
            "note_id": row.id,
            "file_name": row.file_name,
            "status": row.status,
            "uploaded_at": row.uploaded_at.isoformat(),
        }
        for row in await open_same_visits(db, note)
    ]


async def _sample(db: AsyncSession, note_id: str) -> dict[str, Any] | None:
    found = await live_membership(db, note_id)
    if found is None or not found[0].sampled:
        return None
    member, round_ = found
    return {"round_id": round_.id, "level_group": round_.level_group, "result": member.result}


async def _header(db: AsyncSession, note: Note, provider: Provider) -> dict[str, Any]:
    return {
        **summary(note, provider.name),
        "assignee_name": await assignee_name(db, note),
        "billed_source": await billed_source(db, note.id),
        "patient_age": note.patient_age,
        "patient_sex": note.patient_sex,
        "provider": {
            **{key: getattr(provider, key) for key in PROVIDER_FIELDS},
            "reachable": reachable_channel(provider) is not None,
        },
        "voided": await _voided(db, note),
        "returned": await _returned(db, note),
        "project": await _project(db, note),
    }


async def _project(db: AsyncSession, note: Note) -> dict[str, Any] | None:
    project = await db.get(AuditProject, note.project_id) if note.project_id else None
    if project is None:
        return None
    verdict = await current_verdict(db, note)
    return {"id": project.id, "name": project.name, "verdict": verdict_view(verdict) if verdict else None}


async def _has_word_file(store: ObjectStore, note: Note) -> bool:
    try:
        return await store.exists(word_original_key(note.file_key))
    except Unavailable:
        return False


async def _claim_context(
    db: AsyncSession, note: Note, findings: list[Finding], choices: Mapping[str, str]
) -> ClaimContext:
    billed = await latest_codes(db, note.id, "billed")
    return ClaimContext(billed, findings, choices, note.place_code, note.service_date)


async def _returned(db: AsyncSession, note: Note) -> dict[str, Any] | None:
    opened = await open_return(db, note)
    if opened is None:
        return None
    by = await db.scalar(select(User.name).where(User.id == opened.actor_id))
    return {
        "reason": opened.reason,
        "note": opened.note,
        "by": by,
        "at": opened.created_at.isoformat(),
        "items": len(opened.finding_keys),
    }


async def _latest_decisions(db: AsyncSession, note_id: str) -> dict[str, Decision]:
    rows = await db.scalars(select(Decision).where(Decision.note_id == note_id).order_by(Decision.created_at))
    return {row.suggestion_key: row for row in rows}


def _finding(finding: Finding, choice: str, marks: FindingMarks) -> dict[str, Any]:
    allowed = allowed_choices(finding)
    decided = marks.latest.get(finding.key)
    reasoned = decided is not None and decided.override_reason is not None
    return {
        **finding.__dict__,
        "evidence": list(finding.evidence),
        "choice": choice,
        "allowed": list(allowed),
        "departing_choices": departing_choices(finding, allowed),
        "override": {"reason": decided.override_reason, "note": decided.override_note} if reasoned else None,
        "override_needed": decided is not None and not reasoned and departs_from_bodha(finding, decided.choice),
        "decided": decided is not None,
        "decide_again": finding.key in marks.again,
        "amount_change": marks.amounts.get(finding.key),
    }


async def _voided(db: AsyncSession, note: Note) -> dict[str, Any] | None:
    if note.voided_at is None:
        return None
    by = await db.scalar(select(User.name).where(User.id == note.voided_by)) if note.voided_by else None
    if by is None and note.void_reason == OUTSIDE_CODES:
        by = SCOPE_ACTOR.name
    return {"at": note.voided_at.isoformat(), "by": by, "reason": note.void_reason, "was": note.status_before_void}


async def _latest_failure(db: AsyncSession, note_id: str) -> str | None:
    return await db.scalar(
        select(Analysis.error)
        .where(Analysis.note_id == note_id, Analysis.status == "failed")
        .order_by(Analysis.revision.desc())
        .limit(1)
    )


async def _texts(db: AsyncSession, note_id: str) -> list[dict[str, Any]]:
    rows = await db.scalars(select(NoteText).where(NoteText.note_id == note_id).order_by(NoteText.revision))
    return [
        {"revision": row.revision, "source": row.source, "text": row.text, "created_at": row.created_at.isoformat()}
        for row in current_texts(rows.all())
        if row.text
    ]


def _analysis(
    analysis: Analysis | None, audit: dict[str, Any] | None, *, changed: bool, code_in_note: bool
) -> dict[str, Any] | None:
    if analysis is None:
        return None
    report = analysis.report or {}
    return {
        "id": analysis.id,
        "revision": analysis.revision,
        "status": analysis.status,
        "model": analysis.model,
        "prompt_version": analysis.prompt_version,
        "finished_at": analysis.finished_at.isoformat() if analysis.finished_at else None,
        "failed_sections": analysis.context.get("failed_sections", []),
        "cdi": {
            key: (report.get("cdi") or {}).get(key)
            for key in ("overallCDIScore", "summaryGuidance", "codeLinkingOpportunities", "refinedAssessmentPlan")
        },
        "audit": {
            key: (audit or {}).get(key)
            for key in (
                "overallComplianceScore",
                "auditSummary",
                "requiredElements",
                "codingCompliance",
                "cmsCDICompliance",
            )
        },
        "mips_scope": (report.get("mips") or {}).get("scope"),
        "payer_changed": changed,
        "outdated": is_outdated(analysis),
        "code_in_note": code_in_note,
    }


async def _requests(db: AsyncSession, note_id: str) -> list[dict[str, Any]]:
    rows = (
        await db.scalars(
            select(AddendumRequest).where(AddendumRequest.note_id == note_id).order_by(AddendumRequest.created_at)
        )
    ).all()
    facts = await message_facts(db, [row.id for row in rows])
    senders = {row.id: row.sent_by for row in rows}
    return [_request_view(row, facts.get(row.id, MessageFacts()), asker_in(row, senders)) for row in rows]


def _request_view(r: AddendumRequest, facts: MessageFacts, asker: str | None) -> dict[str, Any]:
    return {
        "id": r.id,
        "status": r.status,
        "channel": r.channel,
        "questions": shown_questions(r.questions),
        "answers": r.answers,
        "addendum_text": r.addendum_text,
        "hold_claim": r.hold_claim,
        "purpose": r.purpose,
        "sent_by": r.sent_by,
        "asked_by": asker,
        "sent_at": r.created_at.isoformat(),
        "answered_at": _moment(r.answered_at),
        "expires_at": r.expires_at.isoformat(),
        "extended": r.extended_at is not None,
        "scheduled_at": _moment(r.notify_at) if facts.first_sent is None else None,
        "emailed_at": _moment(facts.first_sent),
        "reminders": facts.reminders,
        "last_reminded_at": _moment(facts.last_reminded),
        "remind_after": _moment(remind_after(facts)),
        "opened_at": _moment(r.link_opened_at),
        "verified_at": _moment(r.verified_at),
        "cancelled_at": _moment(r.cancelled_at),
    }


def _moment(moment: datetime | None) -> str | None:
    return moment.isoformat() if moment else None


async def pdf_link(db: AsyncSession, store: ObjectStore, actor: Actor, note_id: str) -> str:
    note = await _opened_pdf(db, actor, note_id)
    return await store.signed_url(note.file_key, seconds=get_settings().pdf_link_seconds)


async def pdf_file(db: AsyncSession, store: ObjectStore, actor: Actor, note_id: str) -> ServedDocument:
    return await served_pdf(store, await _opened_pdf(db, actor, note_id))


async def pdf_words(db: AsyncSession, store: ObjectStore, actor: Actor, note_id: str) -> dict[str, Any]:
    note = await note_for(db, actor, note_id)
    words = await document_words(db, store, note)
    if shows_words(words):
        record_access(db, actor, SCAN_TEXT_ACTION, note_id=note.id)
        await db.commit()
    return words


async def word_file(db: AsyncSession, store: ObjectStore, actor: Actor, note_id: str) -> ServedDocument:
    note = await note_for(db, actor, note_id)
    if not await _has_word_file(store, note):
        raise NotFound(NO_WORD_FILE)
    record_access(db, actor, WORD_FILE_OPENED, note_id=note.id)
    await db.commit()
    content = await store.get(word_original_key(note.file_key))
    return ServedDocument(content=content, file_name=f"bodha-note-{note.id[:8]}-original.docx")


async def _opened_pdf(db: AsyncSession, actor: Actor, note_id: str) -> Note:
    note = await note_for(db, actor, note_id)
    record_access(db, actor, "opened PDF", note_id=note.id)
    await db.commit()
    return note
