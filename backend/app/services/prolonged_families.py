from __future__ import annotations

from collections.abc import Sequence

from app.codes.billing_codes import Code
from app.codes.payer_plans import CPT_PLANS, MEDICARE_PLANS
from app.codes.prolonged import CPT_PROLONGED, MEDICARE_PROLONGED, PROLONGED_CODES
from app.services.finding import Finding

__all__ = ["one_prolonged_family"]

TITLE = "Two prolonged service codes"
WRONG_PAYER = "{code} and {other} report the same time. {payer} takes {other}."
ANY_PAYER = "{code} and {other} report the same time. Medicare takes the G code and other payers the CPT code."
MEDICARE, OTHERS = "Medicare", "This payer"


def one_prolonged_family(
    findings: Sequence[Finding], billed: tuple[Code, ...], payer_plan: str | None
) -> list[Finding]:
    lines = [code.code for code in billed if code.code in PROLONGED_CODES]
    added = [item.code_after for item in findings if _adds_prolonged(item) and item.code_after]
    if not _both(lines + added):
        return list(findings)
    wrong = _wrong_family(payer_plan)
    if wrong is None:
        return _payer_unknown(findings, lines, added)
    kept = [item for item in findings if not (_adds_prolonged(item) and item.code_after in wrong)]
    refused = [code for code in dict.fromkeys(lines) if code in wrong]
    other = next(code for code in lines + added if code not in wrong)
    payer = MEDICARE if payer_plan in MEDICARE_PLANS else OTHERS
    kept = [item for item in kept if item.code_before not in refused or item.kind != "code_review"]
    return kept + [_remove(code, WRONG_PAYER.format(code=code, other=other, payer=payer)) for code in refused]


def _payer_unknown(findings: Sequence[Finding], lines: list[str], added: list[str]) -> list[Finding]:
    first = (lines or added)[0]
    family = _family(first)
    kept = [item for item in findings if not (_adds_prolonged(item) and item.code_after not in family)]
    if not _both(lines):
        return kept
    code, other = next(code for code in lines if code not in family), first
    if any(item.code_before == code and item.kind == "code_review" for item in kept):
        return kept
    return [*kept, _remove(code, ANY_PAYER.format(code=code, other=other), default="keep")]


def _remove(code: str, reason: str, default: str = "accept") -> Finding:
    return Finding("code_review", f"cpt:{code}", "remove", TITLE, reason, code, default_choice=default)


def _adds_prolonged(item: Finding) -> bool:
    return item.kind == "code_review" and item.action == "add" and item.code_after in PROLONGED_CODES


def _both(codes: list[str]) -> bool:
    return not CPT_PROLONGED.isdisjoint(codes) and not MEDICARE_PROLONGED.isdisjoint(codes)


def _family(code: str) -> frozenset[str]:
    return CPT_PROLONGED if code in CPT_PROLONGED else MEDICARE_PROLONGED


def _wrong_family(payer_plan: str | None) -> frozenset[str] | None:
    if payer_plan in MEDICARE_PLANS:
        return CPT_PROLONGED
    return MEDICARE_PROLONGED if payer_plan in CPT_PLANS else None
