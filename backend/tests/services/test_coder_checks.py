from app.ai.contracts import AddOnSuggestion, CodeReview, CodeVerdict, EmReview
from app.codes.billing_codes import parse_code_list
from app.codes.note_codes import WrittenCode
from app.services.code_additions import care_planning_time_finding
from app.services.stated_codes import stated_code_finding

STATED = (WrittenCode("99310", (), "Level of service: CPT 99310"),)


def _billed(text: str):
    return parse_code_list(text).codes


def test_a_visit_code_written_in_the_note_that_differs_from_the_claim_is_flagged_for_the_coder():
    found = stated_code_finding(STATED, _billed("99309, I10"))
    assert found is not None
    assert (found.kind, found.key, found.action, found.default_choice) == ("code_review", "note_code", "review", "keep")
    assert found.title == "Note documents 99310; claim bills 99309"
    assert found.reasoning == "The note documents 99310; the claim bills 99309. Clarify which code the visit was."
    assert found.evidence == ("Level of service: CPT 99310",)
    assert (found.code_before, found.code_after) == (None, None)
    assert found.detail == {"stated": ["99310"], "billed": "99309", "why": None}


def test_a_note_that_states_the_billed_code_or_no_visit_code_raises_nothing():
    assert stated_code_finding(STATED, _billed("99310, I10")) is None
    assert stated_code_finding((), _billed("99309")) is None
    assert stated_code_finding(STATED, _billed("I10")) is None


def test_a_procedure_code_the_note_states_never_contradicts_the_billed_visit_code():
    assert stated_code_finding((WrittenCode("93000", (), "EKG 93000"),), _billed("99309, I10")) is None


def test_two_visit_codes_the_note_states_are_both_named_with_each_quote_once():
    stated = (
        WrittenCode("99310", (), "Level of service: 99310"),
        WrittenCode("99308", (), "CPT coded - 99308"),
        WrittenCode("99310", (), "Level of service: 99310"),
    )
    found = stated_code_finding(stated, _billed("99309"))
    assert found is not None
    assert found.title == "Note documents 99310, 99308; claim bills 99309"
    assert found.evidence == ("Level of service: 99310", "CPT coded - 99308")


def _planning(units: dict[str, int]) -> EmReview:
    return EmReview(
        code="99309", add_on_codes=[AddOnSuggestion(code=code, units=count) for code, count in units.items()]
    )


def test_99498_without_the_further_care_planning_time_is_lacking_time():
    found = care_planning_time_finding(_planning({"99497": 1}), _billed("99309-25, 99497, 99498"), None)
    assert found is not None
    assert (found.key, found.action, found.title, found.code_before, found.default_choice) == (
        "acp_time:99498",
        "remove",
        "Lacking time for 99498",
        "99498",
        "keep",
    )
    assert found.reasoning.startswith("The reading counts 0 of the 1 billed units of 99498")


def test_99498_is_left_alone_with_its_time_without_a_care_planning_reading_or_when_the_review_judged_it():
    billed = _billed("99309-25, 99497, 99498")
    assert care_planning_time_finding(_planning({"99497": 1, "99498": 1}), billed, None) is None
    assert care_planning_time_finding(_planning({}), billed, None) is None
    assert care_planning_time_finding(_planning({"99497": 1}), _billed("99309-25, 99497"), None) is None
    removed = CodeReview(items=[CodeVerdict(code="99498", verdict="remove", reason="No time beyond 30 minutes.")])
    assert care_planning_time_finding(_planning({"99497": 1}), billed, removed) is None
