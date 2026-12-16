from datetime import date

from app.ai.contracts import CodeReview, CodeVerdict, ReviewReport
from app.codes.billing_codes import parse_code_list
from app.services.billed_code_checks import KEEP_WITH_REASON, UNCONFIRMED_CODE_TITLE, UNPRICED_TITLE
from app.services.finding import Encounter, Finding
from app.services.findings import build_findings
from app.services.routing import choices_for, claim
from tests.em_reports import em_at

SERVICE_DAY = date(2026, 11, 25)


def _findings(icd_catalog, billed: str, *, day: date = SERVICE_DAY, review: CodeReview | None = None):
    report = ReviewReport(em=em_at("99214", "Moderate"), code_review=review)
    codes = parse_code_list(billed).codes
    built = build_findings(report, codes, icd_catalog.for_service_date(day), encounter=Encounter("11", day))
    return codes, built


def _by_key(findings: list[Finding]) -> dict[str, Finding]:
    return {item.key: item for item in findings}


def test_drug_lab_and_vaccine_lines_are_information_and_stay_on_the_claim(icd_catalog):
    codes, findings = _findings(icd_catalog, "99214-25, 96372, J1100x10, 36415, 90686, G0008, M54.50")
    items = _by_key(findings)

    assert {key: (items[key].action, items[key].title) for key in items if key.startswith("cpt:")} == {
        "cpt:J1100": ("info", UNPRICED_TITLE),
        "cpt:36415": ("info", UNPRICED_TITLE),
        "cpt:90686": ("info", UNPRICED_TITLE),
        "cpt:G0008": ("info", UNPRICED_TITLE),
    }
    assert all(items[key].default_choice == "keep" for key in items if key.startswith("cpt:"))
    labels = [code.label() for code in claim(codes, findings, choices_for(findings, {}))]
    assert {"96372", "J1100 ×10", "36415", "90686", "G0008"} <= set(labels)


def test_a_code_in_no_cms_set_needs_review_and_may_be_kept_with_a_reason(icd_catalog):
    _, findings = _findings(icd_catalog, "99214, 99999, I10")

    item = _by_key(findings)["cpt:99999"]
    assert (item.action, item.title, item.code_before) == ("review", UNCONFIRMED_CODE_TITLE, "99999")
    assert item.detail[KEEP_WITH_REASON] is True
    assert [rule["id"] for rule in item.detail["why"]["rules"]] == ["cpt.code_set"]
    assert item.reasoning == (
        "99999 is in no CMS code set for this date of service. Correct the billed code, or keep it with a reason."
    )


def test_a_code_billed_after_its_cms_termination_date_needs_review(icd_catalog):
    _, findings = _findings(icd_catalog, "99214, G2211, I10", day=date(2027, 1, 5))

    item = _by_key(findings)["cpt:G2211"]
    assert (item.action, item.detail[KEEP_WITH_REASON]) == ("review", True)
    assert item.reasoning.startswith("G2211 was valid through 31 Dec 2026.")


def test_the_model_may_replace_a_drug_code_with_another_cms_code(icd_catalog):
    verdict = CodeVerdict(code="J3301", verdict="replace", suggested_code="J3300", reason="Preservative-free product.")
    _, findings = _findings(icd_catalog, "99214-25, 20610, J3301x4, M17.11", review=CodeReview(items=[verdict]))

    item = _by_key(findings)["cpt:J3301"]
    assert (item.action, item.code_before, item.code_after) == ("replace", "J3301", "J3300")


def test_a_procedure_the_reading_questions_without_a_cms_replacement_may_be_kept_with_a_reason(icd_catalog):
    verdict = CodeVerdict(code="93000", verdict="replace", suggested_code="99999", reason="A rhythm strip only.")
    _, findings = _findings(icd_catalog, "99214, 93000, I10", review=CodeReview(items=[verdict]))

    item = _by_key(findings)["cpt:93000"]
    assert (item.action, item.code_before, item.code_after) == ("review", "93000", None)
    assert item.detail[KEEP_WITH_REASON] is True
    assert item.reasoning == "A rhythm strip only. Correct the billed code, or keep it with a reason."
    assert [rule["id"] for rule in item.detail["why"]["rules"]] == ["cpt.bundling"]
