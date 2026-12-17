from datetime import date

import pytest

from app.ai.contracts import AddOnSuggestion, CodeOpportunity, CodeReview, CodeVerdict, EmReview, ReviewReport
from app.codes.billing_codes import parse_code_list
from app.codes.icd import load_catalog
from app.services.findings import Finding, build_findings, suggested_claim
from app.services.override_reasons import agrees_with_bodha
from app.services.routing import choices_for, claim
from tests.em_reports import em_at


def _statement(minutes: int) -> str:
    return f"Total time on the date of the encounter: {minutes} minutes."


TIME_STATEMENT = _statement(70)
NOT_WITH_99214 = "99417 is reported only with 99205, 99215, 99245, 99345, 99350 or 99483, not with 99214."


@pytest.fixture(scope="module")
def icd():
    return load_catalog().for_service_date(date(2026, 11, 25))


def _em(code: str, *, minutes: int | None = 70, by_time: bool = True, add_ons=()) -> EmReview:
    timing = {"time_minutes": minutes, "time_quote": _statement(minutes) if minutes is not None else ""}
    shared = {"evidence": [TIME_STATEMENT], "add_on_codes": list(add_ons), **timing}
    if by_time:
        return EmReview(code=code, basis="Time", **shared)
    return em_at(code, "High", basis="MDM", **shared)


def _findings(icd, billed: str, em: EmReview) -> dict[str, Finding]:
    return {item.key: item for item in build_findings(ReviewReport(em=em), parse_code_list(billed).codes, icd)}


def _claim(icd, billed: str, em: EmReview, decisions=None) -> list[str]:
    codes = parse_code_list(billed).codes
    findings = build_findings(ReviewReport(em=em), codes, icd)
    return [code.label() for code in claim(codes, findings, choices_for(findings, decisions or {}))]


def test_bodha_adds_99417_with_99215_chosen_by_time_and_the_units_the_time_gives(icd):
    em = _em("99215", add_ons=[AddOnSuggestion(code="99417", name="Prolonged service", units=2, reason="70 minutes.")])
    item = _findings(icd, "99215, I10", em)["addon:99417"]
    assert (item.action, item.code_after, item.detail["units"], item.default_choice) == ("add", "99417", 2, "accept")
    assert _claim(icd, "99215, I10", em) == ["99215", "99417 ×2", "I10"]


@pytest.mark.parametrize(
    ("em", "units", "reason"),
    [
        (_em("99214"), 1, NOT_WITH_99214),
        (_em("99215", by_time=False), 2, "99417 needs a visit level chosen by documented total time"),
        (_em("99215", minutes=None), 2, "99417 needs a visit level chosen by documented total time"),
        (_em("99215", minutes=50), 1, "50 minutes is short of the 55 minutes 99417 needs with 99215."),
        (_em("99215"), 1, "70 minutes with 99215 is 2 units of 99417, not 1."),
    ],
)
def test_a_99417_suggestion_that_breaks_a_rule_is_shown_for_review_and_never_added(icd, em, units, reason):
    em = em.model_copy(update={"add_on_codes": [AddOnSuggestion(code="99417", units=units)]})
    item = _findings(icd, "99215, I10", em)["addon:99417"]
    assert (item.action, item.code_after, item.default_choice) == ("review", None, "keep")
    assert reason in item.reasoning
    assert "99417" not in " ".join(_claim(icd, "99215, I10", em))


def test_the_visit_bodha_supports_decides_not_the_one_billed(icd):
    em = _em("99214", add_ons=[AddOnSuggestion(code="99417", units=2)])
    assert _findings(icd, "99215, I10", em)["addon:99417"].action == "review"


def test_99417_with_a_visit_raised_by_time_follows_the_raise_onto_the_claim(icd):
    em = _em("99215", add_ons=[AddOnSuggestion(code="99417", units=2)])
    findings = _findings(icd, "99214, I10", em)
    visit, add_on = findings["em"], findings["addon:99417"]
    assert (visit.action, visit.code_after, visit.default_choice) == ("raise", "99215", "keep")
    assert (add_on.action, add_on.code_after, add_on.default_choice) == ("add", "99417", "keep")
    assert add_on.detail["with_raise"] == "99215"
    assert _claim(icd, "99214, I10", em) == ["99214", "I10"]
    assert _claim(icd, "99214, I10", em, {"addon:99417": "accept"}) == ["99214", "I10"]
    assert _claim(icd, "99214, I10", em, {"em": "accept", "addon:99417": "accept"}) == ["99215", "99417 ×2", "I10"]
    suggested = suggested_claim(ReviewReport(em=em), parse_code_list("99214, I10").codes, icd)
    assert [code.label() for code in suggested] == ["99215", "99417 ×2", "I10"]


