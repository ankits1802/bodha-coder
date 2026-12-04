from __future__ import annotations

from datetime import date

from app.codes.em_benchmarks import default_em_benchmarks
from app.services.day_checks import (
    ADMISSION_SAME_DAY,
    CLONED_TEXT,
    HIGH_LEVEL_SHARE,
    TIME_OVER_DAY,
    VISIT_SAME_DAY,
    DayNote,
    day_flags,
    day_summary,
    jaccard,
    near_duplicates,
    note_body,
    shingles,
)
from app.services.day_rules import DayVisit, benchmark_shares, repeat_visits


def test_shingles_are_five_character_windows():
    assert shingles("abcdefg") == frozenset({"abcde", "bcdef", "cdefg"})
    assert shingles("abcd") == frozenset()


def test_jaccard_is_shared_over_combined_shingles():
    assert jaccard(shingles("abcdefg"), shingles("abcdefh")) == 2 / 4
    assert jaccard(frozenset(), frozenset()) == 0.0


def test_the_first_and_last_three_lines_are_left_out_and_spacing_is_ignored():
    text = "Header one\nHeader two\n\nHeader three\nBody   Line\n  second line \nFooter one\nFooter two\nFooter three"
    assert note_body(text) == "body line second line"
    assert note_body("one\ntwo\nthree\nfour\nfive\nsix") == ""


def test_notes_that_differ_only_in_header_and_footer_are_near_duplicates():
    body = "Assessment: stable chronic kidney disease.\nPlan: repeat the panel in three months."
    first = f"Clinic\nPatient Ana\nDate 1\n{body}\nSigned\nClinic\nPage 1"
    second = f"Clinic\nPatient Ben\nDate 2\n{body}\nSigned by another\nClinic two\nPage 9"
    other = "Clinic\nPatient Cy\nDate 3\nKnee pain after a fall.\nIce and rest.\nSigned\nClinic\nPage 1"
    compared, pairs = near_duplicates({"a": first, "b": second, "c": other, "d": "too short"})
    assert compared == 3
    assert pairs == [{"first": "a", "second": "b", "similarity": 1.0}]


def _family(flagged: bool) -> dict:
    return {"family": "nursing_subsequent", "flagged": flagged}


def test_flags_follow_the_day_limits():
    assert day_flags(16 * 60, 0, [_family(False)], []) == []
    assert day_flags(16 * 60 + 1, 1, [_family(True)], []) == [TIME_OVER_DAY, CLONED_TEXT, HIGH_LEVEL_SHARE]
    repeats = [{"rule": VISIT_SAME_DAY}, {"rule": ADMISSION_SAME_DAY}]
    assert day_flags(0, 0, [], repeats) == [ADMISSION_SAME_DAY, VISIT_SAME_DAY]


def test_the_high_level_share_is_counted_per_family_against_its_benchmark():
    notes = [
        DayNote("1", None, "ready", "coder", "99215", 40),
        DayNote("2", None, "ready", "coder", "99205", None),
        DayNote("3", None, "ready", "coder", "99310", 30),
        DayNote("4", None, "ready", "coder", "99213", 20),
        DayNote("5", None, "ready", "coder", "99291", 60),
        DayNote("6", None, "ready", "coder", None, None),
    ]
    summary = day_summary(notes, {})
    assert summary["visits"] == 4
    assert [
        (row["family"], row["visits"], row["high_level_visits"], row["share"]) for row in summary["level_families"]
    ] == [
        ("office_new", 1, 1, 1.0),
        ("office_established", 2, 1, 0.5),
        ("nursing_subsequent", 1, 1, 1.0),
    ]
    assert all(row["benchmark"] is None and not row["flagged"] for row in summary["level_families"])
    assert (summary["total_minutes"], summary["timed_notes"]) == (150, 4)
    assert summary["flags"] == []


def _nursing_day(top: int, total: int) -> list[DayNote]:
    codes = ["99310"] * top + ["99308"] * (total - top)
    return [DayNote(str(index), None, "ready", "coder", code, None) for index, code in enumerate(codes)]


def test_a_family_above_its_cms_share_by_more_than_15_points_flags_the_day():
    benchmarks = default_em_benchmarks()
    national = benchmark_shares(benchmarks, "Unlisted specialty")
    geriatrics = benchmark_shares(benchmarks, "Geriatrics")
    flagged = day_summary(_nursing_day(4, 5), {}, shares=national)
    assert flagged["level_families"][0]["benchmark"] == 0.5895
    assert flagged["flags"] == [HIGH_LEVEL_SHARE]
    assert day_summary(_nursing_day(3, 5), {}, shares=national)["flags"] == []
    assert day_summary(_nursing_day(4, 5), {}, shares=geriatrics)["level_families"][0]["benchmark"] == 0.6681
    assert day_summary(_nursing_day(4, 5), {}, shares=geriatrics)["flags"] == []
    assert day_summary(_nursing_day(4, 4), {}, shares=national)["flags"] == []


def _visit(note_id: str, code: str, place: str, patient: str = "Ana Diaz") -> DayVisit:
    return DayVisit(note_id, code, place, "p1", patient, None)


def test_two_visits_for_one_patient_on_one_day_are_listed():
    day = date(2026, 11, 25)
    admission = [_visit("a", "99305", "31"), _visit("b", "99214", "11"), _visit("c", "99214", "11", "Ben Cole")]
    assert repeat_visits(admission, day) == [{"first": "a", "second": "b", "rule": ADMISSION_SAME_DAY}]
    twice = [_visit("a", "99309", "32"), _visit("b", "99308", "32")]
    assert repeat_visits(twice, day) == [{"first": "a", "second": "b", "rule": VISIT_SAME_DAY}]
    discharge = [_visit("a", "99238", "21"), _visit("b", "99306", "31")]
    assert repeat_visits(discharge, day) == []
