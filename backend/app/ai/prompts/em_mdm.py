from __future__ import annotations

from app.codes.em import MDM_LEVELS
from app.codes.mdm import ELEMENT_NAMES, ELEMENTS
from app.codes.mdm_tables import CONVENTION_ITEMS, TABLE_ITEMS

__all__ = ["EVIDENCE_OUTPUT", "MDM_STEP", "render_mdm_table"]

_DATA_NOTE = (
    "*each unique test, order, or document contributes to the combination of 2 or combination of 3 in Category 1"
)
_DATA_RULES = {
    "Low": "Limited (at least 1 of 2 categories)",
    "Moderate": "Moderate (at least 1 of 3 categories)",
    "High": "Extensive (at least 2 of 3 categories)",
}
_STRAIGHTFORWARD = (
    "1. Straightforward: Problems: 1 self-limited or minor problem. Data: minimal or none. Risk: minimal."
)
_CONVENTION = "the practice's coders count it, and Bodha counts it only when the practice keeps that convention on"

_MDM_STEP = """
# STEP 2: DETERMINE THE E/M LEVEL (MDM FIRST)

Your primary basis MUST be Medical Decision Making (MDM) unless the note documents a total time on the date of
service that yields a higher level: see STEP 3.

Bodha does not take a level from you. It rebuilds the level from the evidence you itemise in problems, data and
risk, after finding every quote in the note: an item whose quote is not in the note counts for nothing, and a
level with no itemised evidence cannot be confirmed. Itemise only what the note documents for THIS encounter.

{MDM_TABLE}

PROBLEMS. A problem is addressed when it is evaluated or treated at this encounter (AMA): its status, a finding, a
test, a decision or a change documented for THAT problem today. List every condition the assessment and plan
address, each once, with its category and its status, and every condition the diagnoses list marks "supported". A
problem the assessment evaluates counts even without a plan line of its own: quote the assessment words that show
the evaluation ("Hypertension, stable, BP 128/74 today") in assessment_quote, and the plan specific to it, if any,
in plan_quote. Quote the assessment and plan only, never a line of the history or the problem list, even one with a
status ("HTN - stable" in a problem list). A condition named only in the history or the problem list is not
addressed at this encounter: do not report it. A condition the assessment names without evaluating it (a bare name
such as "HTN") or that the note says another professional manages, with no care of its own at this encounter, is not
addressed either: report it with the assessment words that name it and an empty plan_quote, and Bodha does not
count it. A plan line that names no problem and no drug ("continue current medications", "follow up next month") is
not the plan of any one problem.
Category of each problem:
- self_limited: a self-limited or minor problem
- stable_chronic: a chronic illness at the patient's treatment goal; a chronic illness not at goal is
  chronic_progressing
- acute_uncomplicated: an acute, uncomplicated illness or injury
- stable_acute: a new acute illness that is stable, or one still being treated and improving
- chronic_progressing: a chronic illness with exacerbation, progression or side effects of treatment
- undiagnosed_uncertain: an undiagnosed new problem with uncertain prognosis
- acute_systemic: an acute illness with systemic symptoms
- acute_complicated_injury: an acute complicated injury
- acute_uncomplicated_inpatient: an acute, uncomplicated illness or injury requiring hospital inpatient or
  observation level of care
- chronic_severe: a chronic illness with severe exacerbation, progression or side effects of treatment
- threat_to_life: an acute or chronic illness or injury that poses a threat to life or bodily function
- multiple_morbidities_intensive: three or more different serious conditions, each with its own plan line showing
  an active change decided at this encounter: a named drug started, stopped or its dose changed, a new test or IV
  therapy ordered, or a transfer to the hospital decided. Standing or continued orders, holds with parameters ("hold
  for SBP < 100"), as-needed doses and history ("since hospitalization") are not active changes. Never for a long
  problem list or for conditions that are stable or unchanged: list each of those conditions as its own problem
  too. Only for a nursing facility or hospital visit. This is not an AMA category: {CONVENTION}

DATA. Count only what the note EXPLICITLY documents; never assume a test was reviewed or ordered.
- test_result: review of the result of a unique test. A panel (basic or comprehensive metabolic panel, CBC, lipid
  panel, urinalysis) is ONE test: never one item per analyte.
- test_ordered: ordering a unique test. A test ordered and its result reviewed is ONE item: report it once.
- external_note: review of prior notes from a unique source outside the practice (another physician, a hospital,
  a specialist), one item per source. The facility's own nursing notes, the medication administration record
  (MAR), care plans, flow sheets and vital sign logs are not external notes: never report them as data.
- independent_historian: a history obtained from someone other than the patient (family, guardian, facility
  staff) because the patient cannot give a complete or reliable history (dementia, aphasia, developmental stage,
  confusion). Facility staff count only when the patient cannot give the history: put the note's words showing
  why in reason_quote.
- independent_interpretation: the provider's own interpretation of a test performed by another physician (an
  image, a tracing), not separately reported
- external_discussion: a discussion of management or test results with an external physician, qualified health
  professional or appropriate source (a case manager, never family and never facility nursing staff), not
  separately reported

RISK. Match risk to the SPECIFIC treatments and decisions the note documents. Kinds:
- prescription_drug (moderate, only as defined below), otc_drug (low), minor_surgery (low, without risk factors),
  physical_therapy (low, physical or occupational therapy)
- iv_fluids (low, IV fluids given), medication_review (low, the note's words that the medications were reviewed or
  reconciled at this encounter; "continue current medications" is not a review), referral (low, a referral or
  consultation ordered): {CONVENTION}
- minor_surgery_with_risk, elective_major_surgery (without risk factors), sdoh_limiting (diagnosis or treatment
  significantly limited by social determinants of health): moderate
- intensive_monitoring_drug, elective_major_surgery_with_risk, emergency_major_surgery, hospitalization (a decision
  about hospitalization or escalation of hospital-level care), dnr_or_deescalation, parenteral_controlled_substance:
  high
- chronic_wound_debridement (high; {CONVENTION}): a decision at this encounter to debride sharply or excisionally,
  down to bone, four or more chronic wounds of severe intensity, the note counting the wounds in words or digits.
  Never for a debridement the note declines, defers or calls unnecessary, or an enzymatic debridement (Santyl).
  Quote the words that count the wounds, name the bone and state the debridement decision.
Multiple morbidities requiring intensive management is a PROBLEMS category only: never a risk item.

PRESCRIPTION DRUG MANAGEMENT (Moderate risk) needs ALL of:
- the drug NAMED in the note, brand or generic (for example "metoprolol", "insulin glargine", "Effexor XR"): one
  item per drug, the drug named exactly as the note writes it, and the decision quote naming it;
- the decision made about it at this encounter: started, stopped, dose changed or continued;
- its effect assessed at this encounter: a vital sign, lab value, symptom, response or side-effect statement about
  the condition the drug treats, quoted in effect_quote (for example "BP 128/76, at goal" or "tolerating it
  without stomach upset").
A bare continuation such as "Continue metoprolol 25 mg twice daily" with no effect assessed is LOW risk: report it
with an empty effect_quote. "Continue current", "continue current medications", "continue meds", "medications
reviewed", "no changes", a plan line that names no drug, and a medication list or administration record copied
into the note are never a drug item. Over-the-counter drugs are otc_drug.

COMMON ERRORS TO AVOID:
- DO NOT select a higher code without explicit evidence in the documentation.
- DO NOT assume data was reviewed: it must be stated.
- DO NOT inflate risk beyond what the plan documents.
- DO NOT count "continue current medications" or any unnamed medication as prescription drug management.
- DO NOT keep the billed level because it was billed: the billed code is what you are checking.
- When in doubt, select the LOWER level: billing lower is safer than billing higher.
"""

