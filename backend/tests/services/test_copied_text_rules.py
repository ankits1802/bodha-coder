from datetime import date

from app.core.passages import ASSESSMENT_PLAN, EXAM, HPI, TIME
from app.services.copied_text import (
    CARRIED_FORWARD,
    SAME_PASSAGE,
    TIME_STATEMENT,
    Member,
    OwnPassage,
    Signal,
    Visit,
    note_signals,
)
from app.services.copied_text_report import Pattern, PatternRow, month_patterns
from app.services.copied_text_window import copied_text_days
from app.services.repeat_visit_settings import DEFAULT_REPEAT_SETTINGS, RepeatSettings, RepeatWindow

TODAY = date(2026, 11, 28)
OWN = Visit(5, "p1", 14, TODAY)
SIXTY = 60


def _members(cluster: int, section: str, visits: list[Visit]) -> list[Member]:
    return [Member(cluster, section, visit) for visit in visits]


SPREAD = [
    Visit(1, "p1", 11, date(2026, 9, 1)),
    Visit(2, "p1", 12, date(2026, 10, 3)),
    Visit(3, "p2", 13, date(2026, 11, 2)),
    Visit(4, "p1", 13, date(2026, 11, 3)),
    OWN,
]


def test_three_patients_of_one_provider_within_sixty_days_make_a_high_risk_in_the_assessment():
    passage = OwnPassage(7, ASSESSMENT_PLAN, 100, 260)

    found = note_signals(OWN, [passage], _members(7, ASSESSMENT_PLAN, SPREAD), [OWN], window_days=SIXTY)

    assert found == [Signal(SAME_PASSAGE, passage, 3, 3, 2, date(2026, 10, 3), "High")]


def test_the_same_spread_in_the_exam_is_a_medium_risk():
    passage = OwnPassage(7, EXAM, 100, 260)

    found = note_signals(OWN, [passage], _members(7, EXAM, SPREAD), [OWN], window_days=SIXTY)

    assert [(signal.kind, signal.severity) for signal in found] == [(SAME_PASSAGE, "Medium")]


def test_two_patients_are_not_a_pattern():
    passage = OwnPassage(7, ASSESSMENT_PLAN, 100, 260)
    two = [SPREAD[1], OWN]

    assert note_signals(OWN, [passage], _members(7, ASSESSMENT_PLAN, two), [OWN], window_days=SIXTY) == []


HISTORY = [
    Visit(12, "p1", 21, date(2026, 11, 26)),
    Visit(11, "p2", 21, date(2026, 10, 29)),
    Visit(10, "p1", 21, date(2026, 10, 1)),
    Visit(9, "p1", 21, date(2026, 9, 3)),
]


def test_a_history_carried_forward_unchanged_for_three_visits_is_a_high_risk():
    passage = OwnPassage(8, HPI, 0, 180)

    found = note_signals(HISTORY[0], [passage], _members(8, HPI, HISTORY[:3]), HISTORY, window_days=SIXTY)

    assert found == [Signal(CARRIED_FORWARD, passage, 3, 1, 0, date(2026, 10, 1), "High")]


def test_a_visit_without_the_passage_ends_the_run():
    passage = OwnPassage(8, HPI, 0, 180)

    assert (
        note_signals(HISTORY[0], [passage], _members(8, HPI, [HISTORY[0], HISTORY[2]]), HISTORY, window_days=SIXTY)
        == []
    )


def test_an_exam_carried_forward_is_not_a_carry_forward_risk():
    passage = OwnPassage(8, EXAM, 0, 180)

    assert note_signals(HISTORY[0], [passage], _members(8, EXAM, HISTORY[:3]), HISTORY, window_days=SIXTY) == []


def test_the_same_time_statement_for_three_patients_is_a_medium_risk_once():
    first, second = OwnPassage(9, TIME, 300, 360), OwnPassage(9, TIME, 400, 460)

    found = note_signals(OWN, [first, second], _members(9, TIME, SPREAD), [OWN], window_days=SIXTY)

    assert found == [Signal(TIME_STATEMENT, first, 3, 3, 2, date(2026, 10, 3), "Medium")]


