from datetime import date

import pytest

from app.ai.contracts import DiagnosisFinding, PatientFacts, ReviewReport
from app.ai.hcc import HccReview, SuspectedCondition
from app.codes.billing_codes import Code
from app.codes.hcc import HccCategory, HccInteraction, HccMapping, HccModel
from app.codes.icd import load_catalog
from app.services.findings import build_findings
from app.services.risk_adjustment import risk_adjustment_findings
from app.services.routing import choices_for, open_questions, place
from tests.em_reports import em_at

BILLED = (Code("99214", "CPT"), Code("E11.9", "ICD-10"), Code("I50.22", "ICD-10"))


def _factors(aged: float, disabled: float, institutional: float = 0.0) -> dict[str, float]:
    return {"aged": aged, "disabled": disabled, "institutional": institutional}


@pytest.fixture(scope="module")
def model() -> HccModel:
    categories = {
        "HCC37": HccCategory("HCC37", "Diabetes with Complications", _factors(0.166, 0.191), ("HCC38",), ("DM",)),
        "HCC38": HccCategory("HCC38", "Diabetes without Complications", _factors(0.166, 0.191, 0.28), (), ("DM",)),
        "HCC48": HccCategory("HCC48", "Morbid Obesity", _factors(0.186, 0.144)),
        "HCC226": HccCategory("HCC226", "Heart Failure", _factors(0.36, 0.442, 0.217), (), ("HF",)),
        "HCC328": HccCategory("HCC328", "Chronic Kidney Disease, Stage 3B", _factors(0.127, 0.179)),
    }
    mappings = {
        "E119": (HccMapping("HCC38"),),
        "E1122": (HccMapping("HCC37"),),
        "E6601": (HccMapping("HCC48"),),
        "I5022": (HccMapping("HCC226"),),
        "N1832": (HccMapping("HCC328"),),
    }
    return HccModel(
        "2027",
        mappings,
        categories,
        counts={count: _factors(0, 0) for count in range(1, 11)},
        interactions=(HccInteraction("DM_HF", _factors(0.112, 0.023, 0.209), ("DM", "HF")),),
    )


@pytest.fixture(scope="module")
def icd():
    return load_catalog().for_service_date(date(2026, 11, 25))


def _supported(code: str, name: str) -> DiagnosisFinding:
    return DiagnosisFinding(name=name, icd10=code, status="supported", evidence=[name])


def _suspected(code: str) -> SuspectedCondition:
    return SuspectedCondition(condition="CKD", icd10=code, query="eGFR 38 and 40. Please clarify.", options=["A", "B"])


def _report(age: int | None, *suspected: SuspectedCondition, birth_date: date | None = None) -> ReviewReport:
    return ReviewReport(
        patient=PatientFacts(age=age, sex="female", birth_date=birth_date),
        em=em_at("99214", "Moderate"),
        diagnoses=[
            _supported("E11.22", "Type 2 diabetes with diabetic chronic kidney disease"),
            _supported("I50.22", "Chronic systolic heart failure"),
            _supported("E66.01", "Morbid obesity"),
        ],
        hcc=HccReview(paymentYear="2027", suspected=list(suspected)),
    )


def _summary(findings):
    return next(item for item in findings if item.key == "hcc")


def test_categories_are_captured_or_missed_and_scored_from_the_factors(model, icd):
    findings = risk_adjustment_findings(_report(70), BILLED, icd, model)
    detail = _summary(findings).detail
    assert detail["segment"] == "Community, non-dual, aged"
    assert (detail["score_billed"], detail["score_documented"]) == (0.638, 0.824)
    assert [(row["hcc"], row["status"], row["codes"], row["factor"]) for row in detail["categories"]] == [
        ("HCC37", "missed", ["E11.22"], 0.166),
        ("HCC48", "missed", ["E66.01"], 0.186),
        ("HCC226", "captured", ["I50.22"], 0.36),
    ]


def test_a_known_birth_date_sets_the_age_on_the_first_of_february_of_the_payment_year(model, icd):
    report = _report(64, birth_date=date(1962, 1, 15))
    detail = _summary(risk_adjustment_findings(report, BILLED, icd, model)).detail
    assert (detail["age"], detail["age_from"], detail["segment"]) == (65, "birth_date", "Community, non-dual, aged")
    assert (detail["score_billed"], detail["score_documented"]) == (0.638, 0.824)


