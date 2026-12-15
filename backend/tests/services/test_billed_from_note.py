from app.codes.billing_codes import Code
from app.models import CodeSet
from app.services.billed_from_note import visit_code_source, with_note_visit_code
from app.services.code_sets import received_revision
from app.services.level_changes import change_direction
from app.services.provider_levels import LOWER, RAISE, level_change

STATED = "Assessment and plan as above.\nCPT coded: 99213"
VISIT = Code("99213", "CPT")


def _cpt(code: str) -> Code:
    return Code(code, "CPT")


def _row(revision: int, reason: str, codes: tuple[Code, ...]) -> CodeSet:
    return CodeSet(
        note_id="note-1", kind="billed", revision=revision, codes=[code.as_json() for code in codes], reason=reason
    )


def _rows(*revisions: tuple[str, tuple[Code, ...]]) -> list[CodeSet]:
    return [_row(index, reason, codes) for index, (reason, codes) in enumerate(revisions, start=1)]


def _codes(row: CodeSet) -> tuple[Code, ...]:
    return tuple(Code.from_json(item) for item in row.codes)


def test_the_note_fills_the_visit_code_only_when_the_upload_billed_nothing():
    assert with_note_visit_code((), STATED) == (VISIT,)
    assert with_note_visit_code((_cpt("20610"),), f"CPT 99213\n{STATED}") == (_cpt("20610"),)
    assert with_note_visit_code((Code("I10", "ICD-10"),), STATED) == (Code("I10", "ICD-10"),)
    assert with_note_visit_code((), None) == ()


def test_the_billed_visit_code_is_traced_to_the_revision_that_first_carried_it():
    i10 = Code("I10", "ICD-10")
    assert visit_code_source([]) == "none"
    assert visit_code_source(_rows(("upload", (_cpt("20610"),)))) == "none"
    assert visit_code_source(_rows(("upload", (_cpt("99214"),)))) == "upload"
    assert visit_code_source(_rows(("upload", ()), ("note", (VISIT,)))) == "note"
    assert visit_code_source(_rows(("upload", ()), ("edited", (_cpt("99214"),)))) == "edited"
    assert visit_code_source(_rows(("upload", (_cpt("99214"),)), ("edited", (_cpt("99215"),)))) == "edited"
    assert visit_code_source(_rows(("upload", (_cpt("99214"),)), ("edited", (_cpt("99214"), i10)))) == "upload"
    assert visit_code_source(_rows(("upload", ()), ("note", (VISIT,)), ("edited", (VISIT, i10)))) == "note"


def test_the_billed_set_as_received_holds_bodhas_fill_from_the_note_and_never_a_persons_edit():
    upload_only = _rows(("upload", (_cpt("99214"),)), ("edited", (_cpt("99215"),)))
    filled = _rows(("upload", ()), ("note", (_cpt("99309"),)), ("edited", (_cpt("99308"),)))
    refilled = _rows(("upload", ()), ("note", (_cpt("99309"),)), ("document", ()), ("note", (_cpt("99310"),)))
    withdrawn = _rows(("upload", ()), ("note", (_cpt("99309"),)), ("document", ()))

    assert _codes(received_revision(upload_only)) == (_cpt("99214"),)
    assert _codes(received_revision(filled)) == (_cpt("99309"),)
    assert _codes(received_revision(refilled)) == (_cpt("99310"),)
    assert _codes(received_revision(withdrawn)) == ()


def test_a_level_approved_below_or_above_a_code_read_from_the_note_is_a_lower_or_a_raise():
    lowered = received_revision(_rows(("upload", ()), ("note", (_cpt("99309"),))))
    raised = received_revision(_rows(("upload", ()), ("note", (_cpt("99308"),))))

    lower = level_change(_codes(lowered), (_cpt("99308"),))
    higher = level_change(_codes(raised), (_cpt("99309"),))

    assert (lower, change_direction(lower)) == (("99309", "99308"), LOWER)
    assert (higher, change_direction(higher)) == (("99308", "99309"), RAISE)
    assert level_change(_codes(lowered), (_cpt("99309"),)) is None
