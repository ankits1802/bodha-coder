from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from datetime import date

from app.ai.contracts import AddOnSuggestion, CodeOpportunity, CodeReview, EmReview, ModifierSuggestion
from app.codes.billing_codes import MAX_UNITS, MIN_UNITS, MODIFIER_PATTERN, Code, is_known_cpt
from app.codes.modifiers import PRINCIPAL_PHYSICIAN_MODIFIER, modifier_meaning
from app.codes.prolonged import PROLONGED_CODES, VisitTime, prolonged_problem, prolonged_units_due
from app.services.finding import IF_KEPT, VISIT_PROPOSALS, WITH_RAISE, Encounter, Finding

__all__ = [
    "ADD_ON_PREFIX",
    "BILLED_PREFIX",
    "LISTED_PREFIX",
    "MODIFIER_PREFIX",
    "CARE_PLANNING_TIME_KEY",
    "add_on_findings",
    "care_planning_time_finding",
    "modifier_findings",
    "opportunity_findings",
    "principal_physician_shown",
    "prolonged_finding",
    "visit_code",
    "visit_time",
]

ADD_ON_PREFIX = "addon:"
LISTED_PREFIX = "listed:"
BILLED_PREFIX = "cpt:"
MODIFIER_PREFIX = "modifier:"
LEVEL_CHANGES = ("lower", "raise", "replace", "add")
TIME_BASIS = "Time"
PROLONGED_TITLE = "Prolonged service"
CARE_PLANNING_FIRST = "99497"
CARE_PLANNING_MORE = "99498"
CARE_PLANNING_TIME_KEY = f"acp_time:{CARE_PLANNING_MORE}"
CARE_PLANNING_TITLE = f"Lacking time for {CARE_PLANNING_MORE}"
PRINCIPAL_PAYERS = frozenset({"medicare", "medicare_advantage"})
PRINCIPAL_NEEDS = (
    "Modifier AI needs a Medicare or Medicare Advantage payer, a physician billing the visit, and the note's own "
    "words naming that physician the attending, the admitting physician or the physician of record."
)
WITH_VISIT = "It is billed only with {code}, so it stays off the claim unless {code} is accepted as the visit code."
STAYS_WITH_VISIT = "If {code} is accepted as the visit code, the claim keeps {add_on}."
FOLLOWS_VISIT = "If the visit stays {billed}, the time gives {kept} of {add_on}, and the claim follows it."
CARE_PLANNING_REASON = (
    "The reading counts {read} of the {billed} billed units of 99498: each unit needs a further 30 minutes of "
    "advance care planning documented beyond the 99497 block."
)


def visit_code(visit: Finding | None) -> str | None:
    if visit is None:
        return None
    if visit.action in LEVEL_CHANGES and visit.code_after:
        return visit.code_after
    return visit.code_before


def visit_time(em: EmReview, visit: Finding | None, *, service_date: date | None = None) -> VisitTime:
    if visit is not None and "time_minutes" in visit.detail:
        minutes = visit.detail.get("time_minutes")
        by_time = visit.detail.get("basis") == TIME_BASIS
        waits = visit.action in VISIT_PROPOSALS and visit.default_choice == "keep"
        changes = visit.action in LEVEL_CHANGES and not waits
        about = {"billed": visit.code_before, "waits": waits, "changes": changes}
        return VisitTime(visit_code(visit), by_time, minutes, service_date, **about)
    return VisitTime(visit_code(visit), em.basis == TIME_BASIS, em.time_minutes, service_date)


def add_on_findings(
    em: EmReview, billed: tuple[Code, ...], visit: Finding | None, *, service_date: date | None = None
) -> list[Finding]:
    taken = {code.code for code in billed if code.type == "CPT"} | {visit_code(visit)}
    timing = visit_time(em, visit, service_date=service_date)
    found: dict[str, Finding] = {}
    for item in em.add_on_codes:
        code = item.code.strip().upper()
        if code and code not in taken and f"{ADD_ON_PREFIX}{code}" not in found:
            found[f"{ADD_ON_PREFIX}{code}"] = _add_on_finding(code, item, timing)
    return [follows_visit(item, timing) for item in found.values()]


def follows_visit(add_on: Finding, visit: VisitTime) -> Finding:
    if add_on.action != "add" or add_on.code_after not in PROLONGED_CODES:
        return add_on
    if visit.changes:
        return replace(add_on, detail={**add_on.detail, IF_KEPT: _units_if_kept(add_on.code_after, visit)})
    if not visit.waits:
        return add_on
    reasoning = " ".join(part for part in (add_on.reasoning, WITH_VISIT.format(code=visit.code)) if part)
    detail = {**add_on.detail, WITH_RAISE: visit.code}
    return replace(add_on, reasoning=reasoning, detail=detail, default_choice="keep")


