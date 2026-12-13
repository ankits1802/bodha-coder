from app.ai.bundle import bundle_schema
from app.ai.contracts import EmReview, ModifierSuggestion, ProblemEvidence
from app.ai.evidence import verified_em
from app.services.em_evidence import count_evidence

GS56_NOTE = (
    "Assessment and plan: 1. Type 2 diabetes, A1c 6.8% at goal: continue metformin 500 mg twice daily, tolerating it "
    "without stomach upset. 2. Hypertension, stable, BP 128/74 today."
)
LISTED_NOTE = "\n".join(
    [
        "Problem list:",
        "HTN - stable",
        "Assessment and plan:",
        "1. Type 2 diabetes, A1c 6.8% at goal: continue metformin 500 mg twice daily.",
    ]
)
SHARED_LINE_NOTE = "Assessment: Hypertension. Gout flare resolved, uric acid 5.1."
DIABETES = ProblemEvidence(
    name="Type 2 diabetes",
    category="stable_chronic",
    assessment_quote="Type 2 diabetes, A1c 6.8% at goal",
    plan_quote="continue metformin 500 mg twice daily",
)


def _hypertension(quote: str) -> ProblemEvidence:
    return ProblemEvidence(name="Hypertension", category="stable_chronic", assessment_quote=quote)


def _problems(em: EmReview, note: str) -> list[tuple[str | None, bool]]:
    return [(item.assessment_line, item.listed_only) for item in verified_em(em, note).problems]


def test_a_problem_is_read_from_its_whole_numbered_item_so_a_short_or_a_long_quote_count_alike():
    short = EmReview(code="99309", problems=[DIABETES, _hypertension("Hypertension")])
    long = EmReview(code="99309", problems=[DIABETES, _hypertension("Hypertension, stable, BP 128/74 today")])
    assert _problems(short, GS56_NOTE)[1] == ("hypertension stable bp 128 74 today", False)
    assert _problems(long, GS56_NOTE)[1] == ("hypertension stable bp 128 74 today", False)
    assert count_evidence(verified_em(short, GS56_NOTE)).problems == "Moderate"
    assert count_evidence(verified_em(long, GS56_NOTE)).problems == "Moderate"


def test_the_line_stops_at_the_sentence_end_and_never_borrows_another_items_status():
    em = EmReview(code="99309", problems=[_hypertension("Hypertension")])
    assert _problems(em, SHARED_LINE_NOTE) == [("hypertension", False)]
    assert [item.why for item in count_evidence(verified_em(em, SHARED_LINE_NOTE)).items] == ["no_plan"]


def test_a_problem_list_line_with_a_status_is_listed_not_assessed():
    em = EmReview(code="99309", problems=[DIABETES, _hypertension("HTN - stable")])
    assert _problems(em, LISTED_NOTE)[1] == ("htn stable", True)
    counted = count_evidence(verified_em(em, LISTED_NOTE))
    assert counted.problems == "Low"
    assert [(item.label, item.counted, item.why) for item in counted.items] == [
        ("Type 2 diabetes", True, ""),
        ("Hypertension", False, "no_plan"),
    ]


def test_a_reading_stored_before_the_line_was_kept_falls_back_to_its_quote():
    stored = EmReview(code="99309", problems=[_hypertension("Hypertension, stable")])
    assert stored.problems[0].assessment_line is None
    assert count_evidence(stored).problems == "Low"


def test_only_the_modifier_quotes_found_in_the_note_are_kept_as_found():
    modifier = ModifierSuggestion(modifier="AI", evidence=["Type 2 diabetes", "I am the attending physician"])
    em = verified_em(EmReview(code="99306", modifiers=[modifier]), GS56_NOTE)
    assert em.modifiers[0].found == ["Type 2 diabetes"]
    assert em.modifiers[0].evidence == ["Type 2 diabetes", "I am the attending physician"]


def test_the_model_is_never_asked_for_the_line_the_listing_or_the_found_quotes():
    schema = bundle_schema(["em"])
    assert list(schema["$defs"]["ProblemEvidence"]["properties"]) == [
        "name",
        "category",
        "status",
        "assessment_quote",
        "plan_quote",
    ]
    assert list(schema["$defs"]["ModifierSuggestion"]["properties"]) == ["modifier", "code", "reason", "evidence"]
