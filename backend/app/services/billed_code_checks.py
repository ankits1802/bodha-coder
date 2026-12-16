from __future__ import annotations

from dataclasses import replace
from datetime import date

from app.codes.cms_codes import CodeStanding, code_standing, is_priced
from app.codes.prolonged import OUTSIDE_FEE_SCHEDULE
from app.services.finding import VISIT_KIND, Finding

__all__ = [
    "KEEP_WITH_REASON",
    "UNCONFIRMED_CODE_TITLE",
    "UNPRICED_TITLE",
    "is_cms_code",
    "keeps_with_reason",
    "unconfirmed_code_finding",
    "unpriced_code_finding",
    "with_keep_reason",
]

KEEP_WITH_REASON = "keep_with_reason"
UNCONFIRMED_CODE_TITLE = "Not a CMS code for this date"
UNPRICED_TITLE = "Not priced on the physician fee schedule"
DAY_FORMAT = "%d %b %Y"
CORRECT_OR_KEEP = "Correct the billed code, or keep it with a reason."


def is_cms_code(code: str, service_date: date | None) -> bool:
    return code_standing(code, service_date).confirmed


def unconfirmed_code_finding(code: str, service_date: date | None) -> Finding | None:
    standing = code_standing(code, service_date)
    if standing.confirmed:
        return None
    reasoning = _standing_reason(code, standing)
    return with_keep_reason(Finding("code_review", f"cpt:{code}", "review", UNCONFIRMED_CODE_TITLE, reasoning, code))


def unpriced_code_finding(code: str, service_date: date | None) -> Finding | None:
    if code in OUTSIDE_FEE_SCHEDULE or is_priced(code, service_date):
        return None
    reasoning = f"{code} is a CMS code with no national physician fee schedule amount, so the estimate leaves it out."
    return Finding("code_review", f"cpt:{code}", "info", UNPRICED_TITLE, reasoning, code, default_choice="keep")


def with_keep_reason(finding: Finding) -> Finding:
    reasoning = " ".join(part for part in (finding.reasoning.strip(), CORRECT_OR_KEEP) if part)
    return replace(finding, reasoning=reasoning, detail={**finding.detail, KEEP_WITH_REASON: True})


def keeps_with_reason(finding: Finding) -> bool:
    return finding.kind == VISIT_KIND or finding.detail.get(KEEP_WITH_REASON) is True


def _standing_reason(code: str, standing: CodeStanding) -> str:
    if standing.ended is not None:
        return f"{code} was valid through {standing.ended.strftime(DAY_FORMAT)}."
    if standing.starts is not None:
        return f"{code} is valid from {standing.starts.strftime(DAY_FORMAT)}."
    return f"{code} is in no CMS code set for this date of service."
