from datetime import date

from app.ai.contracts import ReviewReport
from app.codes.billing_codes import parse_code_list
from app.services.finding import Encounter, Finding
from app.services.findings import build_findings
from tests.em_reports import timed_em

NURSING_FACILITY = "31"
JUNE_2023 = date(2023, 6, 1)
JUNE_2024 = date(2024, 6, 3)


def _findings(icd_catalog, billed: str, em_code: str, minutes: int, day: date) -> dict[str, Finding]:
    icd = icd_catalog.for_service_date(day)
    report = ReviewReport(em=timed_em(em_code, minutes))
    found = build_findings(report, parse_code_list(billed).codes, icd, encounter=Encounter(NURSING_FACILITY, day))
    return {item.key: item for item in found}


def test_a_2023_initial_visit_of_47_minutes_supports_the_99306_billed(icd_catalog):
    visit = _findings(icd_catalog, "99306, I10", "99306", 47, JUNE_2023)["em"]
    later = _findings(icd_catalog, "99306, I10", "99306", 47, JUNE_2024)["em"]

    assert (visit.action, visit.code_after, visit.detail["levels"][-1]["needed"]) == ("keep", "99306", 45)
    assert (later.action, later.code_after, later.detail["levels"][-1]["needed"]) == ("lower", "99305", 50)


def test_a_2023_subsequent_visit_of_17_minutes_supports_the_99308_billed(icd_catalog):
    visit = _findings(icd_catalog, "99308, I10", "99308", 17, date(2023, 3, 14))["em"]

    assert (visit.action, visit.code_after) == ("keep", "99308")


def test_99418_billed_with_a_2023_99306_of_62_minutes_stays_on_the_claim(icd_catalog):
    kept = _findings(icd_catalog, "99306, 99418, I10", "99306", 62, JUNE_2023)
    removed = _findings(icd_catalog, "99306, 99418, I10", "99306", 62, JUNE_2024)

    assert "cpt:99418" not in kept
    assert removed["cpt:99418"].action == "remove"