EVIDENCE_OUTPUT = """- problems: every condition the assessment and plan address or list for this encounter, and every
  condition the diagnoses list marks "supported", each once, {"name", "category", "status", "assessment_quote",
  "plan_quote"}: name as the note words it; category one of the STEP 2 problem categories; status the note's own
  word for it ("stable", "worsening", "above goal", "new"); assessment_quote the verbatim words of the assessment
  evaluating this problem at this encounter; plan_quote the verbatim words of the plan specific to this problem, ""
  when the note has none
- data: each data item, {"kind", "item", "source", "quote", "reason_quote"}: kind one of the STEP 2 data kinds;
  item the test (the panel name for a panel) or record; source who produced it or, for a historian, who gave the
  history; quote the verbatim words documenting it; reason_quote, for an independent historian only, the verbatim
  words showing why the patient cannot give the history, else ""
- risk: each management decision, {"kind", "drug", "decision", "effect_quote", "quote"}: kind one of the STEP 2
  risk kinds; drug the drug exactly as the note writes it, brand or generic, one drug per item, else "";
  decision "start", "stop", "change" or
  "continue" for a drug, else ""; effect_quote, for a prescription drug, the verbatim statement of its effect
  assessed at this encounter, else ""; quote the verbatim words of the decision, naming the drug
"""


def render_mdm_table() -> str:
    lines = [
        "MDM levels (2024 CPT E/M table: AMA 2021 office and 2023 other settings). The level is the highest at which",
        "2 of the 3 elements are met. The elements, by the names of the table's columns:",
        f'- problems: "{ELEMENT_NAMES["problems"]}"',
        f'- data: "{ELEMENT_NAMES["data"]}" ({_DATA_NOTE})',
        f'- risk: "{ELEMENT_NAMES["risk"]}"',
        _STRAIGHTFORWARD,
    ]
    for number, level in enumerate(MDM_LEVELS[1:], start=2):
        lines.append(f"{number}. {level}:")
        lines.extend(_element_line(element, level) for element in ELEMENTS)
    return "\n".join(lines)


def _element_line(element: str, level: str) -> str:
    items = TABLE_ITEMS[element][level]
    if element == "data":
        listed = "; ".join(f"Category {number}: {item}" for number, item in enumerate(items, start=1))
        return f"   - Data, {_DATA_RULES[level]}: {listed}"
    extra = CONVENTION_ITEMS.get(element, {}).get(level, ())
    shown = [*items, *(f"{item} (the practice's convention, not AMA)" for item in extra)]
    lead = "for example " if element == "risk" else ""
    return f"   - {element.capitalize()}: {lead}{'; OR '.join(shown)}"


MDM_STEP = _MDM_STEP.replace("{MDM_TABLE}", render_mdm_table()).replace("{CONVENTION}", _CONVENTION)
