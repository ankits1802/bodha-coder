from datetime import date

from app.adapters.demo_answers import DemoCodeBook
from app.adapters.demo_model import DemoModelClient
from app.ai.contracts import BilledCode, ReviewInputs
from app.ai.review import review_note
from app.codes.billing_codes import Code
from app.codes.em import em_ladder
from app.services.findings import build_findings
from app.services.fix_items import FINDING, MISSING, SPECIFICITY, fix_items
from tests.fakes import NOTE_TEXT

SERVICE_DATE = date(2026, 11, 25)
BILLED = (Code("99214", "CPT"), Code("E11.65", "ICD-10"), Code("I10", "ICD-10"))
QUESTIONED_WEEKS = 14
MATCHING_WEEKS = 1


def _inputs(weeks: int) -> ReviewInputs:
    return ReviewInputs(
        sections=frozenset({"em", "diagnoses", "code_review", "cdi", "audit"}),
        setting="office",
        place_of_service="11",
        visit_type="Established patient",
        service_date=SERVICE_DATE,
        billed_codes=tuple(BilledCode(code.code, code.type) for code in BILLED),
        note_text=f"{NOTE_TEXT} Return in {weeks} weeks.",
    )


async def _items(icd_catalog, weeks: int):
    client = DemoModelClient(DemoCodeBook(em_ladder=em_ladder, icd_name=icd_catalog.describe))
    report = (await review_note(client, _inputs(weeks))).report
    findings = build_findings(report, BILLED, icd_catalog.for_service_date(SERVICE_DATE))
    return fix_items(findings, report.audit.model_dump() if report.audit else None)


async def test_a_questioned_demo_note_gives_the_provider_a_finding_and_a_gap_to_fix(icd_catalog):
    items = await _items(icd_catalog, QUESTIONED_WEEKS)

    assert [item.group for item in items] == [FINDING, SPECIFICITY, MISSING]
    assert items[0].topic == "Reason for the follow-up interval not stated"
    assert items[1].text == (
        "Please document any further detail you can confirm about “Hypertension above goal, add amlodipine”."
    )


async def test_a_demo_note_that_matches_adds_no_finding_or_gap(icd_catalog):
    assert [item.group for item in await _items(icd_catalog, MATCHING_WEEKS)] == [MISSING]
