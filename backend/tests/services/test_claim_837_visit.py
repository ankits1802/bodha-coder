from dataclasses import replace
from datetime import date

import pytest

from app.services.claim_837 import Address, BilledDrug, Person, Rendering, ServiceFacility, write_837p
from app.services.claim_837_check import problems_837p
from tests.claim_files import OFFICE_VISIT, claim_file, self_claim

FACILITY = ServiceFacility(
    "Cedar Grove", "1245319599", Address("410 Orchard Rd", None, "Naperville", "IL", "605401234")
)
REFERRING = Rendering(Person("Hart", "Ben"), "1234567893", None)
STEROID = replace(OFFICE_VISIT, code="J1100", modifiers=(), units=4, drug=BilledDrug("00641036725", "1", "ML"))
FULL = self_claim(
    place_code="21",
    facility=FACILITY,
    referring=REFERRING,
    admission_date=date(2026, 11, 23),
    clia_number="05D1234567",
    lines=(OFFICE_VISIT, STEROID),
)


def test_the_visit_facts_are_written_where_the_guide_puts_them():
    text = write_837p(claim_file(FULL))
    segments = text.split("~")
    start = next(index for index, segment in enumerate(segments) if segment.startswith("CLM*"))
    assert segments[start + 1 : start + 10] == [
        "DTP*435*D8*20261123",
        "REF*X4*05D1234567",
        "HI*ABK:E1165*ABF:I10",
        "NM1*DN*1*HART*BEN****XX*1234567893",
        "NM1*82*1*VARGA*ELENA****XX*1234567893",
        "PRV*PE*PXC*207R00000X",
        "NM1*77*2*CEDAR GROVE*****XX*1245319599",
        "N3*410 ORCHARD RD",
        "N4*NAPERVILLE*IL*605401234",
    ]
    line = segments.index("LX*2")
    assert segments[line + 2 : line + 5] == ["DTP*472*D8*20261125", "LIN**N4*00641036725", "CTP****1*ML"]
    assert problems_837p(text) == []


def test_a_facility_without_an_npi_is_sent_by_its_name_and_address():
    text = write_837p(claim_file(replace(FULL, facility=replace(FACILITY, npi=None))))
    assert "~NM1*77*2*CEDAR GROVE~N3*" in text
    assert problems_837p(text) == []


@pytest.mark.parametrize(
    ("written", "broken", "problem"),
    [
        ("DTP*435*D8*20261123", "DTP*435*D8*20261323", "DTP*435 must hold D8 and a date"),
        ("REF*X4*05D1234567", "REF*X4*051234567", "REF02 is not a CLIA number"),
        ("*XX*1234567893~NM1*82", "*XX*1234567890~NM1*82", "NM109 is not a valid NPI"),
        ("LIN**N4*00641036725", "LIN**N4*0641036725", "LIN must hold N4 and an NDC of 11 digits"),
        ("N4*NAPERVILLE*IL*605401234", "N4*NAPERVILLE*IL*60540", "a nine-digit ZIP code"),
        ("CTP****1*ML", "CTP****0*ML", "CTP must hold a quantity and its unit"),
        ("REF*X4*05D1234567~HI*ABK:E1165*ABF:I10", "HI*ABK:E1165*ABF:I10~REF*X4*05D1234567", "out of order"),
    ],
)
def test_a_wrong_visit_fact_is_found_in_the_finished_file(written, broken, problem):
    text = write_837p(claim_file(FULL))
    assert text.count(written) == 1
    assert any(problem in found for found in problems_837p(text.replace(written, broken)))


def test_an_inpatient_claim_without_its_admission_date_is_found():
    text = write_837p(claim_file(replace(FULL, admission_date=None)))
    assert [found.partition(": ")[2] for found in problems_837p(text)] == ["an inpatient claim needs DTP*435"]


def test_an_ndc_without_its_quantity_is_found():
    text = write_837p(claim_file(FULL)).replace("CTP****1*ML~", "").replace("SE*37*", "SE*36*")
    assert [found.partition(": ")[2] for found in problems_837p(text)] == ["LIN and CTP go together"]