def care_planning_time_finding(em: EmReview, billed: tuple[Code, ...], review: CodeReview | None) -> Finding | None:
    extra = next((code for code in billed if code.type == "CPT" and code.code == CARE_PLANNING_MORE), None)
    read = {item.code.strip().upper(): item.units for item in em.add_on_codes}
    if extra is None or CARE_PLANNING_FIRST not in read or read.get(CARE_PLANNING_MORE, 0) >= extra.units:
        return None
    verdicts = {item.code.strip().upper(): item.verdict for item in (review.items if review else [])}
    if verdicts.get(CARE_PLANNING_MORE, "keep") != "keep":
        return None
    reason = CARE_PLANNING_REASON.format(read=read.get(CARE_PLANNING_MORE, 0), billed=extra.units)
    return Finding(
        "code_review",
        CARE_PLANNING_TIME_KEY,
        "remove",
        CARE_PLANNING_TITLE,
        reason,
        extra.code,
        None,
        default_choice="keep",
    )


def prolonged_finding(code: Code, visit: VisitTime, evidence: tuple[str, ...]) -> Finding | None:
    if code.code not in PROLONGED_CODES:
        return None
    key = f"{BILLED_PREFIX}{code.code}"
    judged = _judged_visit(code.code, visit)
    due = prolonged_units_due(code.code, judged)
    if due and judged.waits:
        reason, detail = _unless_accepted(code, judged, due)
        return Finding("code_review", key, "remove", PROLONGED_TITLE, reason, code.code, None, evidence, None, detail)
    problem = prolonged_problem(code.code, code.units, judged)
    kept = _units_if_kept(code.code, visit) if visit.changes else due
    if problem is None and kept == due:
        return None
    detail = {IF_KEPT: kept} if visit.changes else {}
    if due == 0:
        return Finding(
            "code_review", key, "remove", PROLONGED_TITLE, problem or "", code.code, None, evidence, detail=detail
        )
    problem = problem or FOLLOWS_VISIT.format(billed=visit.billed or "no visit code", add_on=code.code, kept=kept)
    units = {"units": due, **detail}
    return Finding("code_review", key, "replace", PROLONGED_TITLE, problem, code.code, code.code, evidence, None, units)


def _judged_visit(add_on: str, visit: VisitTime) -> VisitTime:
    billed = _as_billed(visit)
    return billed if visit.waits and prolonged_units_due(add_on, billed) else visit


def _units_if_kept(add_on: str, visit: VisitTime) -> int:
    return prolonged_units_due(add_on, _as_billed(visit))


def _as_billed(visit: VisitTime) -> VisitTime:
    return replace(visit, code=visit.billed, billed=None, waits=False, changes=False)


def _unless_accepted(code: Code, visit: VisitTime, due: int) -> tuple[str, dict[str, object]]:
    problem = prolonged_problem(code.code, code.units, _as_billed(visit))
    stays = STAYS_WITH_VISIT.format(code=visit.code, add_on=replace(code, units=due).label())
    reason = " ".join(part for part in (problem, stays) if part)
    return reason, {"units": due, WITH_RAISE: visit.code}


def modifier_findings(
    em: EmReview,
    billed: tuple[Code, ...],
    visit: Finding | None,
    add_ons: Iterable[Finding],
    *,
    encounter: Encounter | None = None,
) -> list[Finding]:
    on_visit = visit_code(visit)
    billed_em = visit.code_before if visit is not None else None
    placed: dict[str, set[str]] = {}
    for code in billed:
        if code.type == "CPT":
            placed.setdefault(code.code, set()).update(code.modifiers)
    targets = set(placed) | {on_visit} | {item.code_after for item in add_ons if item.action == "add"}
    found: dict[str, Finding] = {}
    for item in em.modifiers:
        modifier = item.modifier.strip().upper().lstrip("-")
        if not modifier:
            continue
        target = _target(item.code, on_visit, billed_em)
        is_visit = target == on_visit
        billed_as = billed_em if is_visit else target
        if modifier in placed.get(billed_as or "", set()):
            continue
        finding = _modifier_finding(
            modifier,
            target,
            item,
            is_visit=is_visit,
            targets=targets,
            encounter=encounter,
            principal=em.principal_physician_quote,
        )
        found.setdefault(finding.key, finding)
    return list(found.values())


