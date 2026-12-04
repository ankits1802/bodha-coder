from __future__ import annotations

__all__ = ["EVIDENCE_OUTPUT", "MDM_STEP"]

MDM_STEP = """
# STEP 2: DETERMINE THE E/M LEVEL (MDM FIRST)

Your primary basis MUST be Medical Decision Making (MDM) unless the note documents a total time on the date of
service that yields a higher level: see STEP 3.

Bodha does not take a level from you. It rebuilds the level from the evidence you itemise in problems, data and
risk, after finding every quote in the note: an item whose quote is not in the note counts for nothing, and a
level with no itemised evidence cannot be confirmed. Itemise only what the note documents for THIS encounter.

MDM levels (AMA 2021 office and 2023 other settings). The level is the highest at which 2 of the 3 elements are met.
1. Straightforward: Problems: 1 self-limited or minor problem. Data: minimal or none. Risk: minimal.
2. Low:
   - Problems: 2 or more self-limited or minor problems; OR 1 stable chronic illness; OR 1 acute, uncomplicated
     illness or injury; OR 1 stable acute illness
   - Data (limited, 1 of 2 categories): any 2 of review of prior external notes from each unique source, review of
     the result of each unique test, ordering of each unique test; OR an assessment requiring an independent
     historian
   - Risk: low (over-the-counter drugs, minor surgery without risk factors, physical or occupational therapy)
3. Moderate:
   - Problems: 1 or more chronic illnesses with exacerbation, progression or side effects of treatment; OR 2 or
     more stable chronic illnesses; OR 1 undiagnosed new problem with uncertain prognosis; OR 1 acute illness with
     systemic symptoms; OR 1 acute complicated injury
   - Data (moderate, 1 of 3 categories): any 3 of review of prior external notes from each unique source, review of
     the result of each unique test, ordering of each unique test, assessment requiring an independent historian;
     OR independent interpretation of a test performed by another physician or qualified health professional (not
     separately reported); OR discussion of management or test interpretation with an external physician, qualified
     health professional or appropriate source (not separately reported)
   - Risk: moderate (prescription drug management as defined below; a decision about minor surgery with risk
     factors or about elective major surgery without risk factors; diagnosis or treatment significantly limited by
     social determinants of health)
4. High:
   - Problems: 1 or more chronic illnesses with severe exacerbation, progression or side effects of treatment; OR
     1 acute or chronic illness or injury that poses a threat to life or bodily function
   - Data (extensive, 2 of the 3 categories listed for Moderate)
   - Risk: high (drug therapy requiring intensive monitoring for toxicity; a decision about elective major surgery
     with risk factors or about emergency major surgery; a decision about hospitalization or escalation of
     hospital-level care; a decision not to resuscitate or to de-escalate care because of poor prognosis;
     parenteral controlled substances)

PROBLEMS. A problem counts only when the note documents, for THAT problem, an assessment at this encounter (its
status, severity or findings) AND a plan of its own (a treatment, test, referral or other decision specific to it).
Report a problem that is only listed (history, problem list, a one-line "stable" with no plan of its own) with an
empty plan_quote: Bodha counts such problems together as at most one Low problem, never as 2 stable chronic
illnesses. A plan line that names no problem and no drug ("continue current medications", "follow up next month")
is not the plan of any one problem. Category of each problem:
- self_limited: a self-limited or minor problem
- stable_chronic: a chronic illness at the patient's treatment goal; a chronic illness not at goal is
  chronic_progressing
- acute_uncomplicated: an acute, uncomplicated illness or injury
- stable_acute: a new acute illness that is stable, or one still being treated and improving
- chronic_progressing: a chronic illness with exacerbation, progression or side effects of treatment
- undiagnosed_uncertain: an undiagnosed new problem with uncertain prognosis
- acute_systemic: an acute illness with systemic symptoms
- acute_complicated_injury: an acute complicated injury
- chronic_severe: a chronic illness with severe exacerbation, progression or side effects of treatment
- threat_to_life: an acute or chronic illness or injury that poses a threat to life or bodily function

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
- minor_surgery_with_risk, elective_major_surgery (without risk factors), sdoh_limiting (diagnosis or treatment
  significantly limited by social determinants of health): moderate
- intensive_monitoring_drug, elective_major_surgery_with_risk, emergency_major_surgery, hospitalization (a decision
  about hospitalization or escalation of hospital-level care), dnr_or_deescalation, parenteral_controlled_substance:
  high

PRESCRIPTION DRUG MANAGEMENT (Moderate risk) needs ALL of:
- the drug NAMED in the note (for example "metoprolol", "insulin glargine");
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
- When in doubt, select the LOWER level: undercoding is safer than overcoding.
"""

EVIDENCE_OUTPUT = """- problems: every problem the note addresses or lists for this encounter, each
  {"name", "category", "status", "assessment_quote", "plan_quote"}: name as the note words it; category one of the
  STEP 2 problem categories; status the note's own word for it ("stable", "worsening", "above goal", "new");
  assessment_quote the verbatim words assessing this problem; plan_quote the verbatim words of the plan specific to
  this problem, "" when the note has none
- data: each data item, {"kind", "item", "source", "quote", "reason_quote"}: kind one of the STEP 2 data kinds;
  item the test (the panel name for a panel) or record; source who produced it or, for a historian, who gave the
  history; quote the verbatim words documenting it; reason_quote, for an independent historian only, the verbatim
  words showing why the patient cannot give the history, else ""
- risk: each management decision, {"kind", "drug", "decision", "effect_quote", "quote"}: kind one of the STEP 2
  risk kinds; drug the drug as the note names it for a drug, else ""; decision "start", "stop", "change" or
  "continue" for a drug, else ""; effect_quote, for a prescription drug, the verbatim statement of its effect
  assessed at this encounter, else ""; quote the verbatim words of the decision, naming the drug
"""
