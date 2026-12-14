from app.services.finding import Finding
from app.services.fix_items import (
    FINDING,
    FIX_ORDER,
    MISSING,
    NECESSITY,
    SPECIFICITY,
    fix_identity,
    fix_items,
    fix_section,
    fix_subject,
)
from app.services.written_questions import written_key, written_question

AUDIT_FINDING = Finding(
    "audit_finding", "finding:0", "info", "A prescribed medication is not addressed in the plan", ""
)
GAP = Finding(
    "cdi_gap",
    "gap-1",
    "info",
    "Generalized anxiety disorder not documented",
    "Unspecified anxiety",
    "F41.9",
    "F41.1",
    ("Anxiety with increased agitation.",),
)
NECESSITY_RISK = Finding("audit_risk", "risk-1", "info", "No medical necessity", "Document it", severity="Critical")
OTHER_RISK = Finding("audit_risk", "risk-2", "info", "Exam cloned from the last visit", "", severity="High")
UNSUPPORTED = Finding(
    "diagnosis", "dx:R52", "remove", "Generalized pain", "No MEAT", "R52", detail={"status": "unsupported"}
)
SUPPORTED = Finding("diagnosis", "dx:I10", "keep", "Essential hypertension", "", "I10", detail={"status": "supported"})
SUSPECTED = Finding("diagnosis", "hcc:E11.9", "ask", "Diabetes", "", None, detail={"status": "unsupported"})
AUDIT = {
    "requiredElements": [{"element": "Provider signature", "present": False}, {"element": "Date", "present": True}]
}
GAP_WORDS = "Please document any further detail you can confirm about “Anxiety with increased agitation”."
MEAT_WORDS = (
    "Please document whether Generalized pain was monitored, evaluated, assessed or treated at this visit, and how."
)
FINDING_WORDS = (
    "Please review and document, if it applies to this visit: A prescribed medication is not addressed in the plan."
)
SIGNATURE_WORDS = "Please document the provider signature if it applies to this visit."


def test_each_kind_of_item_becomes_one_line_in_its_group_in_the_order_to_fix_lists_them():
    items = fix_items([SUPPORTED, UNSUPPORTED, NECESSITY_RISK, GAP, AUDIT_FINDING, OTHER_RISK], AUDIT)

    assert [(item.key, item.group, item.text, item.finding_key) for item in items] == [
        ("required:Provider signature", MISSING, SIGNATURE_WORDS, None),
        (
            "necessity",
            NECESSITY,
            "Please document the reason for this visit and the clinical need for the care you provided.",
            "risk-1",
        ),
        ("meat:dx:R52", NECESSITY, MEAT_WORDS, "dx:R52"),
        ("gap-1", SPECIFICITY, GAP_WORDS, "gap-1"),
        ("finding:0", FINDING, FINDING_WORDS, "finding:0"),
    ]


def test_the_sections_run_from_what_is_missing_to_the_questions():
    assert FIX_ORDER == ("missing", "necessity", "specificity", "finding", "notes", "questions")
    assert [fix_section(group) for group in ("finding", "missing", None, "notes", "cdiq")] == [
        "finding",
        "missing",
        "questions",
        "questions",
        "questions",
    ]


def test_every_item_asks_the_provider_and_labels_its_addendum_line_with_its_subject():
    items = fix_items([UNSUPPORTED, NECESSITY_RISK, GAP, AUDIT_FINDING], AUDIT)

    assert all(item.text.startswith("Please ") for item in items)
    assert [item.topic for item in items] == [
        "Provider signature",
        "Reason for the visit",
        "Generalized pain",
        "Anxiety with increased agitation",
        "A prescribed medication is not addressed in the plan",
    ]


def test_an_acronym_element_keeps_its_capitals():
    audit = {"requiredElements": [{"element": "HPI", "present": False}]}

    assert [item.text for item in fix_items([], audit)] == ["Please document the HPI if it applies to this visit."]


def test_items_worded_before_0118_still_count_as_asked_under_their_earlier_wording():
    [required, finding] = fix_items([AUDIT_FINDING], AUDIT)

    assert finding.asked_keys == (
        "fix:finding:0",
        written_key(FINDING_WORDS),
        written_key("A prescribed medication is not addressed in the plan"),
    )
    assert required.asked_keys[-1] == written_key("Not found in the note: Provider signature.")


def test_a_long_item_key_is_cut_to_eighty_characters_and_stays_unique():
    first, second = "required:" + "a" * 100, "required:" + "a" * 99 + "b"

    assert fix_identity("necessity") == "fix:necessity"
    assert len(fix_identity(first)) == len(fix_identity(second)) == 80
    assert fix_identity(first) != fix_identity(second)
    assert fix_identity(first).startswith("fix:required:aaa")


def test_a_gap_asks_about_the_notes_own_words_and_never_offers_the_diagnosis_bodha_would_code():
    [item] = fix_items([GAP], None)
    unquoted = Finding("cdi_gap", "gap-3", "info", "Type 2 diabetes with hyperglycemia not stated", "")

    assert "Generalized anxiety disorder" not in item.text
    assert [entry.text for entry in fix_items([unquoted], None)] == [
        "Please document any further detail you can confirm about the diagnoses in this note."
    ]


def test_an_audit_risk_label_a_supported_diagnosis_and_a_suspected_condition_are_never_items():
    assert fix_items([OTHER_RISK, SUPPORTED, SUSPECTED], None) == []


def test_wording_that_names_a_code_money_a_level_or_an_audit_label_is_never_offered():
    findings = [
        Finding("audit_finding", "finding:1", "info", "The $40 visit lacks a plan", ""),
        Finding("audit_finding", "finding:2", "info", "99310 is not supported", ""),
        Finding("audit_finding", "finding:3", "info", "Documentation does not support a high-level visit", ""),
        Finding("audit_finding", "finding:4", "info", "Upcoding pattern in the plan", ""),
        Finding("audit_finding", "finding:5", "info", "E11.9 billed without its complication", ""),
        AUDIT_FINDING,
    ]

    assert [item.key for item in fix_items(findings, None)] == ["finding:0"]


def test_the_same_wording_twice_is_offered_once_and_keyed_as_the_written_question_it_becomes():
    twin = Finding("audit_finding", "finding:9", "info", "  A prescribed medication is not addressed in the  plan", "")

    [item] = fix_items([AUDIT_FINDING, twin], None)

    assert item.key == "finding:0"
    assert item.written_key == written_question(item.text).key == written_question(item.text.upper()).key


def test_a_left_out_item_is_named_by_its_subject_in_records():
    titles = {"dx:R52": "Generalized pain", "finding:0": "A prescribed medication is not addressed in the plan"}

    assert fix_subject("fix:required:Provider signature", titles) == "Provider signature"
    assert fix_subject("fix:meat:dx:R52", titles) == "Generalized pain"
    assert fix_subject("fix:necessity", titles) == "Medical necessity"
    assert fix_subject("fix:finding:0", titles) == "A prescribed medication is not addressed in the plan"
    assert fix_subject("dx:R52", titles) is None
