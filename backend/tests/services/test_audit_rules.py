from datetime import date
from decimal import Decimal

import pytest

from app.codes.billing_codes import Code
from app.core.errors import Invalid
from app.models.quality import AuditProject
from app.services.audit_notes import NoteChoice, chosen_visits, why_view
from app.services.audit_projects import billed_in_scope, checked_codes
from app.services.audit_reports import AuditVisit, audit_figures
from app.services.coder_levels import CoderRow, coder_rows, matched_levels

DAY = date(2026, 10, 14)


def _visit(
    note_id: str, *, group: str | None, action: str | None, billed: str | None, after: str | None, **rest
) -> AuditVisit:
    values = {
        "note_id": note_id,
        "service_date": DAY,
        "patient_name": rest.pop("patient", "Marisol Reyes"),
        "birth_date": None,
        "file_name": rest.pop("file_name", f"{note_id}.pdf"),
        "status": rest.pop("status", "ready"),
        "level_group": group,
        "place_code": "11",
        "analysis_id": rest.pop("analysis_id", f"analysis-{note_id}"),
        "billed": billed,
        "action": action,
        "suggested": after,
    }
    return AuditVisit(**values, **rest)


HIGHER = _visit("n1", group="billed_higher", action="lower", billed="99215", after="99214", coder="99214")
CORRECT = _visit("n2", group="level_correct", action="keep", billed="99214", after=None, coder="99213")
LOWER = _visit("n3", group="billed_lower", action="raise", billed="99213", after="99214")
UNREAD = _visit("n4", group=None, action=None, billed=None, after=None, status="queued", analysis_id=None)


def test_bodha_s_level_is_the_suggested_code_the_billed_code_when_kept_and_none_when_it_could_not_confirm():
    unconfirmed = _visit("n5", group=None, action="review", billed="99215", after="99213")

    assert (HIGHER.bodha, CORRECT.bodha, LOWER.bodha, unconfirmed.bodha, UNREAD.bodha) == (
        "99214",
        "99214",
        "99214",
        None,
        None,
    )


def test_the_figures_count_read_notes_by_outcome_and_compare_coder_levels_with_bodha():
    figures = audit_figures([HIGHER, CORRECT, LOWER, UNREAD])

    assert (figures.total, figures.read, figures.unread, figures.failed) == (4, 3, 1, 0)
    assert (figures.level_correct, figures.billed_higher, figures.billed_lower) == (1, 1, 1)
    assert (figures.compared, figures.agreed) == (2, 1)
    assert figures.revert == -HIGHER.difference() > Decimal(0)


def test_a_billed_higher_note_on_a_day_without_a_fee_schedule_is_counted_as_not_priced():
    old = _visit("n6", group="billed_higher", action="lower", billed="99215", after="99214")
    old = AuditVisit(**{**old.__dict__, "service_date": date(2019, 3, 1)})

    figures = audit_figures([old])

    assert (figures.revert, figures.unpriced) == (Decimal(0), 1)


def test_the_notes_table_filters_by_outcome_and_by_the_billed_code():
    visits = [HIGHER, CORRECT, LOWER, UNREAD]

    assert chosen_visits(visits, NoteChoice("billed_higher")) == [HIGHER]
    assert chosen_visits(visits, NoteChoice("all", "99214")) == [CORRECT]
    assert chosen_visits(visits, NoteChoice("all")) == visits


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
    twin = _visit("n7", group="level_correct", action="keep", billed="99214", after=None, patient="Jonah Pike")
    other_twin = _visit("n8", group="level_correct", action="keep", billed="99214", after=None, patient="Pike Jonah")
    rows = [
        CoderRow("N1.PDF", None, None, "99214"),
        CoderRow(None, "Jonah Pike", DAY, "99213"),
        CoderRow("missing.pdf", "Marisol Reyes", date(2026, 10, 15), "99213"),
    ]

    assert matched_levels(rows, [HIGHER, twin, other_twin]) == {"n1": "99214"}
