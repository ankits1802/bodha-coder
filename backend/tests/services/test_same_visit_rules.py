from datetime import date, datetime

import pytest

from app.services.finding import VISIT_KIND
from app.services.findings import Finding
from app.services.remittance_matching import same_patient
from app.services.routing import Placement, is_sampleable, place
from app.services.same_visits import SameVisit, Visit

BORN = date(1959, 3, 14)
SEEN = date(2026, 11, 25)
MATCH = Finding(VISIT_KIND, VISIT_KIND, "keep", "Visit level", "", "99215", "99215", default_choice="keep")
HIGH_RISK = Finding("audit_risk", "risk-1", "info", "Cloned note", "", severity="Critical", default_choice="keep")


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Marisol Reyes", "REYES MARISOL"),
        ("Reyes, Marisol", "marisol   reyes"),
        ("O'Neil-Reyes, Marisol", "Marisol O Neil Reyes"),
        ("Marisol Reyes", "Marisol A. Reyes"),
    ],
)
def test_names_match_whatever_their_case_punctuation_spacing_or_order(first, second):
    assert same_patient(first, None, second, None)
    assert same_patient(first, BORN, second, None)
    assert same_patient(first, BORN, second, BORN)


def test_different_people_or_birth_dates_are_not_the_same_patient():
    assert not same_patient("Marisol Reyes", None, "Jonah Pike", None)
    assert not same_patient("Marisol Reyes", BORN, "Marisol Reyes", date(1960, 1, 2))
    assert not same_patient("Reyes", None, "Reyes", None)
    assert not same_patient(None, None, "Marisol Reyes", None)


def test_a_note_holds_a_visit_only_for_the_same_patient():
    held = SameVisit("n1", "p1", SEEN, "visit.pdf", "ready", datetime(2026, 11, 26), "REYES MARISOL", BORN)
    assert held.sees(Visit("p1", SEEN, "Marisol Reyes"))
    assert held.sees(Visit("p1", SEEN, "Marisol Reyes", BORN))
    assert not held.sees(Visit("p1", SEEN, "Marisol Reyes", date(1960, 1, 2)))
    assert not held.sees(Visit("p1", SEEN, "Jonah Pike"))
    assert not held.sees(Visit("p1", SEEN, None))


def _read(note_id: str, stored: str | None, reading: str | None, **changes) -> SameVisit:
    values = {"provider_id": "p1", "service_date": SEEN, "birth_date": None, **changes}
    return SameVisit(
        note_id,
        values["provider_id"],
        values["service_date"],
        f"{note_id}.pdf",
        "ready",
        datetime(2026, 11, 26),
        stored,
        values["birth_date"],
        reading,
    )


def test_two_read_notes_are_one_visit_only_when_their_readings_and_their_names_agree():
    rescan = _read("n2", "Marisol Reyes", "Marisol Reyes")
    assert _read("n1", "REYES MARISOL", "Marisol Reyes").same_visit_as(rescan)
    assert not _read("n1", "REYES MARISOL", "Jonah Pike").same_visit_as(rescan)
    assert not _read("n1", "Jonah Pike", "Marisol Reyes").same_visit_as(rescan)
    assert not _read("n1", "Office Visit", "Jonah Pike").same_visit_as(_read("n2", "Office Visit", "Oda Vale"))


def test_a_name_known_only_from_the_file_name_never_makes_a_visit():
    named = _read("n2", "Reyes Marisol", "Marisol Reyes")
    assert not _read("n1", "Reyes Marisol", None).same_visit_as(named)
    assert not named.same_visit_as(_read("n1", "Reyes Marisol", None))
    assert not named.same_visit_as(named)


def test_one_visit_needs_the_same_provider_day_and_birth_date():
    rescan = _read("n2", "Marisol Reyes", "Marisol Reyes", birth_date=BORN)
    assert _read("n1", "Marisol Reyes", "Marisol Reyes").same_visit_as(rescan)
    assert not _read("n1", "Marisol Reyes", "Marisol Reyes", provider_id="p2").same_visit_as(rescan)
    assert not _read("n1", "Marisol Reyes", "Marisol Reyes", service_date=date(2026, 11, 24)).same_visit_as(rescan)
    assert not _read("n1", "Marisol Reyes", "Marisol Reyes", birth_date=date(1960, 1, 2)).same_visit_as(rescan)


def _placed(items: list[Finding], **flags: bool) -> Placement:
    given = {"flagged": False, "cleared": False, "awaiting_provider": False, "billed_diagnoses": True, **flags}
    return place(items, **given)


def test_a_same_visit_waits_for_a_coder_and_is_never_sampled():
    placed = _placed([MATCH], same_visit=True)
    assert (placed.lane, placed.reason, placed.headline) == ("coder", "same_visit", "Same visit as another note")
    assert not is_sampleable([MATCH], placed, billed_diagnoses=True)
    assert (_placed([MATCH]).lane, _placed([MATCH]).reason) == ("approve", "matches")


def test_compliance_and_a_waiting_provider_come_before_the_same_visit_and_it_before_a_return():
    assert _placed([MATCH, HIGH_RISK], same_visit=True).lane == "compliance"
    assert _placed([MATCH], flagged=True, same_visit=True).lane == "compliance"
    assert _placed([MATCH], awaiting_provider=True, same_visit=True).reason == "waiting_on_provider"
    assert _placed([MATCH], returned=True, same_visit=True).reason == "same_visit"