def test_a_nursing_facility_resident_is_scored_in_the_estimated_institutional_segment(model, icd):
    resident = _summary(risk_adjustment_findings(_report(80), BILLED, icd, model, place_code="32")).detail
    assert resident["segment"] == "Institutional, estimated from the nursing facility place of service"
    assert (resident["segment_estimated"], resident["score_billed"]) == (True, 0.706)
    skilled = _summary(risk_adjustment_findings(_report(80), BILLED, icd, model, place_code="31")).detail
    assert (skilled["segment"], skilled["score_billed"]) == ("Community, non-dual, aged", 0.638)


def test_without_a_birth_date_the_age_comes_from_the_note(model, icd):
    detail = _summary(risk_adjustment_findings(_report(64), BILLED, icd, model)).detail
    assert (detail["age"], detail["age_from"], detail["segment"]) == (64, "note", "Community, non-dual, disabled")
    unknown = _summary(risk_adjustment_findings(_report(None), BILLED, icd, model)).detail
    assert (unknown["age"], unknown["age_from"]) == (None, None)


def test_a_billed_category_without_documentation_is_unsupported(model, icd):
    report = _report(70).model_copy(update={"diagnoses": [_supported("I50.22", "Chronic systolic heart failure")]})
    rows = _summary(risk_adjustment_findings(report, BILLED, icd, model)).detail["categories"]
    assert [(row["hcc"], row["status"]) for row in rows] == [("HCC38", "unsupported"), ("HCC226", "captured")]


def test_a_condition_documented_only_as_stable_is_not_captured(model, icd):
    stable_only = DiagnosisFinding(
        name="Chronic systolic heart failure", icd10="I50.22", status="unsupported", evidence=["CHF, stable."]
    )
    diagnoses = [_supported("E11.9", "Type 2 diabetes"), stable_only]
    report = _report(70).model_copy(update={"diagnoses": diagnoses})
    rows = _summary(risk_adjustment_findings(report, BILLED, icd, model)).detail["categories"]
    assert [(row["hcc"], row["status"]) for row in rows] == [("HCC38", "captured"), ("HCC226", "unsupported")]


def test_without_an_age_categories_are_listed_without_scores(model, icd):
    detail = _summary(risk_adjustment_findings(_report(None), BILLED, icd, model)).detail
    assert (detail["segment"], detail["score_billed"], detail["score_documented"]) == (None, None, None)
    assert [row["factor"] for row in detail["categories"]] == [None, None, None]


def test_suspected_conditions_become_questions_only_when_new_and_risk_adjusting(model, icd):
    report = _report(70, _suspected("N18.32"), _suspected("I50.22"), _suspected("I10"), _suspected("E11.9"))
    findings = risk_adjustment_findings(report, BILLED, icd, model)
    asked = [item for item in findings if item.key.startswith("hcc:")]
    assert [item.key for item in asked] == ["hcc:N18.32"]
    item = asked[0]
    assert (item.kind, item.action, item.code_before, item.code_after) == ("diagnosis", "ask", None, None)
    assert (item.title, item.default_choice) == ("eGFR 38 and 40. Please clarify.", "ask")
    assert item.detail["hccs"] == [{"hcc": "HCC328", "label": "Chronic Kidney Disease, Stage 3B"}]
    assert item.detail["options"] == ["A", "B", "Clinically undetermined"]


def test_without_a_vendored_model_only_the_unavailable_summary_is_shown(icd):
    findings = risk_adjustment_findings(_report(70, _suspected("N18.32")), BILLED, icd, None)
    assert [(item.key, item.detail["available"]) for item in findings] == [("hcc", False)]


def test_the_summary_is_not_a_code_change_and_suspected_items_are_questions(model, icd):
    report = _report(70, _suspected("N18.32"))
    findings = risk_adjustment_findings(report, BILLED, icd, model)
    placed = place(findings, flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)
    assert (placed.lane, placed.reason) == ("provider", "questions")
    assert [item.key for item in open_questions(findings, choices_for(findings, {}))] == ["hcc:N18.32"]


def test_build_findings_uses_the_vendored_cms_model(icd):
    report = _report(70)
    detail = _summary(build_findings(report, BILLED, icd)).detail
    assert (detail["model"], detail["payment_year"], detail["available"]) == ("CMS-HCC V28", "2027", True)
    assert [(row["hcc"], row["status"]) for row in detail["categories"]] == [
        ("HCC37", "missed"),
        ("HCC48", "missed"),
        ("HCC226", "captured"),
    ]
