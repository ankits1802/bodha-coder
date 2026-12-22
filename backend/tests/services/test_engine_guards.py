from datetime import date

import pytest

from app.ai.contracts import AddOnSuggestion, CodeReview, CodeVerdict, DiagnosisFinding, EmReview, ReviewReport
from app.codes.billing_codes import claim_changes, parse_code_list
from app.codes.icd import load_catalog
from app.services.finding import Encounter
from app.services.findings import build_findings
from app.services.routing import choices_for, claim, place
from tests.em_reports import em_at, timed_em
from tests.verified_meat import verified_meat

SERVICE_DATE = date(2026, 11, 25)


@pytest.fixture(scope="module")
def icd():
    return load_catalog().for_service_date(SERVICE_DATE)


def _review(*verdicts: tuple[str, str, str | None]) -> CodeReview:
    items = [
        CodeVerdict(code=code, verdict=verdict, suggested_code=to, reason="Read") for code, verdict, to in verdicts
    ]
    return CodeReview(items=items)


def _payer(plan: str | None) -> Encounter:
    return Encounter("11", SERVICE_DATE, payer_plan=plan)


def _built(icd, billed: str, em: EmReview, review: CodeReview | None = None, plan: str | None = None):
    codes = parse_code_list(billed).codes
    report = ReviewReport(em=em, code_review=review)
    return codes, build_findings(report, codes, icd, encounter=_payer(plan))


def _claim(built, **choices: str) -> list[str]:
    codes, findings = built
    return [code.label() for code in claim(codes, findings, choices_for(findings, choices))]


def _lane(built) -> str:
    return place(built[1], flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True).lane


MODERATE = em_at("99214", "Moderate")
LOW = em_at("99213", "Low")


def test_a_visit_line_the_reading_refuses_leaves_the_claim_and_waits_for_the_coder(icd):
    built = _built(icd, "99213-25, 99204", LOW, _review(("99204", "remove", None)))
    assert _claim(built) == ["99213-25"]
    assert _lane(built) == "coder"


def test_the_visit_the_reading_keeps_is_judged_even_when_it_is_billed_second(icd):
    codes, findings = _built(icd, "99204, 99213-25", LOW, _review(("99204", "remove", None)))
    [visit] = [item for item in findings if item.kind == "em"]
    assert (visit.code_before, visit.action) == ("99213", "keep")
    assert _claim((codes, findings)) == ["99213-25"]


def test_an_only_visit_the_reading_refuses_stays_until_the_coder_decides(icd):
    built = _built(icd, "99495, 99214", MODERATE, _review(("99214", "remove", None)))
    assert _claim(built) == ["99495", "99214"]
    assert _lane(built) == "coder"
    assert _claim(built, **{"cpt:99214": "accept"}) == ["99495"]


def test_units_of_a_prolonged_code_are_counted_over_its_lines(icd):
    em = timed_em("99215", 85)
    assert _claim(_built(icd, "99215, 99417, 99417-95", em)) == ["99215", "99417 ×3"]
    assert _claim(_built(icd, "99215, 99417 x3, 99417-95 x3", em)) == ["99215", "99417 ×3"]
    assert _claim(_built(icd, "99215, 99417 x2, 99417-95", em)) == ["99215", "99417 ×2", "99417-95"]


@pytest.mark.parametrize(
    ("plan", "kept"), [("medicare", "G2212"), ("medicare_advantage", "G2212"), ("commercial", "99417 ×2")]
)
def test_one_prolonged_code_stays_for_a_known_payer(icd, plan, kept):
    assert _claim(_built(icd, "99215, 99417 x2, G2212", timed_em("99215", 72), plan=plan)) == ["99215", kept]


def test_two_prolonged_codes_wait_for_the_coder_when_the_payer_is_unknown(icd):
    built = _built(icd, "99215, 99417 x2, G2212", timed_em("99215", 72))
    assert _claim(built) == ["99215", "99417 ×2", "G2212"]
    assert _lane(built) == "coder"


