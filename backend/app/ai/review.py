from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from app.ai.audit import AuditChecklistOutput, stamp_audit_ids
from app.ai.bundle import bundle_schema, validated_parts
from app.ai.cdi import stamp_cdi_ids
from app.ai.contracts import (
    CodeReview,
    ModelClient,
    ModelReply,
    ModelRequest,
    PatientFacts,
    ReviewInputs,
    ReviewOutcome,
    ReviewReport,
    Section,
)
from app.ai.errors import ModelError
from app.ai.evidence import verified_diagnoses, verified_em
from app.ai.hcc import HccReview, hcc_review
from app.ai.json_text import parse_json_loose
from app.ai.mips import MipsReview, empty_mips, has_specification, scope_allows_nothing, scoped_mips, unspecified_mips
from app.ai.opportunities import listed_opportunities
from app.ai.page_transcripts import scanned_pages, with_transcribed_pages
from app.ai.parts import SECTION_ORDER, TOP_UP_OPTIONAL, Part, in_part_order
from app.ai.prompts.context import SYSTEM_INSTRUCTION, note_text_to_review
from app.ai.prompts.frame import render_review_prompt
from app.ai.rule_questions import audit_answer_type, with_verified_rule_checks

__all__ = ["PROMPT_VERSION", "review_note"]

PROMPT_VERSION = "2026.12.6"

logger = logging.getLogger(__name__)


async def review_note(client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
    _check_inputs(inputs)
    parts = _model_parts(inputs)
    calls: list[tuple[ModelRequest, ModelReply]] = []
    valid: dict[Part, Any] = {}
    if parts:
        first = await _ask(client, inputs, parts)
        calls.append(first)
        valid = _parsed_parts(first[1], parts, inputs)
        missing = tuple(part for part in parts if part not in valid)
        if any(part not in TOP_UP_OPTIONAL for part in missing):
            recovered, top_up = await _top_up(client, inputs, missing)
            valid |= recovered
            calls.extend(top_up)
    return ReviewOutcome(
        report=_report(valid, inputs),
        prompt_version=PROMPT_VERSION,
        replies=tuple(reply for _, reply in calls),
        failed_sections=_failed_sections(parts, valid),
        requests=tuple(request for request, _ in calls),
    )


def _check_inputs(inputs: ReviewInputs) -> None:
    if not inputs.sections:
        raise ValueError("ReviewInputs.sections is empty: request at least one section.")
    unknown = sorted(set(inputs.sections) - set(SECTION_ORDER))
    if unknown:
        raise ValueError(f"ReviewInputs.sections names unknown sections: {', '.join(unknown)}.")
    if note_text_to_review(inputs) is None and not inputs.pdf:
        raise ValueError("ReviewInputs has neither note text nor a PDF to review.")
    if "hcc" in inputs.sections and "diagnoses" not in inputs.sections:
        raise ValueError("ReviewInputs asks for hcc without diagnoses: risk adjustment maps the documented diagnoses.")


def _model_parts(inputs: ReviewInputs) -> tuple[Part, ...]:
    parts: set[Part] = set(inputs.sections)
    if not inputs.billed_codes:
        parts.discard("code_review")
    if scope_allows_nothing(inputs.mips_scope) or not has_specification(inputs.service_date):
        parts.discard("mips")
    if _pdf_for(inputs) is not None and (note_text_to_review(inputs) is None or scanned_pages(inputs)):
        parts.add("extracted_text")
    if parts:
        parts.add("patient")
    return in_part_order(parts)


def _pdf_for(inputs: ReviewInputs) -> bytes | None:
    return inputs.pdf or None


def _request(inputs: ReviewInputs, parts: Sequence[Part]) -> ModelRequest:
    schema = bundle_schema(parts, audit=audit_answer_type(inputs))
    return ModelRequest(render_review_prompt(inputs, parts), schema, SYSTEM_INSTRUCTION)


async def _ask(client: ModelClient, inputs: ReviewInputs, parts: Sequence[Part]) -> tuple[ModelRequest, ModelReply]:
    request = _request(inputs, parts)
    reply = await client.generate(request.prompt, schema=request.schema, pdf=_pdf_for(inputs), system=request.system)
    return request, reply


async def _top_up(
    client: ModelClient, inputs: ReviewInputs, missing: Sequence[Part]
) -> tuple[dict[Part, Any], tuple[tuple[ModelRequest, ModelReply], ...]]:
    logger.info("review top-up for %s", ", ".join(missing))
    try:
        call = await _ask(client, inputs, missing)
    except ModelError as error:
        logger.warning("review top-up for %s failed (%s)", ", ".join(missing), type(error).__name__)
        request = _request(inputs, missing)
        return {}, tuple((request, spent) for spent in error.spent)
    return _parsed_parts(call[1], missing, inputs), (call,)


def _parsed_parts(reply: ModelReply, parts: Sequence[Part], inputs: ReviewInputs) -> dict[Part, Any]:
    try:
        payload = parse_json_loose(reply.text)
    except ValueError:
        logger.warning("model answer is not parseable JSON (%d characters); every part failed", len(reply.text))
        return {}
    return validated_parts(payload, parts, inputs.billed_codes)


def _report(valid: Mapping[Part, Any], inputs: ReviewInputs) -> ReviewReport:
    read_text = _read_text(inputs, valid.get("extracted_text"))
    return ReviewReport(
        patient=valid.get("patient") or PatientFacts(),
        extracted_text=read_text if "extracted_text" in valid else None,
        em=verified_em(valid["em"], read_text) if "em" in valid else None,
        diagnoses=verified_diagnoses(valid["diagnoses"], read_text) if "diagnoses" in valid else None,
        code_review=_code_review(valid, inputs),
        cdi=stamp_cdi_ids(valid["cdi"]) if "cdi" in valid else None,
        audit=_audit(valid, inputs, read_text),
        mips=_mips(valid, inputs),
        hcc=_hcc(valid, inputs),
    )


def _read_text(inputs: ReviewInputs, transcript: str | None) -> str | None:
    note_text = note_text_to_review(inputs)
    if inputs.pdf_layer is None or note_text is None or transcript is None:
        return note_text or transcript
    return with_transcribed_pages(inputs.pdf_layer, transcript)


def _audit(valid: Mapping[Part, Any], inputs: ReviewInputs, read_text: str | None) -> AuditChecklistOutput | None:
    if "audit" not in valid:
        return None
    return with_verified_rule_checks(stamp_audit_ids(valid["audit"]), read_text, inputs.rule_questions)


def _code_review(valid: Mapping[Part, Any], inputs: ReviewInputs) -> CodeReview | None:
    if "code_review" in inputs.sections and not inputs.billed_codes:
        return CodeReview()
    review = valid.get("code_review")
    return listed_opportunities(review, inputs) if review is not None else None


def _mips(valid: Mapping[Part, Any], inputs: ReviewInputs) -> MipsReview | None:
    if "mips" not in inputs.sections:
        return None
    if not has_specification(inputs.service_date):
        return unspecified_mips(inputs.service_date)
    if scope_allows_nothing(inputs.mips_scope):
        return empty_mips(inputs.mips_scope)
    if "mips" not in valid:
        return None
    return scoped_mips(valid["mips"], inputs.mips_scope)


def _hcc(valid: Mapping[Part, Any], inputs: ReviewInputs) -> HccReview | None:
    if "hcc" not in valid:
        return None
    return hcc_review(valid["hcc"], inputs.service_date)


def _failed_sections(parts: Sequence[Part], valid: Mapping[Part, Any]) -> frozenset[Section]:
    return frozenset(section for section in SECTION_ORDER if section in parts and section not in valid)
