from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from app.ai.contracts import DiagnosisFinding, MeatElements
from app.codes.billing_codes import Code
from app.services.findings import Finding, diagnosis_findings

SERVICE_DAY = date(2026, 11, 25)
BILLED = (Code("99214", "CPT"), Code("I10", "ICD-10"), Code("E11.9", "ICD-10"), Code("E78.5", "ICD-10"))
TREATED = {
    "monitor": {"present": False, "quote": "", "state": "no"},
    "evaluate": {"present": True, "quote": "BP 152/94 today", "state": "met"},
    "assess": {"present": True, "quote": "Hypertension, above goal", "state": "met"},
    "treat": {"present": True, "quote": "Increase lisinopril to 40 mg", "state": "not_found"},
}
NOTHING = {name: {"present": False, "quote": "", "state": "no"} for name in TREATED}


def _diagnosis(code: str, status: str, elements: dict[str, Any] | None) -> DiagnosisFinding:
    meat = None if elements is None else MeatElements.model_validate(elements)
    return DiagnosisFinding(name=code, icd10=code, status=status, meat=f"MEAT for {code}.", meat_elements=meat)


@pytest.fixture(scope="module")
def findings(icd_catalog) -> dict[str, Finding]:
    diagnoses = [
        _diagnosis("I10", "unsupported", TREATED),
        _diagnosis("E11.65", "supported", NOTHING),
        _diagnosis("E78.5", "supported", None),
        _diagnosis("R20.2", "supported", TREATED),
    ]
    built = diagnosis_findings(diagnoses, BILLED, icd_catalog.for_service_date(SERVICE_DAY))
    return {finding.key: finding for finding in built}


def test_a_diagnosis_keeps_each_checked_element_with_its_state_and_quote(findings):
    assert findings["dx:I10"].detail["meat_elements"] == {
        "monitor": {"state": "no", "quote": ""},
        "evaluate": {"state": "met", "quote": "BP 152/94 today"},
        "assess": {"state": "met", "quote": "Hypertension, above goal"},
        "treat": {"state": "not_found", "quote": "Increase lisinopril to 40 mg"},
    }
    assert findings["dx:I10"].detail["meat"] == "MEAT for I10."


def test_the_elements_never_move_the_status_and_a_verified_addition_stays_an_add(findings):
    assert (findings["dx:I10"].action, findings["dx:I10"].default_choice) == ("remove", "accept")
    assert findings["dx:I10"].detail["status"] == "unsupported"
    assert (findings["dx:R20.2"].action, findings["dx:R20.2"].code_after) == ("add", "R20.2")


def test_a_replaced_and_an_added_code_carry_the_elements_of_the_documented_diagnosis(findings):
    replaced = findings["dx:E11.9"]
    assert (replaced.action, replaced.code_after) == ("replace", "E11.65")
    assert {item["state"] for item in replaced.detail["meat_elements"].values()} == {"no"}
    assert findings["dx:R20.2"].detail["meat_elements"]["assess"] == {
        "state": "met",
        "quote": "Hypertension, above goal",
    }


def test_a_diagnosis_read_before_the_elements_has_no_elements_in_its_detail(findings):
    assert findings["dx:E78.5"].detail == {"meat": "MEAT for E78.5.", "suggestion": "", "status": "supported"}
