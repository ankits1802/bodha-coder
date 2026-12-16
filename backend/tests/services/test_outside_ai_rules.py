from app.ai.outside_ai import OutsideAiTool
from app.services.finding import OUTSIDE_AI_SOURCE
from app.services.outside_ai import FINDING_KEY, outside_ai_finding

NOTE = "\n".join(
    (
        "12/5/25, 3:41 PM ChatGPT",
        "Certainly! Here is a progress note for this visit:",
        "History of present illness: seen for follow-up of dementia and weight loss.",
        "Assessment and plan: continue the current care plan and weigh weekly.",
        "https://chatgpt.com/c/6751a2b3 1/2",
    )
)
QUOTE = "Certainly! Here is a progress note for this visit:"


def test_a_read_that_says_drafted_and_quotes_the_note_raises_a_high_risk_finding():
    finding = outside_ai_finding(OutsideAiTool(drafted=True, quote=QUOTE), NOTE, 3)

    assert finding is not None
    assert (finding.kind, finding.key, finding.action, finding.default_choice) == (
        "audit_risk",
        FINDING_KEY,
        "info",
        "keep",
    )
    assert finding.key == OUTSIDE_AI_SOURCE
    assert finding.severity == "High"
    assert finding.title == "Signs this note was drafted in an outside AI tool"
    assert finding.evidence == (QUOTE,)
    assert finding.detail == {"source": OUTSIDE_AI_SOURCE, "quote": QUOTE, "text_revision": 3}


def test_a_quote_found_with_other_spacing_and_case_still_counts():
    sign = OutsideAiTool(drafted=True, quote="https://chatgpt.com/c/6751a2b3")

    assert outside_ai_finding(sign, NOTE.upper(), 1) is not None


def test_a_quote_that_is_not_in_the_note_raises_nothing():
    sign = OutsideAiTool(drafted=True, quote="As an AI language model, I cannot examine the patient.")

    assert outside_ai_finding(sign, NOTE, 3) is None


def test_a_read_that_says_not_drafted_raises_nothing_even_with_a_quote():
    assert outside_ai_finding(OutsideAiTool(drafted=False, quote=QUOTE), NOTE, 3) is None
    assert outside_ai_finding(OutsideAiTool(), NOTE, 3) is None


def test_a_note_without_text_raises_nothing():
    sign = OutsideAiTool(drafted=True, quote=QUOTE)

    assert outside_ai_finding(sign, None, None) is None
    assert outside_ai_finding(sign, "", None) is None


def test_a_quote_of_fewer_than_three_letters_or_digits_proves_nothing():
    assert outside_ai_finding(OutsideAiTool(drafted=True, quote="AI"), "Drafted with AI help.", 2) is None
    assert outside_ai_finding(OutsideAiTool(drafted=True, quote=""), NOTE, 2) is None
