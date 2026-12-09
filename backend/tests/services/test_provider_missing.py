from app.services.provider_missing import (
    DIAGNOSIS,
    MEDICAL_NECESSITY,
    OTHER,
    VISIT_LEVEL,
    MissingItem,
    MissingKind,
    by_kind,
    level_items,
    question_item,
    question_kind,
    summed_kinds,
)

MEAT_QUESTION = {
    "key": "cdiq-1",
    "text": "The plan for hypertension states continue current medications. Please clarify which medications were "
    "managed at this visit and the decision made about each.",
}
TYPE_QUESTION = {"key": "cdiq-2", "text": "Diabetes mellitus is documented. Please clarify the type of diabetes."}
STATUS_QUESTION = {"key": "cdiq-3", "text": "COPD is documented. Please clarify the status of the COPD."}
OTHER_QUESTION = {"key": "written:abc", "text": "Who was present at the visit?"}


def _row(element: str, met: bool | None) -> dict:
    return {"element": element, "needed": "High", "shown": "Moderate", "met": met, "quotes": []}


def test_a_question_is_sorted_by_its_key_before_its_words():
    assert question_kind({"key": "level:data", "text": "Please document the type of results reviewed."}) == VISIT_LEVEL
    assert question_kind({"key": "level_support", "text": "Is there anything the note does not yet say?"}) == (
        VISIT_LEVEL
    )
    assert question_kind({"key": "dx:N18.30", "text": "What is the plan for the kidney disease?"}) == DIAGNOSIS


def test_a_model_or_written_question_is_sorted_by_what_its_last_sentence_asks():
    assert question_kind(MEAT_QUESTION) == MEDICAL_NECESSITY
    assert question_kind(TYPE_QUESTION) == DIAGNOSIS
    assert question_kind(STATUS_QUESTION) == DIAGNOSIS
    assert question_kind(OTHER_QUESTION) == OTHER
    assert question_kind({"key": "cdiq-4", "text": "The plan names metformin. Please clarify the type."}) == DIAGNOSIS


def test_a_level_question_names_its_element_and_the_support_question_names_none():
    assert question_item({"key": "level:risk", "text": "x"}) == MissingItem(VISIT_LEVEL, "risk")
    assert question_item({"key": "level_support", "text": "x"}) == MissingItem(VISIT_LEVEL, None)
    assert question_item(TYPE_QUESTION) == MissingItem(DIAGNOSIS, None)


def test_a_lower_level_lists_the_decision_making_elements_short_of_the_billed_level_and_never_time():
    rows = [_row("problems", True), _row("data", False), _row("risk", False), _row("time", False)]
    assert level_items("lower", rows) == [MissingItem(VISIT_LEVEL, "data"), MissingItem(VISIT_LEVEL, "risk")]
    assert level_items(None, rows) == [MissingItem(VISIT_LEVEL, "data"), MissingItem(VISIT_LEVEL, "risk")]


def test_a_lower_level_without_short_rows_still_asks_about_the_visit_level_and_a_higher_one_asks_nothing():
    assert level_items("lower", [_row("problems", True), _row("time", None)]) == [MissingItem(VISIT_LEVEL)]
    assert level_items("lower", []) == [MissingItem(VISIT_LEVEL)]
    assert level_items("raise", [_row("data", False)]) == []


def test_items_group_by_kind_in_a_fixed_order_with_each_element_once():
    items = [
        MissingItem(DIAGNOSIS),
        MissingItem(VISIT_LEVEL, "risk"),
        MissingItem(MEDICAL_NECESSITY),
        MissingItem(VISIT_LEVEL, "data"),
        MissingItem(VISIT_LEVEL, "risk"),
        MissingItem(DIAGNOSIS),
    ]
    assert by_kind(items) == [
        MissingKind(VISIT_LEVEL, 2, ("data", "risk")),
        MissingKind(MEDICAL_NECESSITY, 1, ()),
        MissingKind(DIAGNOSIS, 2, ()),
    ]
    assert by_kind([MissingItem(VISIT_LEVEL), MissingItem(OTHER)]) == [
        MissingKind(VISIT_LEVEL, 1, ()),
        MissingKind(OTHER, 1, ()),
    ]
    assert by_kind([]) == []


def test_the_kinds_of_several_notes_add_up():
    first = [MissingKind(VISIT_LEVEL, 2, ("data", "risk")), MissingKind(DIAGNOSIS, 1, ())]
    second = [MissingKind(VISIT_LEVEL, 1, ("problems",)), MissingKind(OTHER, 2, ())]
    assert summed_kinds([first, second, []]) == [
        MissingKind(VISIT_LEVEL, 3, ("problems", "data", "risk")),
        MissingKind(DIAGNOSIS, 1, ()),
        MissingKind(OTHER, 2, ()),
    ]
