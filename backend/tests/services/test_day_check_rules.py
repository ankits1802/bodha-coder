from __future__ import annotations

from app.services.day_checks import CLONED_TEXT, HIGH_LEVEL_SHARE, TIME_OVER_DAY, DayNote, day_flags, day_summary
from app.services.shared_passages import NotePassages


def test_flags_follow_the_day_limits():
    assert day_flags(16 * 60, 0.6, 5, 0) == []
    assert day_flags(16 * 60 + 1, 0.61, 5, 1) == [TIME_OVER_DAY, CLONED_TEXT, HIGH_LEVEL_SHARE]
    assert day_flags(0, 1.0, 4, 0) == []


def test_the_high_level_share_counts_the_two_highest_levels_of_each_family():
    notes = [
        DayNote("1", None, "ready", "coder", "99215", 40),
        DayNote("2", None, "ready", "coder", "99205", None),
        DayNote("3", None, "ready", "coder", "99310", 30),
        DayNote("4", None, "ready", "coder", "99213", 20),
        DayNote("5", None, "ready", "coder", "99291", 60),
        DayNote("6", None, "ready", "coder", None, None),
    ]
    summary = day_summary(notes, {})
    assert (summary["visits"], summary["high_level_visits"], summary["high_level_share"]) == (4, 3, 0.75)
    assert (summary["total_minutes"], summary["timed_notes"]) == (150, 4)
    assert summary["flags"] == []


def test_the_day_pairs_notes_that_share_a_copied_passage():
    notes = [DayNote("1", None, "ready", "coder", None, None), DayNote("2", None, "ready", "coder", None, None)]
    passages = {"1": NotePassages(40, {7: 30}), "2": NotePassages(30, {7: 30})}

    summary = day_summary(notes, passages)

    assert (summary["compared"], summary["duplicates"]) == (2, [{"first": "1", "second": "2", "similarity": 0.857}])
    assert summary["flags"] == [CLONED_TEXT]