@pytest.mark.parametrize("billed", ["99214, 99417x2, I10", "99214, 99417, I10"])
def test_a_billed_99417_stays_on_the_claim_only_with_the_raise_it_needs(icd, billed):
    em = _em("99215")
    item = _findings(icd, billed, em)["cpt:99417"]
    assert (item.action, item.code_before, item.code_after, item.default_choice) == ("remove", "99417", None, "accept")
    assert (item.detail["with_raise"], item.detail["units"]) == ("99215", 2)
    assert item.reasoning == f"{NOT_WITH_99214} If 99215 is accepted as the visit code, the claim keeps 99417 ×2."
    assert _claim(icd, billed, em) == ["99214", "I10"]
    assert _claim(icd, billed, em, {"em": "accept"}) == ["99215", "99417 ×2", "I10"]
    assert "99417" in " ".join(_claim(icd, billed, em, {"cpt:99417": "keep"}))
    suggested = suggested_claim(ReviewReport(em=em), parse_code_list(billed).codes, icd)
    assert [code.label() for code in suggested] == ["99215", "99417 ×2", "I10"]


def test_a_billed_99417_a_capped_raise_does_not_reach_is_removed_either_way(icd):
    em = _em("99215")
    assert "with_raise" not in _findings(icd, "99213, 99417x2, I10", em)["cpt:99417"].detail
    assert _claim(icd, "99213, 99417x2, I10", em) == ["99213", "I10"]
    assert _claim(icd, "99213, 99417x2, I10", em, {"em": "accept"}) == ["99214", "I10"]


def test_99417_waits_with_a_better_paid_visit_of_another_family(icd):
    em = _em("99205", minutes=80, add_ons=[AddOnSuggestion(code="99417", units=1)])
    findings = _findings(icd, "99213, I10", em)
    assert (findings["em"].action, findings["em"].default_choice) == ("replace", "keep")
    assert findings["addon:99417"].detail["with_raise"] == "99205"
    assert _claim(icd, "99213, I10", em) == ["99213", "I10"]
    assert _claim(icd, "99213, I10", em, {"em": "accept", "addon:99417": "accept"}) == ["99205", "99417", "I10"]
    assert _claim(icd, "99213, 99417, I10", em) == ["99213", "I10"]
    assert _claim(icd, "99213, 99417, I10", em, {"em": "accept"}) == ["99205", "99417", "I10"]


def test_99417_waits_with_a_visit_the_coder_decides_beside_a_procedure(icd):
    em = _em("99215", add_ons=[AddOnSuggestion(code="99417", units=2)])
    assert _claim(icd, "20610, I10", em) == ["20610", "I10"]
    accepted = _claim(icd, "20610, I10", em, {"em": "accept", "addon:99417": "accept"})
    assert accepted == ["99215-25", "20610", "99417 ×2", "I10"]


def test_a_billed_99417_the_billed_visit_supports_is_left_alone_while_another_visit_waits(icd):
    findings = _findings(icd, "99215, 99417x2, I10", _em("99205", minutes=80))
    assert (findings["em"].action, findings["em"].default_choice) == ("replace", "keep")
    assert "cpt:99417" not in findings


def test_a_practice_listed_99417_is_offered_only_for_the_units_the_time_gives_and_waits_with_the_raise(icd):
    listed = CodeReview(opportunities=[CodeOpportunity(code="99417", name="Prolonged", evidence=[TIME_STATEMENT])])
    billed = parse_code_list("99214, I10").codes
    raised = {item.key: item for item in build_findings(ReviewReport(em=_em("99215"), code_review=listed), billed, icd)}
    item = raised["listed:99417"]
    assert (item.default_choice, item.detail["units"], item.detail["with_raise"]) == ("keep", 2, "99215")
    short = build_findings(ReviewReport(em=_em("99214", minutes=35), code_review=listed), billed, icd)
    assert "listed:99417" not in {item.key for item in short}


def test_the_code_review_s_reason_stays_on_a_billed_99417_that_waits_with_the_raise(icd):
    reason = "Medicare pays G2212 instead."
    verdict = CodeVerdict(code="99417", verdict="replace", suggested_code="G2212", reason=reason)
    report = ReviewReport(em=_em("99215"), code_review=CodeReview(items=[verdict]))
    findings = {item.key: item for item in build_findings(report, parse_code_list("99214, 99417x2, I10").codes, icd)}
    assert findings["cpt:99417"].action == "remove"
    assert findings["cpt:99417"].reasoning.endswith(f"the claim keeps 99417 ×2. {reason}")


