import re

from app.ai.prompts.audit import AUDIT_TASK
from app.ai.prompts.cdi import CDI_TASK
from app.ai.prompts.em import EM_TASK
from app.ai.prompts.em_mdm import EVIDENCE_OUTPUT, MDM_STEP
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
    assert "set from the billed visit code unless a\nperson chose it" in EM_TASK


def test_the_audit_never_names_a_level_of_its_own_and_never_says_upcoding():
    assert 'Never write "upcoding", "upcoded", "downcoding" or "downcoded"' in AUDIT_TASK
    assert "never state a visit code or an MDM level as the one the note supports" in AUDIT_TASK
    assert "- Upcoding:" not in AUDIT_TASK
    assert "Billed level above the documentation" in AUDIT_TASK


def test_cdi_queries_ask_for_the_documentation_a_long_term_care_level_rests_on_without_leading():
    assert "each diagnosis named as acute or\n  chronic with its severity or status" in CDI_TASK
    assert "never suggests an\n  answer" in CDI_TASK
