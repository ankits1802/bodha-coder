from __future__ import annotations

from dataclasses import replace

from app.ai.contracts import CodeOpportunity, CodeReview, PracticeRules
from app.ai.opportunities import listed_opportunities
from app.ai.prompts.frame import render_review_prompt
from app.codes.billing_codes import procedure_codes_named
from app.models import Practice
from app.services.code_additions import opportunity_findings
from app.services.practice_rules import practice_rules
from tests.ai.answers import review_inputs

RULES = PracticeRules(
    common_codes="Check every note for 99497 (advance care planning), g2211 and 96127.",
    modifier_rules="Use 25 only with a separate problem-oriented note.",
    documentation=(("time_documentation", "State total minutes on the date of service."),),
)
ADVANCE_CARE = ["Discussed advance directives and goals of care for 20 minutes."]


def _inputs(rules: PracticeRules | None = RULES):
    return replace(review_inputs(), practice_rules=rules)


def test_the_codes_a_practice_names_are_read_from_its_own_words():
    assert procedure_codes_named(RULES.common_codes) == frozenset({"99497", "G2211", "96127"})
    assert procedure_codes_named("B12 1000 mg, E11.65") == frozenset()


def test_the_prompt_carries_the_practice_rules_only_when_the_practice_wrote_some():
    with_rules = render_review_prompt(_inputs(), ("code_review",))
    rules_part = with_rules.split("# PRACTICE RULES", 1)[1].split("# CLINICAL NOTE", 1)[0]
    assert all(f'"{code}"' in rules_part for code in ("96127", "99497", "G2211"))
    assert "Use 25 only with a separate problem-oriented note." in with_rules
    without = render_review_prompt(_inputs(None), ("code_review",))
    assert "# PRACTICE RULES" not in without


def test_reviewer_commentary_in_a_note_is_never_evidence():
    prompt = render_review_prompt(_inputs(None), ("em",))
    assert "That commentary is not clinical documentation." in prompt


def test_only_listed_unbilled_known_non_visit_codes_with_evidence_are_kept():
    review = CodeReview(
        opportunities=[
            CodeOpportunity(code="99497", name="Advance care planning", reason="Documented.", evidence=ADVANCE_CARE),
            CodeOpportunity(code="g2211", name="Complexity add-on", reason="Ongoing care.", evidence=["Ongoing care."]),
            CodeOpportunity(code="96127", name="Screening", reason="No instrument named.", evidence=[]),
            CodeOpportunity(code="99215", name="Visit", reason="Level.", evidence=["Plan."]),
            CodeOpportunity(code="99406", name="Smoking cessation", reason="Not listed.", evidence=["Counselled."]),
            CodeOpportunity(code="99497", name="Duplicate", reason="Again.", evidence=ADVANCE_CARE),
        ]
    )
    kept = listed_opportunities(review, _inputs())
    assert [(item.code, item.name) for item in kept.opportunities] == [
        ("99497", "Advance care planning"),
        ("G2211", "Complexity add-on"),
    ]
    assert listed_opportunities(review, _inputs(None)).opportunities == []


def test_a_kept_opportunity_is_an_add_finding_unless_another_finding_already_proposes_the_code():
    planning = CodeOpportunity(code="99497", name="Advance care planning", reason="Documented.", evidence=ADVANCE_CARE)
    review = CodeReview(opportunities=[planning])
    [finding] = opportunity_findings(review, set())
    assert (finding.kind, finding.key, finding.action, finding.code_before, finding.code_after) == (
        "code_review",
        "listed:99497",
        "add",
        None,
        "99497",
    )
    assert finding.evidence == tuple(ADVANCE_CARE)
    assert opportunity_findings(review, {"99497"}) == []
    assert opportunity_findings(None, set()) == []


def test_the_rules_come_from_the_practice_setup_and_are_absent_when_it_wrote_none():
    practice = Practice(
        name="Lakeside",
        setup={
            "coding_rules": {"common_codes": "  99497,\n G2211 ", "modifier_rules": "", "coding_preferences": ""},
            "documentation_rules": {"signature_policy": "Sign within 24 hours.", "time_documentation": " "},
        },
    )
    rules = practice_rules(practice)
    assert rules is not None
    assert (rules.common_codes, rules.listed_codes) == ("99497, G2211", frozenset({"99497", "G2211"}))
    assert rules.documentation == (("signature_policy", "Sign within 24 hours."),)
    assert practice_rules(Practice(name="Hillside", setup={})) is None
