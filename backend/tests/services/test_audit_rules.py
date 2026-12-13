from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from app.codes.billing_codes import Code
from app.core.errors import Invalid
from app.models.quality import AuditProject
from app.services.audit_notes import report_cell, why_view
from app.services.audit_projects import billed_in_scope, checked_codes
from app.services.audit_reports import audit_figures, project_state
from app.services.audit_rows import AuditVisit, VisitGroup
from app.services.coder_levels import CoderRow, coder_rows, matched_levels
from app.services.estimates import claim_estimate

DAY = date(2026, 10, 14)
LATER = date(2026, 10, 15)


def _visit(note_id: str, *, billed: str | None, bodha: str | None, **rest) -> AuditVisit:
    return AuditVisit(
        note_id=note_id,
        service_date=DAY,
        patient_name=rest.pop("patient", "Marisol Reyes"),
        birth_date=None,
        file_name=rest.pop("file_name", f"{note_id}.pdf"),
        status="ready",
        level_group="level_correct",
        place_code="11",
        analysis_id=f"analysis-{note_id}",
        billed=billed,
        bodha=bodha,
        coder=None,
        read=True,
    )


def _group(level_group: str | None, billed: str | None, bodha: str | None, **rest) -> VisitGroup:
    return VisitGroup(
        project_id="p1",
        status=rest.pop("status", "ready"),
        read=rest.pop("read", True),
        level_group=level_group,
        billed=billed,
        bodha=bodha,
        coder=rest.pop("coder", None),
        place_code="11",
        priced_on=rest.pop("priced_on", date(DAY.year, 1, 1)),
        visits=rest.pop("visits", 1),
    )


def _medicare(code: str, day: date = DAY) -> Decimal:
    estimate = claim_estimate((Code(code, "CPT"),), "11", day)
    assert estimate is not None
    return estimate.total


HIGHER = _group("billed_higher", "99215", "99214", coder="99214", visits=2)
CORRECT = _group("level_correct", "99214", "99214", coder="99213")
LOWER = _group("billed_lower", "99213", "99214")
UNREAD = _group(None, "99215", None, status="queued", read=False, visits=3)
FAILED = _group(None, "99214", None, status="failed", read=False)


def test_the_figures_count_read_notes_by_outcome_and_compare_coder_levels_with_bodha():
    figures = audit_figures([HIGHER, CORRECT, LOWER, UNREAD, FAILED])

    assert (figures.total, figures.read, figures.unread, figures.failed) == (8, 4, 3, 1)
    assert (figures.level_correct, figures.billed_higher, figures.billed_lower) == (1, 2, 1)
    assert (figures.compared, figures.agreed) == (3, 2)
    assert figures.revert == 2 * (_medicare("99215") - _medicare("99214")) > Decimal(0)


def test_a_billed_higher_note_on_a_day_without_a_fee_schedule_is_counted_as_not_priced():
    figures = audit_figures([_group("billed_higher", "99215", "99214", priced_on=date(2019, 1, 1), visits=2)])

    assert (figures.revert, figures.unpriced) == (Decimal(0), 2)


def test_a_2025_note_billed_higher_is_priced_from_the_2025_schedule():
    figures = audit_figures([_group("billed_higher", "99215", "99214", priced_on=date(2025, 1, 1))])

    assert figures.revert == _medicare("99215", date(2025, 1, 1)) - _medicare("99214", date(2025, 1, 1))
    assert (figures.unpriced, _medicare("99214", date(2025, 6, 1))) == (0, Decimal("125.18"))


def test_2024_notes_billed_higher_are_priced_with_the_conversion_factor_of_their_side_of_9_march():
    early = _group("billed_higher", "99215", "99214", priced_on=date(2024, 1, 1))
    late = _group("billed_higher", "99215", "99214", priced_on=date(2024, 3, 9))

    figures = audit_figures([early, late])

    assert (early.difference(), late.difference()) == (Decimal("-51.40"), Decimal("-52.26"))
    assert (figures.revert, figures.unpriced) == (Decimal("103.66"), 0)


def test_a_project_is_ready_only_once_every_note_is_read_and_none_failed():
    project = AuditProject(status="open")

    assert project_state(project, audit_figures([HIGHER, UNREAD])) == "reading"
    assert project_state(project, audit_figures([HIGHER, FAILED])) == "incomplete"
    assert project_state(project, audit_figures([HIGHER])) == "ready"
    assert project_state(project, audit_figures([])) == "empty"


