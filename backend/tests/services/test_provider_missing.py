import pytest

from app.services.fix_items import FINDING, FIX_ORDER, MISSING, NECESSITY, QUESTIONS, SPECIFICITY, FixListing
from app.services.provider_missing import (
    DIAGNOSIS,
    MEDICAL_NECESSITY,
    MISSING_ELEMENT,
    MISSING_KINDS,
    OTHER,
    REVIEW_FINDING,
    VISIT_LEVEL,
    MissingItem,
    MissingKind,
    ProviderFix,
    by_kind,
    level_items,
    ordered_questions,
    question_fix,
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
OFFICE_LOWER = ("99215", "99214")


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


def test_words_of_specificity_win_over_words_of_management():
    asked = {"key": "cdiq-5", "text": "A1c is 9.2 on insulin. Please clarify the type of diabetes being treated."}
    assert question_kind(asked) == DIAGNOSIS


def test_the_whole_last_sentence_counts_however_long_its_lead_in():
    acuity = (
        "Please document, considering the vital signs, the weights and the examination findings recorded today, "
        "whether the heart failure is acute or chronic."
    )
    plan = (
        "Hypertension is listed. Please document, for the hypertension noted in the history and in the review of "
        "systems today, the plan you made."
    )
    assert question_kind({"key": "cdiq-6", "text": acuity}) == DIAGNOSIS
    assert question_kind({"key": "cdiq-7", "text": plan}) == MEDICAL_NECESSITY


def test_a_level_question_names_its_element_and_the_support_question_names_none():
    assert question_item({"key": "level:risk", "text": "x"}) == MissingItem(VISIT_LEVEL, "risk")
    assert question_item({"key": "level_support", "text": "x"}) == MissingItem(VISIT_LEVEL, None)
    assert question_item(TYPE_QUESTION) == MissingItem(DIAGNOSIS, None)


def test_a_fix_line_carries_the_questions_own_words_with_its_kind_and_element():
    assert question_fix(TYPE_QUESTION) == ProviderFix(DIAGNOSIS, TYPE_QUESTION["text"], None, "questions")
    level = {"key": "level:data", "text": "Please document  the results you reviewed."}
    assert question_fix(level) == ProviderFix(
        VISIT_LEVEL, "Please document the results you reviewed.", "data", "questions"
    )


def test_an_item_sent_to_fix_sits_in_its_own_section_and_any_other_question_under_questions():
    gap = {"key": "written:a", "text": "Please document who was present.", "fix_group": "specificity"}
    signature = {"key": "written:b", "text": "Please document the provider signature.", "fix_group": "missing"}

    assert [question_fix(item).section for item in (gap, signature, OTHER_QUESTION)] == [
        "specificity",
        "missing",
        "questions",
    ]


def test_the_provider_reads_the_questions_in_the_order_to_fix_lists_them_and_ties_keep_their_order():
    finding = {"key": "written:c", "text": "Please document the plan.", "fix_group": "finding"}
    necessity = {"key": "written:d", "text": "Please document the reason.", "fix_group": "necessity"}
    missing = {"key": "written:e", "text": "Please document the signature.", "fix_group": "missing"}
    asked = [TYPE_QUESTION, finding, OTHER_QUESTION, necessity, missing]

    assert [item["key"] for item in ordered_questions(asked)] == [
        "written:e",
        "written:d",
        "written:c",
        "cdiq-2",
        "written:abc",
    ]
    assert asked[0] is TYPE_QUESTION


@pytest.mark.parametrize(
    "text",
    [
        "Is E11.65 still right for the diabetes?",
        "Does the note support 99215?",
        "Would documenting this raise the payment?",
        "The $40 visit lacks a plan.",
        "Please clarify the fee.",
        "Does the note support a higher visit level?",
        "Please confirm the plan before we bill the visit.",
        "The audit found an upcoding pattern in the plan.",
    ],
)
def test_a_fix_line_never_carries_a_code_money_a_level_or_an_audit_label_and_keeps_only_its_kind(text):
    line = question_fix({"key": "written:abc", "text": text})

    assert line.text is None
    assert line.kind in (VISIT_LEVEL, DIAGNOSIS, MEDICAL_NECESSITY, OTHER)
    assert not any(word in repr(line) for word in ("E11", "99215", "$", "payment", "fee", "bill", "upcod", "level?"))


def test_a_lower_level_lists_the_decision_making_elements_short_of_the_billed_level_and_never_time():
    rows = [_row("problems", True), _row("data", False), _row("risk", False), _row("time", False)]
    expected = [MissingItem(VISIT_LEVEL, "data"), MissingItem(VISIT_LEVEL, "risk")]
    assert level_items("lower", OFFICE_LOWER, rows) == expected
    assert level_items(None, OFFICE_LOWER, rows) == expected


def test_a_lower_level_without_short_rows_still_asks_about_the_visit_level_and_a_higher_one_asks_nothing():
    met = [_row("problems", True), _row("time", None)]
    assert level_items("lower", OFFICE_LOWER, met) == [MissingItem(VISIT_LEVEL)]
    assert level_items("lower", OFFICE_LOWER, []) == [MissingItem(VISIT_LEVEL)]
    assert level_items("raise", ("99213", "99214"), [_row("data", False)]) == []


def test_a_level_an_addendum_cannot_reach_lists_nothing_missing():
    rows = [_row("problems", False), _row("data", False), _row("risk", False)]
    assert level_items("lower", ("99310", "99309"), rows) == []
    assert level_items(None, ("99310", "99309"), []) == []
    assert level_items("lower", ("99310", "99308"), rows) == [
        MissingItem(VISIT_LEVEL, "problems"),
        MissingItem(VISIT_LEVEL, "data"),
        MissingItem(VISIT_LEVEL, "risk"),
    ]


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


def test_the_email_names_the_kinds_in_the_order_to_fix_lists_their_sections():
    sections = {
        VISIT_LEVEL: MISSING,
        MISSING_ELEMENT: MISSING,
        MEDICAL_NECESSITY: NECESSITY,
        DIAGNOSIS: SPECIFICITY,
        REVIEW_FINDING: FINDING,
        OTHER: QUESTIONS,
    }

    assert MISSING_KINDS == (VISIT_LEVEL, MISSING_ELEMENT, MEDICAL_NECESSITY, DIAGNOSIS, REVIEW_FINDING, OTHER)
    assert sorted(MISSING_KINDS, key=lambda kind: FIX_ORDER.index(sections[kind])) == list(MISSING_KINDS)


def test_an_item_to_fix_takes_its_kind_from_its_group_and_never_from_its_words():
    signature = {"key": "written:a", "text": "Please document the provider signature.", "fix_group": "missing"}
    meat = {"key": "written:b", "text": "Please document who was present.", "fix_group": "necessity"}
    gap = {"key": "written:c", "text": "Please document who was present.", "fix_group": "specificity"}
    plan = {"key": "written:d", "text": "Please review and document: the plan lacks a drug.", "fix_group": "finding"}
    status = {"key": "written:e", "text": "Please document the status of the COPD.", "fix_group": "finding"}

    assert [question_kind(item) for item in (signature, meat, gap, plan, status)] == [
        MISSING_ELEMENT,
        MEDICAL_NECESSITY,
        DIAGNOSIS,
        REVIEW_FINDING,
        REVIEW_FINDING,
    ]
    assert question_kind({key: value for key, value in signature.items() if key != "fix_group"}) == OTHER
    assert question_kind({key: value for key, value in plan.items() if key != "fix_group"}) == MEDICAL_NECESSITY


def test_each_to_fix_group_is_counted_apart_in_the_order_to_fix_lists_it():
    items = [MissingItem(OTHER), MissingItem(REVIEW_FINDING), MissingItem(MISSING_ELEMENT), MissingItem(DIAGNOSIS)]

    assert by_kind(items) == [
        MissingKind(MISSING_ELEMENT, 1, ()),
        MissingKind(DIAGNOSIS, 1, ()),
        MissingKind(REVIEW_FINDING, 1, ()),
        MissingKind(OTHER, 1, ()),
    ]


GAP_LEAD = "Please document any further detail you can confirm about these diagnoses:"
FINDING_LEAD = "Please review and document, if they apply to this visit:"
WEAK_PLAN = "The plan relies on a non-specific 'continue'."
SENT_GAP = {
    "key": "written:g",
    "text": "Please document any further detail you can confirm about “CKD”.",
    "topic": "CKD",
    "fix_key": "gap-1",
    "fix_group": "specificity",
}
SENT_FINDING = {
    "key": "written:f",
    "text": "Please review and document, if it applies to this visit: Falls not addressed.",
    "topic": "Falls not addressed",
    "fix_key": "finding:0",
    "fix_group": "finding",
}
SENT_NECESSITY = {
    "key": "written:n",
    "text": "Please document the reason for this visit and the clinical need for the care you provided.",
    "topic": "Reason for the visit",
    "fix_key": "necessity",
    "fix_group": "necessity",
    "detail": WEAK_PLAN,
}


def test_a_sent_gap_and_finding_are_listed_under_their_sections_sentence_and_keep_their_own_words():
    gap, finding = question_fix(SENT_GAP), question_fix(SENT_FINDING)

    assert (gap.text, gap.listing) == (SENT_GAP["text"], FixListing(GAP_LEAD, "CKD"))
    assert (finding.text, finding.listing) == (SENT_FINDING["text"], FixListing(FINDING_LEAD, "Falls not addressed"))
    assert (gap.detail, finding.detail) == (None, None)


def test_a_sent_item_in_edited_words_is_not_listed_and_reads_as_written():
    edited = {**SENT_GAP, "text": "Please document the stage of the CKD."}

    assert question_fix(edited) == ProviderFix(DIAGNOSIS, "Please document the stage of the CKD.", None, SPECIFICITY)


def test_the_medical_necessity_line_carries_its_detail_unless_the_detail_names_billing_words():
    assert question_fix(SENT_NECESSITY) == ProviderFix(
        MEDICAL_NECESSITY, SENT_NECESSITY["text"], None, NECESSITY, WEAK_PLAN, None
    )
    billed = {**SENT_NECESSITY, "detail": "The billed visit lacks a reason."}
    assert question_fix(billed).detail is None


def test_within_a_section_the_listed_items_come_before_one_in_its_own_words():
    plain = {**SENT_GAP, "key": "written:p", "text": "Please document the stage of the CKD."}
    anxiety = {
        **SENT_GAP,
        "key": "written:a",
        "text": "Please document any further detail you can confirm about “Anxiety”.",
        "topic": "Anxiety",
        "fix_key": "gap-2",
    }
    asked = [OTHER_QUESTION, anxiety, plain, SENT_FINDING, SENT_GAP]

    ordered = ordered_questions(asked)

    assert [item["key"] for item in ordered] == ["written:a", "written:g", "written:p", "written:f", "written:abc"]
    assert [question_fix(item).listing for item in ordered[:3]] == [
        FixListing(GAP_LEAD, "Anxiety"),
        FixListing(GAP_LEAD, "CKD"),
        None,
    ]
