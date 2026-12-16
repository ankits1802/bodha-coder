from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from itertools import zip_longest
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.object_store import ObjectStore, analysis_prompt_key, analysis_response_key
from app.ai.contracts import BilledCode, ModelReply, ModelRequest, ReviewOutcome
from app.codes.billing_codes import Code
from app.core.config import get_settings
from app.models import Analysis, AnalysisFailure, Note, Suggestion, utcnow
from app.services.code_sets import next_revision
from app.services.finding import VISIT_KIND, Finding

__all__ = [
    "PROMPT_RECORD_VERSION",
    "StoredRun",
    "billed_context",
    "derive_analysis",
    "generation_settings",
    "keep_run_inputs",
    "level_unread",
    "prompt_record",
    "record_failure",
    "save_findings",
    "sha256_of_json",
    "store_run",
]

PROMPT_RECORD_VERSION = 1
JSON_TYPE = "application/json"


@dataclass(frozen=True)
class StoredRun:
    response_key: str
    prompt_key: str
    prompt_sha256: str
    document_key: str | None


def level_unread(analysis: Analysis | None) -> bool:
    return analysis is not None and VISIT_KIND in (analysis.context or {}).get("failed_sections", ())


def billed_context(codes: Sequence[Code | BilledCode]) -> list[dict[str, Any]]:
    return [
        {"code": code.code, "type": code.type, "modifiers": list(code.modifiers), "units": code.units} for code in codes
    ]


def sha256_of_json(value: Any) -> str:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def prompt_record(outcome: ReviewOutcome, *, document_key: str | None, document_sha256: str | None) -> dict[str, Any]:
    return {
        "version": PROMPT_RECORD_VERSION,
        "prompt_version": outcome.prompt_version,
        "document": {"key": document_key, "sha256": document_sha256},
        "requests": [
            {**_request_view(request), **_reply_settings(reply)}
            for request, reply in zip_longest(outcome.requests, outcome.replies)
        ],
    }


def generation_settings(outcome: ReviewOutcome) -> dict[str, Any]:
    return {
        "calls": [
            {
                "model": reply.model if reply else None,
                "schema_sha256": sha256_of_json(request.schema) if request and request.schema is not None else None,
                **_reply_settings(reply),
            }
            for request, reply in zip_longest(outcome.requests, outcome.replies)
        ]
    }


async def store_run(store: ObjectStore, note: Note, revision: int, outcome: ReviewOutcome) -> StoredRun:
    response_key = analysis_response_key(note.practice_id, note.id, revision)
    replies = [{"model": reply.model, "text": reply.text} for reply in outcome.replies]
    await store.put(response_key, json.dumps({"replies": replies}).encode(), content_type=JSON_TYPE)
    sent = bool(outcome.requests)
    document_key = note.file_key if sent else None
    record = prompt_record(outcome, document_key=document_key, document_sha256=note.file_sha256 if sent else None)
    data = json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8")
    prompt_key = analysis_prompt_key(note.practice_id, note.id, revision)
    await store.put(prompt_key, data, content_type=JSON_TYPE)
    return StoredRun(response_key, prompt_key, hashlib.sha256(data).hexdigest(), document_key)


def keep_run_inputs(analysis: Analysis, stored: StoredRun, outcome: ReviewOutcome) -> None:
    analysis.response_key = stored.response_key
    analysis.prompt_key, analysis.prompt_sha256 = stored.prompt_key, stored.prompt_sha256
    analysis.app_version = get_settings().app_version
    analysis.generation = generation_settings(outcome)
    analysis.document_key = stored.document_key


async def derive_analysis(
    db: AsyncSession, note: Note, current: Analysis, *, reason: str, context: dict[str, Any]
) -> Analysis:
    revision = await next_revision(db, Analysis, note.id)
    current.status = "superseded"
    derived = Analysis(
        note_id=note.id,
        revision=revision,
        reason=reason,
        status="succeeded",
        text_revision=current.text_revision,
        context=context,
        model=current.model,
        prompt_version=current.prompt_version,
        response_key=current.response_key,
        report=current.report,
        started_at=utcnow(),
        finished_at=utcnow(),
    )
    db.add(derived)
    await db.flush()
    note.current_analysis_id = derived.id
    return derived


def save_findings(db: AsyncSession, analysis: Analysis, findings: list[Finding]) -> None:
    for finding in findings:
        db.add(
            Suggestion(
                analysis_id=analysis.id,
                note_id=analysis.note_id,
                kind=finding.kind,
                key=finding.key,
                code_before=finding.code_before,
                code_after=finding.code_after,
                action=finding.action,
                title=finding.title[:300],
                reasoning=finding.reasoning,
                evidence=list(finding.evidence),
                severity=finding.severity,
                detail={**finding.detail, "default_choice": finding.default_choice},
            )
        )


def record_failure(db: AsyncSession, analysis: Analysis, error: str, *, retry_in: timedelta | None) -> None:
    db.add(
        AnalysisFailure(
            analysis_id=analysis.id, attempt=analysis.attempts, error=error[:300], retried=retry_in is not None
        )
    )


def _request_view(request: ModelRequest | None) -> dict[str, Any]:
    if request is None:
        return {"system": None, "prompt": None, "schema": None}
    return {"system": request.system, "prompt": request.prompt, "schema": request.schema}


REPLY_SETTINGS = ("temperature", "schema_applied", "seed", "thinking_budget", "max_output_tokens")


def _reply_settings(reply: ModelReply | None) -> dict[str, Any]:
    return {name: getattr(reply, name) if reply is not None else None for name in REPLY_SETTINGS}
