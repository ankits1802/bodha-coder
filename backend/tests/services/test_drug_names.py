import pytest

from app.ai.contracts import EmReview, RiskEvidence
from app.services.drug_names import GENERIC_DRUG_WORDS, drug_name_words, is_named_drug
from app.services.em_evidence import count_evidence


@pytest.mark.parametrize(
    ("name", "quote"),
    [
        ("Effexor XR 75 mg", "Continue Effexor 75 mg daily for depression"),
        ("venlafaxine ER", "Continue venlafaxine 150 mg daily"),
        ("Metformin HCl 500 mg tab", "Increase metformin to 1000 mg twice daily"),
        ("carbidopa and levodopa 25/100", "Continue carbidopa-levodopa 25/100 three times daily"),
        ("Lantus 20 units qhs", "Continue Lantus 20 units at bedtime"),
        ("Eliquis 5 mg BID", "Start Eliquis 5 mg twice daily"),
        ("metoprolol succinate ER", "Continue metoprolol 25 mg daily"),
        ("potassium chloride 20 mEq", "Continue potassium chloride 20 mEq daily"),
        ("Effexor XR", "Continue Effexor XR 150 mg daily"),
        ("losartan", "Increase losartan to 50 mg daily"),
        ("clonazepam", "Continue clonazepam 0.5 mg at bedtime"),
        ("venlafaxine (Effexor XR)", "Continue venlafaxine (Effexor XR) 150 mg daily"),
        ("venlafaxine (Effexor XR)", "Continue Effexor XR 150 mg daily"),
        ("insulin", "Increase insulin to 12 units before meals"),
        ("Antivert", "Continue Antivert 25 mg as needed for dizziness"),
    ],
)
def test_a_brand_or_generic_drug_counts_when_the_words_of_its_name_are_in_its_quote_in_order(name, quote):
    assert is_named_drug(name, quote) is True


@pytest.mark.parametrize(
    ("name", "quote"),
    [
        ("current medications", "Continue current medications."),
        ("meds", "Continue meds."),
        ("medications reviewed", "Medications reviewed."),
        ("current regimen", "Continue current regimen."),
        ("XR 75 mg", "Continue XR 75 mg daily"),
        ("Effexor XR", "Continue venlafaxine XR 75 mg daily"),
        ("carbidopa and levodopa", "Continue levodopa"),
        ("metoprolol", "Increase the beta blocker"),
        ("diabetes medications", "Continue diabetes medications"),
        ("BP meds", "Continue BP meds"),
        ("pain medication", "Continue pain medication as needed"),
        ("antihypertensives", "Continue antihypertensives"),
        ("statin", "Continue statin"),
        ("psych meds", "Psych meds reviewed"),
        ("levodopa carbidopa", "Continue carbidopa-levodopa 25/100"),
        ("carbidopa levodopa", "Continue carbidopa 25 mg daily; stop levodopa"),
    ],
)
def test_a_placeholder_a_condition_a_drug_class_or_a_drug_word_missing_or_out_of_order_is_no_drug(name, quote):
    assert is_named_drug(name, quote) is False


def test_every_generic_drug_word_is_still_refused():
    assert not any(is_named_drug(word, f"Continue {word}.") for word in GENERIC_DRUG_WORDS)


@pytest.mark.parametrize(
    ("name", "words"),
    [
        ("Effexor XR 75 mg", ("effexor",)),
        ("carbidopa-levodopa 25/100 tab", ("carbidopa", "levodopa")),
        ("insulin glargine 20 units SQ nightly", ("insulin", "glargine")),
        ("Metformin HCl ER 500 mg PO BID with meals", ("metformin",)),
        ("potassium chloride", ("potassium", "chloride")),
    ],
)
def test_dose_form_release_frequency_and_connective_words_are_not_drug_name_words(name, words):
    assert drug_name_words(name) == words


def test_a_brand_drug_whose_form_word_is_missing_from_the_quote_is_prescription_drug_management():
    item = RiskEvidence(
        kind="prescription_drug",
        drug="Effexor XR 75 mg",
        decision="continue",
        quote="Continue Effexor 75 mg daily",
        effect_quote="Mood stable, no anxiety this week",
    )
    counted = count_evidence(EmReview(code="99309", risk=[item]))
    assert (counted.risk, [(row.counted, row.why) for row in counted.items]) == ("Moderate", [(True, "")])
