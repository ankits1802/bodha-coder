from __future__ import annotations

import pytest
from load_api import Answer, LoadFailed, refuse_remote
from load_probes import Folders, folder_problems, probes, queue_problems
from load_reads import Figures, progress_line
from load_timings import LIST_P95_SECONDS, Timing, percentile, table_lines, timing_view
from load_upload import upload_problem


def answer(body: object, status: int = 200) -> Answer:
    return Answer(status, 0.1, body, str(body))


def test_percentile_takes_the_nearest_rank() -> None:
    samples = [float(second) for second in range(1, 21)]

    assert percentile(samples, 0.95) == 19.0
    assert percentile(samples, 0.5) == 10.0
    assert percentile([0.3], 0.95) == 0.3


def test_percentile_refuses_no_samples() -> None:
    with pytest.raises(ValueError):
        percentile([], 0.95)


def test_a_timing_passes_only_under_its_limit_without_errors() -> None:
    quick = Timing("quick", LIST_P95_SECONDS, [0.2] * 19 + [3.0])
    slow = Timing("slow", LIST_P95_SECONDS, [0.2] * 18 + [1.6, 1.7])
    broken = Timing("broken", LIST_P95_SECONDS, [0.2], ["answered 500"])
    empty = Timing("empty", LIST_P95_SECONDS)

    assert quick.passed and quick.problems() == []
    assert not slow.passed and "not under 1500 ms" in slow.problems()[0]
    assert not broken.passed and broken.problems() == ["broken: answered 500"]
    assert empty.problems() == ["empty: no sample"]


def test_the_table_lists_every_timing_with_its_result() -> None:
    lines = table_lines([Timing("GET /api/notes", 1.5, [0.1, 0.2]), Timing("GET /api/audits/{id}", 2.0, [2.5])])

    assert lines[0].startswith("measured")
    assert lines[1].startswith("GET /api/notes") and lines[1].endswith("pass")
    assert lines[2].endswith("FAIL")
    assert timing_view(Timing("x", 1.5, [0.25]))["p95_ms"] == 250


def test_an_upload_counts_only_when_every_file_is_accepted() -> None:
    whole = answer({"accepted": ["a.pdf", "b.pdf"], "duplicates": [], "same_visits": [], "outside_codes": []})
    part = answer({"accepted": ["a.pdf"], "duplicates": [], "same_visits": ["b.pdf"], "outside_codes": []})

    assert upload_problem(whole, 2) is None
    assert upload_problem(part, 2) == "1 of 2 files accepted (1 same visits)"
    assert "answered 413" in upload_problem(answer({"detail": "too big"}, 413), 2)


def test_folders_must_hold_every_note_in_enough_months() -> None:
    months = [{"id": f"2026-{month:02d}", "total": 2_500} for month in (8, 9, 10, 11)]

    assert folder_problems("month", months, 10_000, 4) == []
    assert folder_problems("month", months[:3], 10_000, 4) == [
        "the month folders hold 7,500 notes, not 10,000",
        "3 month folders, not at least 4",
    ]
    assert folder_problems("week", [{"id": "2026-11-16", "total": 10_000}], 10_000, 4) == []


def test_the_project_queue_must_list_every_note_and_no_failures() -> None:
    assert queue_problems(answer({"all_total": 10_000, "failed": 0}), 10_000) == []
    assert queue_problems(answer({"all_total": 9_990, "failed": 10}), 10_000) == [
        "the project queue lists 9,990 notes, not 10,000",
        "the project queue shows 10 failed reads",
    ]


def test_the_probes_cover_lists_folders_and_the_project() -> None:
    names = [probe.name for probe in probes("p1", 10_000, Folders("2026-11", "2026-11-16"))]

    assert "GET /api/notes/batches" in names
    assert "GET /api/notes/folders by=month" in names
    assert "GET /api/notes/folders by=week" in names
    assert "GET /api/audits/{id}/review" in names
    assert "GET /api/audits/{id}/notes/folders by=week" in names
    assert "GET /api/notes folder=<week>" in names
    assert "GET /api/notes offset=5000" in names


def test_reading_is_done_only_when_nothing_waits() -> None:
    assert Figures(10_000, 10_000, 0, 0).done(10_000)
    assert not Figures(10_000, 9_000, 0, 1_000).done(10_000)
    assert not Figures(9_000, 9_000, 0, 0).done(10_000)
    assert "about 10 min left" in progress_line(Figures(10_000, 5_000, 0, 5_000), 10_000, 600.0)


def test_the_load_refuses_any_host_but_this_machine() -> None:
    refuse_remote("http://127.0.0.1:8000")
    with pytest.raises(LoadFailed):
        refuse_remote("https://bodhaai.co")