def _row(cluster: int, note: str, patient: int | None, day: date, section: str = ASSESSMENT_PLAN) -> PatternRow:
    return PatternRow(cluster, "p1", note, patient, day, section)


def test_a_month_lists_passages_used_for_three_patients_or_three_visits_of_one_patient():
    rows = [
        _row(1, "n1", 1, date(2026, 10, 10)),
        _row(1, "n2", 2, date(2026, 10, 20)),
        _row(1, "n3", 3, date(2026, 11, 5)),
        _row(1, "n3", 3, date(2026, 11, 5)),
        PatternRow(1, "p2", "n4", 4, date(2026, 11, 6), ASSESSMENT_PLAN),
        _row(2, "n5", 5, date(2026, 10, 1), HPI),
        _row(2, "n6", 5, date(2026, 10, 15), HPI),
        _row(2, "n7", 5, date(2026, 11, 2), HPI),
        _row(3, "n8", 1, date(2026, 10, 2)),
        _row(3, "n9", 2, date(2026, 10, 3)),
        _row(3, "n10", 3, date(2026, 10, 4)),
        _row(4, "n11", 6, date(2026, 11, 7)),
        _row(4, "n12", 7, date(2026, 11, 8)),
    ]

    found = month_patterns(rows, date(2026, 11, 1), date(2026, 12, 1))

    assert found == [
        Pattern("p1", 2, HPI, 3, 1, date(2026, 10, 1), date(2026, 11, 2), frozenset({"n7"})),
        Pattern("p1", 1, ASSESSMENT_PLAN, 3, 3, date(2026, 10, 10), date(2026, 11, 5), frozenset({"n3"})),
    ]


def _settings(*days: int) -> RepeatSettings:
    windows = tuple(RepeatWindow(days=day, visits=3) for day in days)
    return RepeatSettings(windows, (), include_facility_rounds=False)


def test_the_copied_text_window_is_the_longest_repeat_window_kept_between_60_and_180_days():
    assert copied_text_days(DEFAULT_REPEAT_SETTINGS) == 90
    assert copied_text_days(_settings()) == 60
    assert copied_text_days(_settings(7, 30)) == 60
    assert copied_text_days(_settings(7, 120)) == 120
    assert copied_text_days(_settings(30, 365)) == 180


def test_a_ninety_day_window_reaches_a_patient_seen_before_the_sixty_days():
    passage = OwnPassage(7, ASSESSMENT_PLAN, 100, 260)
    members = _members(7, ASSESSMENT_PLAN, SPREAD)

    sixty = note_signals(OWN, [passage], members, [OWN], window_days=SIXTY)
    ninety = note_signals(OWN, [passage], members, [OWN], window_days=90)

    assert sixty == [Signal(SAME_PASSAGE, passage, 3, 3, 2, date(2026, 10, 3), "High")]
    assert ninety == [Signal(SAME_PASSAGE, passage, 4, 4, 3, date(2026, 9, 1), "High")]


def test_a_window_counts_the_visit_on_its_first_day_and_not_the_day_before():
    passage = OwnPassage(7, ASSESSMENT_PLAN, 100, 260)
    edge = [Visit(1, "p1", 11, date(2026, 8, 30)), Visit(2, "p1", 12, date(2026, 10, 3)), OWN]
    before = [Visit(1, "p1", 11, date(2026, 8, 29)), Visit(2, "p1", 12, date(2026, 10, 3)), OWN]

    counted = note_signals(OWN, [passage], _members(7, ASSESSMENT_PLAN, edge), [OWN], window_days=90)

    assert [(signal.patients, signal.since) for signal in counted] == [(3, date(2026, 8, 30))]
    assert note_signals(OWN, [passage], _members(7, ASSESSMENT_PLAN, before), [OWN], window_days=90) == []
