from datetime import date

import pytest

from app.core.errors import Invalid
from app.services.visit_folders import folder_range, folder_view


def test_a_month_folder_runs_from_its_first_day_to_its_last_inclusive():
    assert folder_view(date(2026, 11, 1), "month") == {"id": "2026-11", "start": "2026-11-01", "end": "2026-11-30"}
    assert folder_view(date(2026, 2, 1), "month")["end"] == "2026-02-28"
    assert folder_view(date(2028, 2, 1), "month")["end"] == "2028-02-29"
    assert folder_view(date(2026, 12, 1), "month") == {"id": "2026-12", "start": "2026-12-01", "end": "2026-12-31"}


def test_a_week_folder_is_named_for_its_monday_and_ends_on_its_sunday():
    assert folder_view(date(2026, 11, 16), "week") == {"id": "2026-11-16", "start": "2026-11-16", "end": "2026-11-22"}
    assert folder_view(date(2025, 12, 29), "week") == {"id": "2025-12-29", "start": "2025-12-29", "end": "2026-01-04"}


def test_a_folder_id_is_a_month_or_the_monday_of_a_week_and_ends_before_the_next_one_starts():
    assert folder_range("2026-11") == (date(2026, 11, 1), date(2026, 12, 1))
    assert folder_range("2026-12") == (date(2026, 12, 1), date(2027, 1, 1))
    assert folder_range("2026-11-16") == (date(2026, 11, 16), date(2026, 11, 23))
    assert folder_range("2025-12-29") == (date(2025, 12, 29), date(2026, 1, 5))


@pytest.mark.parametrize("folder", ["2026-13", "2026-11-17", "2026-11-31", "2026-1", "Nov 2026", "2026-W47", ""])
def test_anything_else_is_refused(folder):
    with pytest.raises(Invalid):
        folder_range(folder)
