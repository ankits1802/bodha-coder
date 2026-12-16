from datetime import date

from app.ai.contracts import CodeReview, CodeVerdict, ModifierSuggestion, ReviewReport
from app.codes.billing_codes import parse_code_list
from app.services.finding import Encounter
from app.services.findings import build_findings
from app.services.routing import choices_for, claim
from tests.em_reports import em_at

SERVICE_DAY = date(2026, 11, 25)
BOTH_KNEES = "20610-RT, 20610-LT, M17.0"
ULTRASOUND = CodeVerdict(code="20610", verdict="replace", suggested_code="20611", reason="Ultrasound is recorded.")


def _labels(codes) -> list[str]:
    return [code.label() for code in codes]


def _findings(icd_catalog, codes, report: ReviewReport):
    icd = icd_catalog.for_service_date(SERVICE_DAY)
    return build_findings(report, codes, icd, encounter=Encounter("11", SERVICE_DAY))


def test_the_same_procedure_on_each_side_is_read_as_two_lines():
    parsed = parse_code_list(BOTH_KNEES)
    assert (_labels(parsed.codes), parsed.invalid) == (["20610-RT", "20610-LT", "M17.0"], ())


def test_a_line_repeated_with_the_same_modifiers_is_read_once():
    assert _labels(parse_code_list("20610-RT-59, 20610-59-RT, M17.0").codes) == ["20610-RT-59", "M17.0"]


def test_both_lines_reach_the_claim_and_one_verdict_on_the_code_changes_each(icd_catalog):
    codes = parse_code_list(BOTH_KNEES).codes
    findings = _findings(icd_catalog, codes, ReviewReport(code_review=CodeReview(items=[ULTRASOUND])))
    kept = claim(codes, findings, choices_for(findings, {"cpt:20610": "keep"}))
    replaced = claim(codes, findings, choices_for(findings, {}))

    assert [item.key for item in findings if item.kind == "code_review"] == ["cpt:20610"]
    assert _labels(kept) == ["20610-RT", "20610-LT", "M17.0"]
    assert _labels(replaced) == ["20611-RT", "20611-LT", "M17.0"]


def test_a_modifier_already_on_one_of_the_lines_is_not_suggested_again(icd_catalog):
    codes = parse_code_list("99213-25, 20610-RT, 20610-LT, M17.0").codes
    em = em_at("99213", "Low", modifiers=[ModifierSuggestion(modifier="RT", code="20610")])
    findings = _findings(icd_catalog, codes, ReviewReport(em=em))

    assert [item.key for item in findings if item.kind == "modifier"] == []
