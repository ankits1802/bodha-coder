from app.services.finding import Finding
from app.services.fix_items import (
    FixListing,
    asked_words,
    fix_items,
    fix_listing,
    question_detail,
    question_listing,
)
from app.services.written_questions import written_key

NECESSITY_SENTENCE = "Please document the reason for this visit and the clinical need for the care you provided."
GAP_LEAD = "Please document any further detail you can confirm about these diagnoses:"
FINDING_LEAD = "Please review and document, if they apply to this visit:"
WEAK = (
    "Medical documentation is weak. Vital signs are missing despite the diagnoses; "
    "the plan relies on a non-specific 'continue'."
)
UNDEFENDED = "The plan relies on a non-specific 'continue' and the claim cannot be defended."
RISK = Finding("audit_risk", "risk-1", "info", "No medical necessity", "Document the reason for the visit")
QUOTED_GAP = Finding(
    "cdi_gap", "gap-1", "info", "Anxiety type not stated", "", "F41.9", "F41.1", ("Anxiety with increased agitation.",)
)
FINDING = Finding("audit_finding", "finding:0", "info", "A prescribed medication is not addressed in the plan", "")
UNSUPPORTED = Finding(
    "diagnosis", "dx:R52", "remove", "Generalized pain", "No MEAT", "R52", detail={"status": "unsupported"}
)


def _necessity(audit):
    [item] = [item for item in fix_items([RISK], audit) if item.key == "necessity"]
    return item


def _standard(name: str, note: str) -> dict:
    return {"standard": name, "compliant": False, "note": note}


def test_the_necessity_item_carries_the_medical_necessity_standards_note_under_its_sentence():
    audit = {"cmsCDICompliance": [_standard("Signed and dated", "Signed."), _standard("Medical Necessity", WEAK)]}

    item = _necessity(audit)

    assert (item.text, item.detail, item.provider_detail) == (NECESSITY_SENTENCE, WEAK, WEAK)


def test_without_a_note_on_the_standard_the_detail_is_the_risks_own_reasoning():
    assert _necessity({"cmsCDICompliance": [_standard("Medical necessity", "  ")]}).detail == (
        "Document the reason for the visit"
    )
    assert _necessity(None).detail == "Document the reason for the visit"


def test_with_nothing_said_about_it_the_necessity_item_has_no_detail():
    silent = Finding("audit_risk", "risk-1", "info", "No medical necessity", "")

    [item] = fix_items([silent], None)

    assert (item.detail, item.provider_detail) == (None, None)


def test_a_detail_that_names_billing_words_stays_with_the_coder_and_the_provider_gets_the_sentence_alone():
    item = _necessity({"cmsCDICompliance": [_standard("Medical necessity", UNDEFENDED)]})

    assert (item.text, item.detail, item.provider_detail) == (NECESSITY_SENTENCE, UNDEFENDED, None)


def test_the_detail_never_changes_what_the_item_is_or_how_an_item_already_sent_is_matched():
    item = _necessity({"cmsCDICompliance": [_standard("Medical necessity", WEAK)]})

    assert (item.key, item.identity) == ("necessity", "fix:necessity")
    assert item.asked_keys == ("fix:necessity", written_key(NECESSITY_SENTENCE))
    assert [entry.detail for entry in fix_items([UNSUPPORTED], None)] == [None]


def test_a_quoted_gap_and_a_finding_are_listed_under_their_sections_one_sentence():
    gap, finding = fix_items([FINDING, QUOTED_GAP], None)

    assert gap.text == "Please document any further detail you can confirm about “Anxiety with increased agitation”."
    assert gap.listing == FixListing(GAP_LEAD, "Anxiety with increased agitation")
    assert finding.listing == FixListing(FINDING_LEAD, "A prescribed medication is not addressed in the plan")


def test_an_item_that_cannot_name_its_subject_keeps_its_own_sentence_after_those_listed():
    plain, quoted = Finding("cdi_gap", "gap-2", "info", "x", ""), QUOTED_GAP

    items = fix_items([plain, quoted], None)

    assert [(item.key, item.listing is None) for item in items] == [("gap-1", False), ("gap-2", True)]
    assert items[1].text == "Please document any further detail you can confirm about the diagnoses in this note."


def test_items_of_the_other_sections_are_never_listed():
    audit = {"requiredElements": [{"element": "Provider signature", "present": False}]}

    assert [item.listing for item in fix_items([RISK, UNSUPPORTED], audit)] == [None, None, None]


def test_a_sent_item_is_listed_only_while_it_reads_as_the_sentence_bodha_wrote():
    gap = {"text": "Please document any further  detail you can confirm about “CKD”.", "topic": "CKD"}

    assert question_listing({**gap, "fix_group": "specificity"}) == FixListing(GAP_LEAD, "CKD")
    assert question_listing({**gap, "fix_group": "finding"}) is None
    assert question_listing(gap) is None
    edited = {**gap, "fix_group": "specificity", "text": "Please document the stage of the CKD."}
    assert question_listing(edited) is None
    assert fix_listing("finding", "Please review and document, if it applies to this visit: Falls.", "Falls") == (
        FixListing(FINDING_LEAD, "Falls")
    )


def test_a_sent_detail_is_read_back_only_when_it_is_plain_for_the_provider():
    asked = {"text": NECESSITY_SENTENCE, "detail": WEAK}

    assert question_detail(asked) == WEAK
    assert asked_words(asked) == f"{NECESSITY_SENTENCE} {WEAK}"
    assert question_detail({**asked, "detail": UNDEFENDED}) is None
    assert asked_words({**asked, "detail": UNDEFENDED}) == NECESSITY_SENTENCE
    assert asked_words({"text": "Who was present?"}) == "Who was present?"
