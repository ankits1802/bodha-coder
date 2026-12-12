from app.services.finding import Finding
from app.services.fix_items import FINDING, MISSING, NECESSITY, SPECIFICITY, fix_items
from app.services.written_questions import written_question

AUDIT_FINDING = Finding(
    "audit_finding", "finding:0", "info", "A prescribed medication is not addressed in the plan", ""
)
GAP = Finding("cdi_gap", "gap-1", "info", "Anxiety without its type", "Unspecified anxiety", "F41.9", "F41.1")
NECESSITY_RISK = Finding("audit_risk", "risk-1", "info", "No medical necessity", "Document it", severity="Critical")
OTHER_RISK = Finding("audit_risk", "risk-2", "info", "Upcoding risk on the visit level", "", severity="High")
UNSUPPORTED = Finding(
    "diagnosis", "dx:R52", "remove", "Generalized pain", "No MEAT", "R52", detail={"status": "unsupported"}
)
SUPPORTED = Finding("diagnosis", "dx:I10", "keep", "Essential hypertension", "", "I10", detail={"status": "supported"})
SUSPECTED = Finding("diagnosis", "hcc:E11.9", "ask", "Diabetes", "", None, detail={"status": "unsupported"})
AUDIT = {
    "requiredElements": [{"element": "Provider signature", "present": False}, {"element": "Date", "present": True}]
}


def test_each_kind_of_item_becomes_one_line_in_its_group_in_order():
    items = fix_items([SUPPORTED, UNSUPPORTED, NECESSITY_RISK, GAP, AUDIT_FINDING, OTHER_RISK], AUDIT)

    assert [(item.key, item.group, item.text, item.finding_key) for item in items] == [
        ("finding:0", FINDING, "A prescribed medication is not addressed in the plan", "finding:0"),
        ("gap-1", SPECIFICITY, "Anxiety without its type", "gap-1"),
        ("necessity", NECESSITY, "Please document the medical necessity of this visit.", "risk-1"),
        (
            "meat:dx:R52",
            NECESSITY,
            "Please document how you monitored, evaluated, assessed or treated Generalized pain at this visit.",
            "dx:R52",
        ),
        ("required:Provider signature", MISSING, "Not found in the note: Provider signature.", None),
    ]


def test_an_audit_risk_label_a_supported_diagnosis_and_a_suspected_condition_are_never_items():
    assert fix_items([OTHER_RISK, SUPPORTED, SUSPECTED], None) == []


def test_wording_that_names_a_code_or_money_is_never_offered():
    coded = Finding("cdi_gap", "gap-2", "info", "E11.9 billed without its complication", "")
    paid = Finding("audit_finding", "finding:1", "info", "The $40 visit lacks a plan", "")
    visit = Finding("audit_finding", "finding:2", "info", "99310 is not supported", "")

    assert fix_items([coded, paid, visit, GAP], None) == fix_items([GAP], None)


def test_the_same_wording_twice_is_offered_once_and_keyed_as_the_written_question_it_becomes():
    twin = Finding("audit_finding", "finding:9", "info", "  Anxiety   without its type ", "")

    [item] = fix_items([GAP, twin], None)

    assert item.key == "gap-1"
    assert item.written_key == written_question(item.text).key == written_question("anxiety without its type").key
