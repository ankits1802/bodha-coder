import re

from app.ai.contracts import EmReview
from app.ai.prompts.audit import AUDIT_TASK
from app.ai.prompts.cdi import CDI_TASK
from app.ai.prompts.em import EM_TASK
from app.ai.prompts.em_mdm import EVIDENCE_OUTPUT, MDM_STEP
from app.ai.prompts.payer import PAYER_STEP
from app.codes.mdm import ELEMENT_NAMES, PROBLEM_CATEGORIES, RISK_KINDS


def test_the_mdm_table_in_the_prompt_uses_the_column_names_and_rows_of_the_cpt_table():
    assert all(f'"{name}"' in MDM_STEP for name in ELEMENT_NAMES.values())
    assert "contributes to the combination of 2 or combination of 3 in Category 1" in MDM_STEP
    assert "Data, Limited (at least 1 of 2 categories)" in MDM_STEP
    assert "Data, Extensive (at least 2 of 3 categories)" in MDM_STEP
    assert "requiring hospital inpatient or observation level of care" in MDM_STEP
    assert "a minimum of four chronic wounds in severe intensity for bone debridement" in MDM_STEP
    assert "multiple morbidities requiring intensive management (the practice's convention, not AMA)" in MDM_STEP


def test_every_problem_category_and_risk_kind_is_named_in_the_prompt():
    assert all(f"- {category}:" in MDM_STEP for category in PROBLEM_CATEGORIES)
    assert all(re.search(rf"\b{kind}\b", MDM_STEP) for kind in RISK_KINDS)


def test_the_prompt_asks_for_problems_from_the_assessment_and_each_drug_as_the_note_writes_it():
    assert "problem the assessment evaluates counts even without a plan line of its own" in MDM_STEP
    assert 'every\n  condition the diagnoses list marks "supported"' in EVIDENCE_OUTPUT
    assert "drug the drug exactly as the note writes it, brand or generic, one drug per item" in EVIDENCE_OUTPUT


def test_the_audit_never_names_a_level_of_its_own_and_never_says_upcoding():
    assert 'Never write "upcoding", "upcoded", "downcoding" or "downcoded"' in AUDIT_TASK
    assert "never state a visit code or an MDM level as the one the note supports" in AUDIT_TASK
    assert "- Upcoding:" not in AUDIT_TASK
    assert "Billed level above the documentation" in AUDIT_TASK


def test_cdi_queries_ask_for_the_documentation_a_long_term_care_level_rests_on_without_leading():
    assert "each diagnosis named as acute or\n  chronic with its severity or status" in CDI_TASK
    assert "never suggests an\n  answer" in CDI_TASK


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_a_visit_type_taken_from_the_billed_code_is_confirmed_from_the_note_not_taken_as_fact():
    task = _flat(EM_TASK)
    assert 'When visitTypeSource is "person" or "setting", treat visitType as ground truth' in task
    assert 'When visitTypeSource is "billed_code", visitType was taken from the visit code you are checking' in task
    assert "code the family the note shows, even though it differs from the billed code's family" in task


def test_problem_list_lines_are_never_quoted_as_the_assessment_and_listed_problems_never_count():
    step = _flat(MDM_STEP)
    assert 'never a line of the history or the problem list, even one with a status ("HTN - stable"' in step
    assert "Bodha does not count it" in step
    assert "at most one Low problem" not in step


def test_multiple_morbidities_are_a_problems_row_only_with_an_active_change_for_each_of_three_conditions():
    step = _flat(MDM_STEP)
    assert "three or more different serious conditions, each with its own plan line showing an active change" in step
    assert "Only for a nursing facility or hospital visit" in step
    assert "Multiple morbidities requiring intensive management is a PROBLEMS category only: never a risk item" in step
    assert "multiple_morbidities_intensive" not in RISK_KINDS


def test_the_coders_risk_rows_and_the_wound_row_say_they_are_the_practices_convention():
    step = _flat(MDM_STEP)
    assert '"continue current medications" is not a review' in step
    assert "Never for a debridement the note declines, defers or calls unnecessary, or an enzymatic debridement" in step


def test_modifier_ai_has_its_conditions_in_the_general_step_and_the_payer_step_points_to_them():
    task = _flat(EM_TASK)
    assert "- AI: only on an initial nursing facility visit (99304-99306)" in task
    assert "only for a Medicare or Medicare Advantage payer" in task
    assert "(never a nurse practitioner or physician assistant)" in task
    assert "AI under the conditions of STEP 5" in _flat(PAYER_STEP)


def test_a_date_of_service_before_2024_reads_the_cpt_2023_nursing_facility_times():
    task = _flat(EM_TASK)
    assert (
        "For a dateOfService before 2024-01-01, these CPT 2023 times replace the table's: 99306 45 minutes, "
        "99307 10-14 minutes, 99308 15-29 minutes." in task
    )
    assert "For a dateOfService before 2024-01-01: 99418 with 99306 at 60 minutes." in task
    assert "99306: High MDM, 50 minutes" in task


def test_modifier_ai_asks_for_the_note_s_own_words_about_the_billing_physician_in_their_own_field():
    task = _flat(EM_TASK)
    assert "Copy those words verbatim into principal_physician_quote and quote them in evidence." in task
    assert "Words that name another physician as the attending, the admitting physician or the physician of" in task
    assert "- principal_physician_quote: the note's own words that show the billing physician is the attending" in task
    assert "principal_physician_quote" in EmReview.model_json_schema()["properties"]
