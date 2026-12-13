from datetime import date

import pytest

from app.codes.em import (
    VISIT_RULES_FROM,
    VISIT_RULES_GAP,
    VisitRulesUnavailable,
    require_visit_rules,
    visit_rules_gap,
)
from app.codes.service_dates import first_readable_date, service_date_gap


def test_visit_levels_are_read_from_1_jan_2023_when_the_newer_e_m_rules_began_for_every_setting():
    assert date(2023, 1, 1) == VISIT_RULES_FROM
    assert visit_rules_gap(date(2022, 12, 31)) == "Visit levels before 1 Jan 2023 follow the older E/M rules"
    assert visit_rules_gap(date(2023, 1, 1)) is None
    require_visit_rules(date(2023, 1, 1))
    with pytest.raises(VisitRulesUnavailable, match=r"^Visit levels before 1 Jan 2023 follow the older E/M rules$"):
        require_visit_rules(date(2022, 11, 15))


def test_the_visit_rules_gap_is_named_before_the_code_set_gap_and_the_earliest_date_is_1_jan_2023():
    assert service_date_gap(date(2022, 3, 14)) == VISIT_RULES_GAP
    assert service_date_gap(date(2022, 11, 15)) == VISIT_RULES_GAP
    assert service_date_gap(date(2023, 6, 1)) is None
    assert service_date_gap(date(2027, 10, 1)) == "No code set for dates of service after 30 Sep 2027"
    assert first_readable_date() == date(2023, 1, 1)
