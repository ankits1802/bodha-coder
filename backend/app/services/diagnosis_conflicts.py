from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from app.codes.icd import format_icd
from app.codes.icd_conventions import IcdConventions
from app.services.finding import Finding

__all__ = ["ask_about_conflicts"]

DIAGNOSIS = "diagnosis"
CONFLICT = "ICD-10-CM does not allow {code} with {others} on one claim (Excludes1), so Bodha asks before adding it."


def ask_about_conflicts(findings: Sequence[Finding], conventions: IcdConventions | None) -> list[Finding]:
    if conventions is None or not any(_adds(item) for item in findings):
        return list(findings)
    on_claim = {item.key: code for item in findings if (code := _claimed(item)) is not None}
    pairs = conventions.excludes1_pairs(on_claim.values())
    return [_asked(item, _partners(item.code_after, pairs)) if _adds(item) else item for item in findings]


def _adds(item: Finding) -> bool:
    return item.kind == DIAGNOSIS and item.action == "add"


def _claimed(item: Finding) -> str | None:
    if item.kind != DIAGNOSIS or item.action == "remove":
        return None
    if item.action in ("add", "replace"):
        return item.code_after
    return item.code_before


def _partners(code: str | None, pairs: list[tuple[str, str]]) -> list[str]:
    dotted = [(format_icd(first), format_icd(second)) for first, second in pairs]
    return [second if first == code else first for first, second in dotted if code in (first, second)]


def _asked(item: Finding, partners: list[str]) -> Finding:
    if not partners:
        return item
    named = CONFLICT.format(code=item.code_after, others=" or ".join(partners))
    reasoning = " ".join(part for part in (named, item.reasoning) if part)
    return replace(item, action="ask", reasoning=reasoning, default_choice="ask")
