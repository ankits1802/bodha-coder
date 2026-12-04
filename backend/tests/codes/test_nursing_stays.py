from datetime import date

import pytest

from app.codes.billing_codes import parse_code_list
from app.codes.nursing_stays import EarlierVisit, repeated_initial_visit, subsequent_for_initial

NOVEMBER_25 = date(2026, 11, 25)
SPECIALTY = "Internal medicine"
ADMITTED = EarlierVisit(date(2026, 11, 2), "31", "99306", SPECIALTY)


def _repeated(history, *, text: str = "99305, I10", place: str = "31", specialty=SPECIALTY, mdm=None):
    codes = parse_code_list(text).codes
    flag = repeated_initial_visit(codes, place, NOVEMBER_25, history, specialty=specialty, mdm=mdm)
    return None if flag is None else flag.as_json()


def test_a_second_initial_visit_in_a_continuing_stay_names_the_first_and_the_subsequent_code():
    assert _repeated([ADMITTED]) == {
        "rule": "initial_visit_repeated",
        "severity": "risk",
        "codes": ["99305"],
        "earlier": "2026-11-02",
        "suggested": "99309",
    }
    subsequent = EarlierVisit(date(2026, 11, 9), "31", "99309", SPECIALTY)
    assert _repeated([ADMITTED, subsequent])["earlier"] == "2026-11-02"
    assert _repeated([EarlierVisit(date(2026, 11, 2), "32", "99304", None)])["earlier"] == "2026-11-02"


@pytest.mark.parametrize(
    ("initial", "mdm", "subsequent"),
    [
        ("99304", "Low", "99308"),
        ("99304", "Straightforward", "99307"),
        ("99305", None, "99309"),
        ("99306", "High", "99310"),
    ],
)
def test_the_initial_code_switches_to_its_subsequent_level(initial, mdm, subsequent):
    assert subsequent_for_initial(initial, mdm) == subsequent
    assert _repeated([ADMITTED], text=f"{initial}, I10", mdm=mdm)["suggested"] == subsequent


def test_a_discharge_or_a_hospital_stay_since_the_first_visit_starts_a_new_stay():
    for discharge_day in (date(2026, 11, 2), date(2026, 11, 10), NOVEMBER_25):
        assert _repeated([ADMITTED, EarlierVisit(discharge_day, "31", "99315", SPECIALTY)]) is None
    for code in ("99223", "99232", "99238"):
        assert _repeated([ADMITTED, EarlierVisit(date(2026, 11, 20), "21", code, SPECIALTY)]) is None


def test_a_hospital_discharge_on_the_day_of_the_first_admission_does_not_end_the_stay():
    hospital_discharge = EarlierVisit(date(2026, 11, 2), "21", "99238", SPECIALTY)
    assert _repeated([ADMITTED, hospital_discharge])["earlier"] == "2026-11-02"


def test_seventy_days_without_a_facility_visit_means_the_stay_has_ended():
    early = EarlierVisit(date(2026, 9, 1), "32", "99304", SPECIALTY)
    assert _repeated([early]) is None
    last_seen = EarlierVisit(date(2026, 9, 16), "32", "99309", SPECIALTY)
    assert _repeated([early, last_seen])["earlier"] == "2026-09-01"
    gap = EarlierVisit(date(2026, 9, 15), "32", "99309", SPECIALTY)
    assert _repeated([early, gap]) is None


def test_a_facility_visit_by_telehealth_counts_toward_the_stay():
    by_video = EarlierVisit(date(2026, 11, 2), "02", "99306", SPECIALTY)
    assert _repeated([by_video])["earlier"] == "2026-11-02"
    assert _repeated([ADMITTED], place="02")["earlier"] == "2026-11-02"
    early = EarlierVisit(date(2026, 9, 1), "32", "99304", SPECIALTY)
    seen_by_video = EarlierVisit(date(2026, 9, 16), "02", "99309", SPECIALTY)
    assert _repeated([early, seen_by_video])["earlier"] == "2026-09-01"


def test_another_setting_specialty_or_day_starts_no_repeat():
    assert _repeated([EarlierVisit(date(2026, 11, 2), "11", "99306", SPECIALTY)]) is None
    assert _repeated([EarlierVisit(date(2026, 11, 2), "31", "99306", "Cardiology")]) is None
    assert _repeated([EarlierVisit(NOVEMBER_25, "31", "99306", SPECIALTY)]) is None
    assert _repeated([ADMITTED], place="11") is None
    assert _repeated([ADMITTED], text="99309, I10") is None
    assert _repeated([]) is None
