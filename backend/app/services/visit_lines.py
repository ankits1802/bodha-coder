from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from datetime import date

from app.ai.contracts import CodeVerdict
from app.codes.billing_codes import Code
from app.codes.critical_care import MORE_CRITICAL_CARE
from app.codes.em import is_em_code
from app.codes.fees import pays_more
from app.services.billed_code_checks import is_cms_code, with_keep_reason
from app.services.finding import VISIT_KIND, Finding

__all__ = ["judged_first", "visit_line_findings", "visit_lines", "with_separate_time"]

VISIT_LINE_TITLE = "Visit code"
SEPARATELY_TIMED = frozenset({"99406", "99407", "99497", "99498", "90833", "90836", "90838"})
SEPARATE_TIME = "The claim also bills {codes}; those minutes do not count toward the visit."


def visit_lines(codes: tuple[Code, ...]) -> tuple[Code, ...]:
    return tuple(
        code for code in codes if code.type == "CPT" and is_em_code(code.code) and code.code != MORE_CRITICAL_CARE
    )


def judged_first(billed: tuple[Code, ...], verdicts: Mapping[str, CodeVerdict]) -> tuple[Code, ...]:
    visits = visit_lines(billed)
    judged = next((code for code in visits if not _refused(verdicts.get(code.code))), None)
    if judged is None or judged is visits[0]:
        return billed
    return (judged, *(code for code in billed if code is not judged))


def visit_line_findings(
    billed: tuple[Code, ...], verdicts: Mapping[str, CodeVerdict], visit: Finding | None, service_date: date | None
) -> list[Finding]:
    judged = visit.code_before if visit is not None else None
    found: dict[str, Finding] = {}
    for code in visit_lines(billed):
        verdict = verdicts.get(code.code)
        if verdict is None or verdict.verdict == "keep" or code.code in found:
            continue
        if code.code != judged:
            found[code.code] = _other_line(code.code, verdict, service_date)
        elif visit is not None and visit.kind == VISIT_KIND and visit.action == "keep" and _refused(verdict):
            found[code.code] = _objection(code.code, verdict, service_date)
    return list(found.values())


def with_separate_time(visit: Finding, billed: tuple[Code, ...]) -> Finding:
    timed = [code.code for code in billed if code.code in SEPARATELY_TIMED]
    if not timed or visit.action != "raise" or visit.detail.get("basis") != "Time":
        return visit
    note = SEPARATE_TIME.format(codes=" and ".join(dict.fromkeys(timed)))
    return replace(visit, reasoning=f"{visit.reasoning} {note}")


def _refused(verdict: CodeVerdict | None) -> bool:
    return verdict is not None and verdict.verdict in ("remove", "replace")


def _other_line(code: str, verdict: CodeVerdict, service_date: date | None) -> Finding:
    found = _line_finding(code, verdict, service_date)
    if found.code_after and pays_more(found.code_after, code, service_date=service_date):
        return replace(found, default_choice="keep")
    return found


def _objection(code: str, verdict: CodeVerdict, service_date: date | None) -> Finding:
    found = _line_finding(code, verdict, service_date)
    return found if found.action == "review" else replace(found, default_choice="keep")


def _line_finding(code: str, verdict: CodeVerdict, service_date: date | None) -> Finding:
    suggested = (verdict.suggested_code or "").strip().upper()
    after = suggested if suggested != code and suggested and is_cms_code(suggested, service_date) else None
    removed = verdict.verdict == "remove"
    action = "remove" if removed else ("replace" if after else "review")
    found = Finding(
        "code_review",
        f"cpt:{code}",
        action,
        VISIT_LINE_TITLE,
        verdict.reason,
        code,
        None if removed else after,
        tuple(verdict.evidence),
    )
    return with_keep_reason(found) if action == "review" else found
