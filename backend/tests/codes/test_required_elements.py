import re

import pytest

from app.ai.prompts.audit_elements import REQUIRED_ELEMENTS as AUDIT_LISTS
from app.codes.required_elements import ELEMENT_NOTE_KINDS, REQUIRED_ELEMENTS, element_key

HEADING = re.compile(r"^## (?P<kind>.+?)(?: \(.*\))?$")
ITEM = re.compile(r"^- (?P<element>.+)$")
VISIT = {"chief_complaint", "review_of_systems", "assessment", "plan"}
CHECKED_BY_KIND = {
    "SOAP Note": VISIT
    | {"history_of_present_illness", "vital_signs", "physical_examination", "medications", "follow_up"},
    "H&P Note": VISIT
    | {"history_of_present_illness", "vital_signs", "physical_examination", "medications", "allergies"},
    "Progress Note": VISIT | {"interval_history", "physical_examination"},
    "DAP Note": {"assessment", "plan"},
    "Telehealth Initial Note": VISIT | {"history_of_present_illness", "medications", "allergies"},
    "Telehealth Follow-up Note": VISIT | {"interval_history"},
    "Annual Wellness Visit": set(),
    "Advance Care Planning": {"signature"},
    "Nursing Facility Discharge Summary": {"follow_up", "signature"},
    "Wound Care Note": {"assessment", "plan"},
    "Discharge Note": {"follow_up"},
}


def _audit_lists() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    kind = None
    for line in AUDIT_LISTS.splitlines():
        heading, item = HEADING.match(line), ITEM.match(line)
        if heading:
            kind = heading["kind"]
            found[kind] = set()
        elif item and kind is not None and (key := element_key(item["element"])) is not None:
            found[kind].add(key)
    return found


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("Plan with specific actions", "plan"),
        ("Plan (interventions, follow-up)", "plan"),
        ("Admission orders or plan", "plan"),
        ("Follow-up plan", "follow_up"),
        ("Follow up plan", "follow_up"),
        ("Advance care planning addressed", None),
        ("Written screening schedule or personalized prevention plan", None),
        ("Practitioner signature with date", "signature"),
        ("Physical exam", "physical_examination"),
        ("Vitals", "vital_signs"),
        ("HPI", "history_of_present_illness"),
        ("Medications (home medications with dose, route and frequency)", "medications"),
        ("Discharge medications reconciled with the patient", None),
    ],
)
def test_an_element_is_named_by_its_whole_name_or_its_head_never_by_a_word_inside_it(written, expected):
    assert element_key(written) == expected


def test_each_note_kind_of_the_audit_checks_exactly_the_elements_read_by_hand_from_its_list():
    assert _audit_lists() == CHECKED_BY_KIND


def test_the_note_kinds_bodha_states_for_each_element_are_the_ones_whose_audit_list_names_it():
    named = {key: {kind for kind, keys in CHECKED_BY_KIND.items() if key in keys} for key in REQUIRED_ELEMENTS}

    assert {key: set(kinds) for key, kinds in ELEMENT_NOTE_KINDS.items()} == named
