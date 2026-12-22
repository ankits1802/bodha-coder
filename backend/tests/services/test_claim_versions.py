import pytest

from app.codes.billing_codes import Code
from app.core.errors import Conflict
from app.models import Note
from app.services.claim_versions import (
    CLAIM_CHANGED,
    READING_CHANGED,
    claim_version,
    refuse_changed_claim,
    refuse_other_reading,
)

VISIT, DIAGNOSIS = Code("99214", "CPT"), Code("I10", "ICD-10")


def test_the_version_changes_with_the_reading_the_codes_the_modifiers_and_the_units():
    note = Note(current_analysis_id="reading-1")
    versions = {
        claim_version(note, [VISIT, DIAGNOSIS]),
        claim_version(Note(current_analysis_id="reading-2"), [VISIT, DIAGNOSIS]),
        claim_version(note, [VISIT]),
        claim_version(note, [Code("99214", "CPT", modifiers=("25",)), DIAGNOSIS]),
        claim_version(note, [Code("99214", "CPT", units=2), DIAGNOSIS]),
    }
    assert len(versions) == 5
    assert claim_version(note, [VISIT, DIAGNOSIS]) in versions


def test_a_claim_or_a_reading_other_than_the_one_seen_is_refused():
    note = Note(current_analysis_id="reading-1")
    refuse_changed_claim(note, [VISIT], claim_version(note, [VISIT]))
    refuse_other_reading(note, "reading-1")
    with pytest.raises(Conflict, match=CLAIM_CHANGED):
        refuse_changed_claim(note, [DIAGNOSIS], claim_version(note, [VISIT]))
    with pytest.raises(Conflict, match=READING_CHANGED):
        refuse_other_reading(note, "reading-0")


def test_a_screen_opened_before_versions_existed_may_still_approve():
    refuse_changed_claim(Note(current_analysis_id="reading-1"), [VISIT], None)
    refuse_other_reading(Note(current_analysis_id="reading-1"), None)
