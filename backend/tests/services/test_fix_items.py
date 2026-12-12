from app.services.finding import Finding
from app.services.fix_items import FINDING, MISSING, NECESSITY, SPECIFICITY, fix_items
from app.services.written_questions import written_question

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


def test_each_kind_of_item_becomes_one_line_in_its_group_in_order():
    items = fix_items([SUPPORTED, UNSUPPORTED, NECESSITY_RISK, GAP, AUDIT_FINDING, OTHER_RISK], AUDIT)

    assert [(item.key, item.group, item.text, item.finding_key) for item in items] == [
        ("finding:0", FINDING, "A prescribed medication is not addressed in the plan", "finding:0"),
        ("gap-1", SPECIFICITY, GAP_WORDS, "gap-1"),
        (
            "necessity",
            NECESSITY,
            "Please document the reason for this visit and the clinical need for the care you provided.",
            "risk-1",
        ),
        ("meat:dx:R52", NECESSITY, MEAT_WORDS, "dx:R52"),
        ("required:Provider signature", MISSING, "Not found in the note: Provider signature.", None),
    ]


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