def test_accepting_an_add_on_with_its_raise_agrees_with_bodha(icd):
    em = _em("99215", add_ons=[AddOnSuggestion(code="99417", units=2)])
    findings = list(_findings(icd, "99214, I10", em).values())
    decisions = {item.key: item.default_choice for item in findings}
    assert agrees_with_bodha(findings, decisions | {"em": "accept", "addon:99417": "accept"}) is True
    assert agrees_with_bodha(findings, decisions) is True


def test_g2212_follows_the_medicare_thresholds(icd):
    good = _em("99215", minutes=72, add_ons=[AddOnSuggestion(code="G2212", units=1)])
    assert _findings(icd, "99215, I10", good)["addon:G2212"].action == "add"
    early = _em("99215", minutes=60, add_ons=[AddOnSuggestion(code="G2212", units=1)])
    assert "69 minutes" in _findings(icd, "99215, I10", early)["addon:G2212"].reasoning


def test_a_billed_99417_the_time_supports_is_confirmed_and_can_be_approved(icd):
    findings = _findings(icd, "99215, 99417x2, I10", _em("99215"))
    assert "cpt:99417" not in findings
    assert not [item for item in findings.values() if item.action == "review" and item.code_before]
    assert _claim(icd, "99215, 99417x2, I10", _em("99215")) == ["99215", "99417 ×2", "I10"]


NOT_BY_TIME = "99417 needs a visit level chosen by documented total time, not by medical decision making."


@pytest.mark.parametrize(
    ("em", "reason"),
    [
        (_em("99215", by_time=False), NOT_BY_TIME),
        (_em("99215", minutes=40), "40 minutes is short of the 55 minutes 99417 needs with 99215."),
        (_em("99214"), NOT_WITH_99214),
    ],
)
def test_a_billed_99417_without_support_is_suggested_for_removal(icd, em, reason):
    item = _findings(icd, "99215, 99417, I10", em)["cpt:99417"]
    assert (item.kind, item.action, item.code_before, item.code_after) == ("code_review", "remove", "99417", None)
    assert (item.reasoning, item.default_choice, item.evidence) == (reason, "accept", (TIME_STATEMENT,))
    assert "99417" not in " ".join(_claim(icd, "99215, 99417, I10", em))
    assert "99417" in " ".join(_claim(icd, "99215, 99417, I10", em, {"cpt:99417": "keep"}))


def test_billed_99417_units_the_time_does_not_give_are_corrected(icd):
    item = _findings(icd, "99215, 99417, I10", _em("99215", minutes=72))["cpt:99417"]
    assert (item.action, item.code_before, item.code_after, item.detail["units"]) == ("replace", "99417", "99417", 2)
    assert [rule["id"] for rule in item.detail["why"]["rules"]] == ["addon.prolonged"]
    assert item.reasoning == "72 minutes with 99215 is 2 units of 99417, not 1."
    assert _claim(icd, "99215, 99417, I10", _em("99215", minutes=72)) == ["99215", "99417 ×2", "I10"]
    assert _claim(icd, "99215, 99417, I10", _em("99215", minutes=72), {"cpt:99417": "keep"}) == [
        "99215",
        "99417",
        "I10",
    ]


def test_without_an_em_review_a_billed_99417_is_left_to_the_code_review(icd):
    codes = parse_code_list("99215, 99417, I10").codes
    assert build_findings(ReviewReport(), codes, icd) == []


def test_g0317_is_added_only_with_99310_chosen_by_time_from_85_minutes(icd):
    suggested = [AddOnSuggestion(code="G0317", name="Prolonged nursing facility service", units=1)]
    good = _em("99310", minutes=92, add_ons=suggested)
    assert _findings(icd, "99310, I10", good)["addon:G0317"].action == "add"
    short = _em("99310", minutes=80, add_ons=suggested)
    reasoning = _findings(icd, "99310, I10", short)["addon:G0317"].reasoning
    assert "80 minutes is short of the 85 minutes G0317 needs with 99310." in reasoning
    by_mdm = _em("99310", minutes=92, by_time=False, add_ons=suggested)
    assert _findings(icd, "99310, I10", by_mdm)["addon:G0317"].action == "review"


def test_a_billed_99418_with_99310_by_time_is_confirmed(icd):
    assert "cpt:99418" not in _findings(icd, "99310, 99418, I10", _em("99310", minutes=62))
    short = _findings(icd, "99310, 99418, I10", _em("99310", minutes=50))["cpt:99418"]
    assert (short.action, short.reasoning) == (
        "remove",
        "50 minutes is short of the 60 minutes 99418 needs with 99310.",
    )
