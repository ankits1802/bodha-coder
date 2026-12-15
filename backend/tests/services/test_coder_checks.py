from app.ai.contracts import AddOnSuggestion, CodeReview, CodeVerdict, EmReview
from app.codes.billing_codes import parse_code_list
from app.services.code_additions import care_planning_time_finding
from app.services.stated_codes import stated_code_finding

NOTE = (
    "Subsequent nursing facility visit. Assessment and plan as above.\n"
    "Level of service: CPT 99310, high complexity.\n"
    "Facility address: 1 Main Street, Springfield."
)


def _billed(text: str):
    return parse_code_list(text).codes


def test_a_visit_code_written_in_the_note_that_differs_from_the_claim_is_flagged_for_the_coder():
    found = stated_code_finding(NOTE, _billed("99309, I10"))
    assert found is not None
    assert (found.kind, found.key, found.action, found.default_choice) == ("code_review", "note_code", "review", "keep")
    assert found.title == "Note documents 99310; claim bills 99309"
    assert found.reasoning == "The note documents 99310; the claim bills 99309. Clarify which code the visit was."
    assert found.evidence == ("Level of service: CPT 99310",)
    assert (found.code_before, found.code_after) == (None, None)


def test_a_note_that_states_the_billed_code_or_no_visit_code_raises_nothing():
    assert stated_code_finding(NOTE, _billed("99310, I10")) is None
    assert stated_code_finding("Plan: continue lisinopril.", _billed("99309")) is None
    assert stated_code_finding(NOTE, _billed("I10")) is None
    assert stated_code_finding("Springfield, WA 99205. Plan as above.", _billed("99309")) is None


def test_a_number_the_note_does_not_state_as_its_visit_code_never_contradicts_the_claim():
    body = "Subsequent nursing facility visit. Assessment and plan as above."
    for line in (
        "Next visit 99310",
        "Seen at visit 99310 last week",
        "Visit No: 99310",
        "Code status: Full code Bed: 99310",
        "Billing address: PO Box 99310",
        "Billing: [ ] 99310",
        "Fax: (509) 555-1212\n99310",
    ):
        assert stated_code_finding(f"{body}\n{line}", _billed("99309, I10")) is None
    assert stated_code_finding(f"{body}\nBilling: 99310", _billed("99309, I10")) is not None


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
