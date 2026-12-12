import pytest

from app.codes.billing_codes import Code, parse_code_list
from app.codes.em import EM_FAMILIES, VISIT_TYPE_BY_FAMILY, VISIT_TYPES, visit_type_of
from app.models import Note
from app.services.visit_types import VisitTypeChoice, billed_visit_type, upload_visit_type, visit_type_records


@pytest.mark.parametrize(
    ("code", "visit_type"),
    [
        ("99304", "Initial visit"),
        ("99306", "Initial visit"),
        ("99307", "Subsequent visit"),
        ("99310", "Subsequent visit"),
        ("99315", "Discharge"),
        ("99202", "New patient"),
        ("99205", "New patient"),
        ("99211", "Established patient"),
        ("99215", "Established patient"),
        ("99242", "Consultation"),
        ("99221", "Initial visit"),
        ("99233", "Subsequent visit"),
        ("99235", "Admitted and discharged the same day"),
        ("99239", "Discharge"),
        ("99344", "New patient"),
        ("99350", "Established patient"),
        ("99283", None),
        ("99291", None),
        ("G0439", None),
    ],
)
def test_each_billed_visit_family_names_its_visit_type(code, visit_type):
    assert visit_type_of(code) == visit_type


def test_every_visit_type_fits_the_note_column_and_every_family_but_emergency_and_critical_care_has_one():
    assert all(len(item) <= 40 for item in VISIT_TYPES)
    assert set(VISIT_TYPE_BY_FAMILY.values()) <= set(VISIT_TYPES)
    assert {family.id for family in EM_FAMILIES} - set(VISIT_TYPE_BY_FAMILY) == {"emergency", "critical_care"}


def test_the_first_billed_visit_code_sets_the_visit_type():
    found = billed_visit_type(parse_code_list("I10, 99309, 99497").codes)
    assert (found.visit_type, found.code) == ("Subsequent visit", "99309")
    assert billed_visit_type(parse_code_list("99497, I10").codes) is None
    assert billed_visit_type((Code("99283", "CPT"),)) is None


@pytest.mark.parametrize(
    ("chosen", "billed", "choice"),
    [
        (None, "99304, I10", VisitTypeChoice("Initial visit", "from billed code 99304")),
        ("Established patient", "99304", VisitTypeChoice("Established patient", "chosen at upload")),
        (None, "99214", VisitTypeChoice("Established patient")),
        (None, "I10", VisitTypeChoice("Established patient")),
    ],
)
def test_at_upload_a_choice_wins_then_the_billed_code_then_the_batch(chosen, billed, choice):
    assert upload_visit_type(chosen, "Established patient", parse_code_list(billed).codes) == choice


def test_the_source_of_a_visit_type_is_recorded_by_bodha_or_by_the_person_who_chose_it():
    note = Note(id="note-1")
    billed = VisitTypeChoice("Initial visit", "from billed code 99304")
    chosen = VisitTypeChoice("Established patient", "chosen at upload")
    [by_bodha] = visit_type_records(note, billed, batch="Established patient", user_id="user-1")
    [by_person] = visit_type_records(note, chosen, batch="Established patient", user_id="user-1")
    assert (by_bodha.actor_id, by_bodha.old_value, by_bodha.new_value, by_bodha.reason) == (
        None,
        "Established patient",
        "Initial visit",
        "from billed code 99304",
    )
    assert (by_person.actor_id, by_person.reason) == ("user-1", "chosen at upload")
    assert visit_type_records(note, chosen, batch="Established patient", user_id=None) == []
    assert visit_type_records(note, VisitTypeChoice("Established patient"), batch="x", user_id="user-1") == []
