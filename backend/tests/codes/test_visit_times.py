from datetime import date

import pytest

from app.codes.em import code_by_time, em_position, minutes_needed
from app.codes.prolonged import VisitTime, prolonged_problem, prolonged_units

LAST_DAY_OF_2023 = date(2023, 12, 31)
FIRST_DAY_OF_2024 = date(2024, 1, 1)


def _family(code: str):
    return em_position(code)[0]


@pytest.mark.parametrize(
    ("code", "day", "needed"),
    [
        ("99306", LAST_DAY_OF_2023, 45),
        ("99306", FIRST_DAY_OF_2024, 50),
        ("99306", None, 50),
        ("99308", date(2023, 3, 14), 15),
        ("99308", FIRST_DAY_OF_2024, 20),
        ("99307", date(2023, 3, 14), 10),
        ("99305", date(2023, 6, 1), 35),
        ("99310", date(2023, 6, 1), 45),
    ],
)
def test_nursing_facility_times_follow_the_cpt_edition_of_the_date_of_service(code, day, needed):
    assert minutes_needed(code, service_date=day) == needed


def test_47_minutes_reaches_99306_in_2023_and_99305_from_2024():
    assert code_by_time(_family("99306"), 47, service_date=date(2023, 6, 1)) == "99306"
    assert code_by_time(_family("99306"), 47, service_date=FIRST_DAY_OF_2024) == "99305"


def test_17_minutes_reaches_99308_in_2023_and_99307_from_2024():
    assert code_by_time(_family("99308"), 17, service_date=date(2023, 3, 14)) == "99308"
    assert code_by_time(_family("99308"), 17, service_date=FIRST_DAY_OF_2024) == "99307"


def test_99418_with_99306_starts_at_60_minutes_in_2023_and_65_from_2024():
    assert prolonged_units("99418", "99306", 59, service_date=LAST_DAY_OF_2023) == 0
    assert prolonged_units("99418", "99306", 60, service_date=LAST_DAY_OF_2023) == 1
    assert prolonged_units("99418", "99306", 64, service_date=FIRST_DAY_OF_2024) == 0
    assert prolonged_units("99418", "99310", 60, service_date=LAST_DAY_OF_2023) == 1
    assert prolonged_problem("99418", 1, VisitTime("99306", True, 62, LAST_DAY_OF_2023)) is None
    assert prolonged_problem("99418", 1, VisitTime("99306", True, 62, FIRST_DAY_OF_2024)) == (
        "62 minutes is short of the 65 minutes 99418 needs with 99306."
    )