def _target(named: str, on_visit: str | None, billed_em: str | None) -> str | None:
    code = named.strip().upper()
    if not code or code in (on_visit, billed_em):
        return on_visit
    return code


def _add_on_finding(code: str, item: AddOnSuggestion, visit: VisitTime) -> Finding:
    if not is_known_cpt(code):
        return _unconfirmed_add_on(code, item, f"{code} is not a 2026 physician fee schedule code.")
    if not MIN_UNITS <= item.units <= MAX_UNITS:
        return _unconfirmed_add_on(code, item, f"{item.units} units of {code} is outside {MIN_UNITS} to {MAX_UNITS}.")
    problem = prolonged_problem(code, item.units, visit) if code in PROLONGED_CODES else None
    if problem is not None:
        return _unconfirmed_add_on(code, item, problem)
    title = item.name.strip() or "Add-on code"
    evidence = tuple(item.evidence)
    detail = {"add_on": True, "units": item.units}
    return Finding(
        "code_review", f"{ADD_ON_PREFIX}{code}", "add", title, item.reason, None, code, evidence, detail=detail
    )


def _unconfirmed_add_on(code: str, item: AddOnSuggestion, why: str) -> Finding:
    return Finding(
        "code_review",
        f"{ADD_ON_PREFIX}{code}",
        "review",
        "Add-on code not confirmed",
        " ".join(part for part in (why, item.reason) if part),
        evidence=tuple(item.evidence),
        detail={"code": code, "name": item.name, "units": item.units},
        default_choice="keep",
    )


def _modifier_finding(
    modifier: str,
    target: str | None,
    item: ModifierSuggestion,
    *,
    is_visit: bool,
    targets: set[str | None],
    encounter: Encounter | None,
    principal: str,
) -> Finding:
    key = f"{MODIFIER_PREFIX}{modifier}" if is_visit else f"{MODIFIER_PREFIX}{target}:{modifier}"
    readable = target and MODIFIER_PATTERN.match(modifier)
    service_date = encounter.service_date if encounter else None
    meaning = modifier_meaning(target, modifier, service_date=service_date) if readable else None
    if target is None or target not in targets or meaning is None:
        return _unconfirmed_modifier(key, modifier, target, item)
    if modifier == PRINCIPAL_PHYSICIAN_MODIFIER and not principal_physician_shown(principal, encounter):
        return _unconfirmed_modifier(key, modifier, target, item, why=PRINCIPAL_NEEDS)
    return Finding(
        "modifier",
        key,
        "add",
        meaning,
        item.reason,
        target,
        f"{target}-{modifier}",
        tuple(item.evidence),
        detail={"modifier": modifier, "code": target, "on_visit": is_visit},
    )


def principal_physician_shown(quote: str, encounter: Encounter | None) -> bool:
    if encounter is None or encounter.payer_plan not in PRINCIPAL_PAYERS or not encounter.physician:
        return False
    return bool(quote.strip())


def _unconfirmed_modifier(
    key: str, modifier: str, target: str | None, item: ModifierSuggestion, *, why: str = ""
) -> Finding:
    where = f"{target}" if target else "the visit code"
    lead = f"Bodha does not add modifier {modifier} to {where}."
    reason = " ".join(part for part in (lead, why, item.reason) if part)
    return Finding(
        "modifier",
        key,
        "review",
        "Modifier not confirmed",
        reason,
        evidence=tuple(item.evidence),
        detail={"modifier": modifier, "code": target},
        default_choice="keep",
    )


def opportunity_findings(
    review: CodeReview | None, taken: set[str | None], visit: VisitTime | None = None
) -> list[Finding]:
    if review is None:
        return []
    found = [_listed_finding(item, visit) for item in review.opportunities if item.code not in taken]
    return [item for item in found if item is not None]


def _listed_finding(item: CodeOpportunity, visit: VisitTime | None) -> Finding | None:
    units = MIN_UNITS
    if item.code in PROLONGED_CODES:
        units = prolonged_units_due(item.code, visit) if visit is not None else 0
    if units == 0:
        return None
    key, title = f"{LISTED_PREFIX}{item.code}", item.name.strip() or item.code
    detail = {"practice_list": True, "units": units}
    evidence = tuple(item.evidence)
    found = Finding("code_review", key, "add", title, item.reason, None, item.code, evidence, detail=detail)
    return follows_visit(found, visit) if visit is not None else found