@pytest.mark.parametrize(
    ("value", "cell"),
    [(Decimal("-12.50"), Decimal("-12.50")), (3, 3), ("-12.50", "'-12.50"), ("=SUM(A1)", "'=SUM(A1)")]
    + [(None, ""), ("99214", "99214")],
)
def test_report_cells_keep_numbers_as_numbers_and_guard_every_text(value, cell):
    assert report_cell(value) == cell


def test_the_why_keeps_only_the_four_known_elements_and_well_formed_values():
    detail = {
        "mdm_level": "Moderate",
        "basis": "MDM",
        "time_minutes": True,
        "levels": [
            {"element": "problems", "needed": "High", "shown": "Moderate", "met": False},
            {"element": "time", "needed": 40, "shown": 25, "met": "no"},
            {"element": "mood", "needed": "High"},
            "junk",
        ],
    }

    why = why_view("Billed 99215; the note supports 99214.", detail)

    assert (why["mdm_level"], why["basis"], why["time_minutes"]) == ("Moderate", "MDM", None)
    assert why["levels"] == [
        {"element": "problems", "needed": "High", "shown": "Moderate", "met": False},
        {"element": "time", "needed": 40, "shown": 25, "met": None},
    ]


def test_a_project_s_codes_are_cpt_codes_once_each_and_every_visit_is_none():
    assert checked_codes(None) is None
    assert checked_codes(["99310", " 99310", "99309"]) == ["99310", "99309"]
    for refused in (["I10"], [], ["99310", "nonsense!"]):
        with pytest.raises(Invalid):
            checked_codes(refused)


def test_a_file_is_in_scope_when_any_billed_code_is_one_the_project_reads():
    project = AuditProject(billed_codes=["99310"])

    assert billed_in_scope(project, (Code("99310", "CPT"), Code("I10", "ICD-10")))
    assert not billed_in_scope(project, (Code("99309", "CPT"),))
    assert not billed_in_scope(project, ())
    assert billed_in_scope(AuditProject(billed_codes=None), ())


def test_a_coder_file_is_read_by_its_column_names_and_keeps_only_visit_codes():
    content = (
        "\ufeffFile Name,Patient Name,DOS,Coder Level\n"
        "a.pdf,,,99214\n"
        ",Jonah Pike,2026-10-14,99213\n"
        ",Oda Vale,14 Oct 2026,I10\n"
    )

    rows = coder_rows(content.encode())

    assert rows == [
        CoderRow("a.pdf", None, None, "99214"),
        CoderRow(None, "Jonah Pike", DAY, "99213"),
        CoderRow(None, "Oda Vale", DAY, None),
    ]


@pytest.mark.parametrize("content", ["Patient,Code\nJonah Pike,99213\n", "File name,Date\na.pdf,2025-10-14\n"])
def test_a_coder_file_without_a_way_to_match_or_a_code_is_refused(content):
    with pytest.raises(Invalid):
        coder_rows(content.encode())


def test_coder_levels_match_one_note_by_file_name_or_by_patient_and_day_and_never_guess_between_two():
    named = _visit("n1", billed="99215", bodha="99214")
    twin = _visit("n7", billed="99214", bodha="99214", patient="Jonah Pike")
    other_twin = _visit("n8", billed="99214", bodha="99214", patient="Pike Jonah")
    rows = [
        CoderRow("N1.PDF", None, None, "99214"),
        CoderRow(None, "Jonah Pike", DAY, "99213"),
        CoderRow("missing.pdf", "Marisol Reyes", date(2026, 10, 15), "99213"),
    ]

    assert matched_levels(rows, [named, twin, other_twin]) == {"n1": "99214"}


@pytest.mark.parametrize(
    "content",
    [b"File name,Code\na.pdf,99214\x00\n", b'File name,Code\n"' + b"a" * 200_000 + b'",99214\n'],
)
def test_a_coder_file_with_a_nul_byte_or_an_oversized_field_is_refused_as_not_a_csv(content):
    with pytest.raises(Invalid, match="cannot be read as CSV"):
        coder_rows(content)


def test_coder_levels_match_by_patient_only_among_the_notes_of_that_day():
    same_day = _visit("n9", billed="99214", bodha="99214", patient="Jonah Pike")
    other_day = replace(_visit("n10", billed="99214", bodha="99214", patient="Jonah Pike"), service_date=LATER)

    assert matched_levels([CoderRow(None, "Pike, Jonah", DAY, "99213")], [same_day, other_day]) == {"n9": "99213"}
    assert matched_levels([CoderRow(None, "Jonah Pike", LATER, "99215")], [same_day, other_day]) == {"n10": "99215"}
