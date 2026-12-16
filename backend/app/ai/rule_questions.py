from __future__ import annotations

import hashlib
import logging
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

from app.ai.audit import AuditChecklistOutput, AuditWithRuleChecks, RuleCheck
from app.ai.contracts import ModelClient, ModelReply, ReviewInputs, RuleQuestion
from app.ai.errors import ModelRefused
from app.ai.json_text import parse_json_loose
from app.ai.prompts.context import SYSTEM_INSTRUCTION, note_text_to_review
from app.ai.prompts.rule_questions import render_rule_check_prompt
from app.ai.schema import gemini_schema, without_bounds
from app.codes.project_rules import ANSWERS, NOT_APPLICABLE
from app.core.quotes import NoteQuotes

__all__ = [
    "ANSWERS",
    "ANSWER_TRIES",
    "NOT_APPLICABLE",
    "RULE_CHECK_PROMPT_VERSION",
    "UNREADABLE_ANSWER",
    "RuleCheckAnswer",
    "RuleCheckOutcome",
    "ask_rule_checks",
    "audit_answer_type",
    "verified_rule_checks",
    "with_verified_rule_checks",
]

RULE_CHECK_PROMPT_VERSION = "2026.12.1"
UNREADABLE_ANSWER = "The model's answer to the rule questions could not be read."
ANSWER_TRIES = 2

logger = logging.getLogger(__name__)


class RuleCheckAnswer(BaseModel):
    ruleChecks: list[RuleCheck]


@dataclass(frozen=True)
class RuleCheckOutcome:
    checks: tuple[RuleCheck, ...]
    replies: tuple[ModelReply, ...]
    prompt_version: str
    prompt_sha256: str


def audit_answer_type(inputs: ReviewInputs) -> type[AuditChecklistOutput]:
    return AuditWithRuleChecks if inputs.rule_questions else AuditChecklistOutput


def verified_rule_checks(
    checks: Sequence[RuleCheck], note_text: str | None, asked: Sequence[RuleQuestion]
) -> list[RuleCheck]:
    known = {question.id for question in asked}
    quotes = NoteQuotes(note_text or "")
    kept: dict[str, RuleCheck] = {}
    for check in checks:
        if check.ruleId not in known or check.ruleId in kept:
            continue
        kept[check.ruleId] = check if quotes.contains(check.quote) else check.model_copy(update={"quote": ""})
    return list(kept.values())


def with_verified_rule_checks(
    audit: AuditChecklistOutput, note_text: str | None, asked: Sequence[RuleQuestion]
) -> AuditChecklistOutput:
    return audit.model_copy(update={"ruleChecks": verified_rule_checks(audit.ruleChecks, note_text, asked)})


async def ask_rule_checks(client: ModelClient, inputs: ReviewInputs) -> RuleCheckOutcome:
    prompt = render_rule_check_prompt(inputs)
    schema = without_bounds(gemini_schema(RuleCheckAnswer))
    replies: list[ModelReply] = []
    answer: RuleCheckAnswer | None = None
    while answer is None and len(replies) < ANSWER_TRIES:
        replies.append(await client.generate(prompt, schema=schema, system=SYSTEM_INSTRUCTION))
        answer = _read_answer(replies[-1])
    if answer is None:
        raise ModelRefused(UNREADABLE_ANSWER, spent=tuple(replies))
    checks = verified_rule_checks(answer.ruleChecks, note_text_to_review(inputs), inputs.rule_questions)
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    return RuleCheckOutcome(tuple(checks), tuple(replies), RULE_CHECK_PROMPT_VERSION, digest)


def _read_answer(reply: ModelReply) -> RuleCheckAnswer | None:
    try:
        return RuleCheckAnswer.model_validate(parse_json_loose(reply.text))
    except (ValueError, ValidationError):
        logger.warning("the answer to the rule questions could not be read (%d characters)", len(reply.text))
        return None