def test_a_second_prolonged_code_is_not_suggested_beside_the_billed_one(icd):
    em = timed_em("99215", 72, add_on_codes=[AddOnSuggestion(code="99417", units=2)])
    assert _claim(_built(icd, "99215, G2212", em)) == ["99215", "G2212"]


def test_prolonged_units_follow_the_visit_the_coder_keeps(icd):
    billed_two = _built(icd, "99205, 99417 x2", timed_em("99215", 92))
    billed_three = _built(icd, "99205, 99417 x3", timed_em("99215", 92))
    for built in (billed_two, billed_three):
        assert _claim(built) == ["99215", "99417 ×3"]
        assert _claim(built, em="keep") == ["99205", "99417 ×2"]


def test_a_suggested_prolonged_code_goes_when_the_visit_kept_does_not_support_it(icd):
    em = timed_em("99215", 62, add_on_codes=[AddOnSuggestion(code="99417", units=1)])
    assert _claim(_built(icd, "99205", em)) == ["99215", "99417"]
    assert _claim(_built(icd, "99205", em), em="keep") == ["99205"]
    assert _claim(_built(icd, "I10", em), em="keep") == ["I10"]


@pytest.mark.parametrize(
    ("plan", "minutes", "billed", "expected"),
    [
        ("commercial", 80, "99291, 99292 x4", ["99291", "99292"]),
        ("commercial", 105, "99291, 99292", ["99291", "99292 ×2"]),
        ("medicare", 80, "99291, 99292", ["99291"]),
        ("medicare", 104, "99291, 99292", ["99291", "99292"]),
        ("medicare", 134, "99291, 99292", ["99291", "99292 ×2"]),
        (None, 80, "99291, 99292", ["99291", "99292"]),
        (None, 80, "99291, 99292 x4", ["99291", "99292"]),
    ],
)
def test_critical_care_units_follow_the_minutes_and_the_payer(icd, plan, minutes, billed, expected):
    assert _claim(_built(icd, billed, timed_em("99291", minutes), plan=plan)) == expected


def _diagnosis(code: str, name: str) -> DiagnosisFinding:
    meat = verified_meat(name, evaluate="A1c 8.4")
    return DiagnosisFinding(name=name, icd10=code, status="supported", evidence=[name], meat_elements=meat)


def test_two_diagnoses_that_exclude_each_other_are_asked_about_and_not_added(icd):
    codes = parse_code_list("99213").codes
    both = [_diagnosis("E11.9", "Type 2 diabetes"), _diagnosis("E10.9", "Type 1 diabetes")]
    findings = build_findings(ReviewReport(em=LOW, diagnoses=both), codes, icd)
    asked = {item.key: item.action for item in findings if item.kind == "diagnosis"}
    assert asked == {"dx:E11.9": "ask", "dx:E10.9": "ask"}
    assert _claim((codes, findings)) == ["99213"]
    alone = build_findings(ReviewReport(em=LOW, diagnoses=both[:1]), codes, icd)
    assert _claim((codes, alone)) == ["99213", "E11.9"]


def test_time_spent_on_a_separately_billed_service_is_named_beside_a_raise(icd):
    _, findings = _built(icd, "99214-25, 99497", timed_em("99215", 45))
    [visit] = [item for item in findings if item.kind == "em"]
    assert visit.action == "raise"
    assert "99497; those minutes do not count toward the visit" in visit.reasoning


def test_prolonged_time_beside_a_cognitive_assessment_is_judged_against_it(icd):
    assert _claim(_built(icd, "99483, 99417", timed_em("99483", 80))) == ["99483", "99417"]


def test_each_line_of_a_code_counts_as_its_own_change():
    billed = parse_code_list("99215, 99417, 99417-95").codes
    assert claim_changes(parse_code_list("99215, 99417 x3").codes, billed) == 2
    assert claim_changes(billed, billed) == 0
