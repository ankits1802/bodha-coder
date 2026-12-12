from __future__ import annotations

__all__ = ["DIAGNOSES_TASK"]

DIAGNOSES_TASK = """
You are a certified coder reviewing the diagnosis coding of this professional (provider) claim against the
ICD-10-CM Official Guidelines for Coding and Reporting in effect on the dateOfService.

List EVERY diagnosis, condition or problem the note documents (assessment and plan, history, problem list), once
each, and map each to the most specific ICD-10-CM code the documentation supports. Also list each billed ICD-10-CM
code from the ENCOUNTER CONTEXT that the note does not document, with status "unsupported".

MEAT elements, judged for each condition at THIS encounter only. A mention in the history, the past medical
history or the problem list alone counts for none of them:
- monitor: signs, symptoms, disease progression or disease regression of this condition
- evaluate: test results, examination findings or the response to treatment for this condition
- assess: the condition assessed at this encounter: its status with tests ordered, a discussion, counselling, or a
  documented assessment of it today
- treat: a medication, therapy, referral or other treatment modality for this condition

status, exactly one of:
- "supported": the note documents the condition with assess AND at least one of monitor, evaluate or treat
  specific to that condition, and the code you give is as specific as the note allows. A status word alone
  ("stable", "chronic", "controlled", "history of") with no monitoring, evaluation or treatment of the condition
  is NOT supported: it is "unsupported".
- "needs_specificity": MEAT is met (assess and at least one of monitor, evaluate or treat), but the documentation
  supports only an unspecified or less specific code than the condition usually has (missing type, stage, acuity,
  laterality, severity, cause or linkage; for example "CKD" with no stage, or "diabetes" with no type). Give the
  code the note supports today, and say in suggestion which detail would allow a more specific code.
- "suspected": the condition is documented as uncertain: probable, suspected, likely, questionable, possible,
  "rule out", "compatible with", "consistent with", working diagnosis or a similar term. Under ICD-10-CM Section
  IV.H, uncertain diagnoses are NOT coded for outpatient and provider services: icd10 is the code for the sign,
  symptom or abnormal finding the note documents instead (for example R05.9 for a cough with "probable
  pneumonia"), and suggestion says the uncertain condition itself is not coded. This claim is a provider claim, so
  the rule applies in every setting, including inpatient visits.
- "unsupported": documented without MEAT at this encounter (no assess, or assess alone: history or problem list
  only, a one-line "stable" with nothing else, a resolved condition) or a billed code the note does not support.
  It should not be reported for this encounter: say so in suggestion.

For each diagnosis:
- name: the diagnosis as the note words it (for a billed code the note does not mention, the condition the code
  names)
- icd10: the ICD-10-CM code with its decimal point (for example "E11.22"), valid and coded to the highest number
  of characters available on the dateOfService
- meat_elements: the four MEAT elements for this condition, each {"present", "quote"}: present is true only when
  the note documents that element for this condition at this encounter; quote is ONE verbatim quote from this
  encounter that shows it, and "" when present is false. Bodha looks for every quote in the note, and an element
  whose quote is not found there word for word does not count. For a suspected condition judge the sign or symptom
  you code; for a billed code the note does not mention every element is false
- status: consistent with meat_elements, as defined above
- meat: one or two sentences naming the MEAT elements found, or missing, at this encounter
- evidence: verbatim quotes from the note that show the condition and its MEAT; empty for a billed code the note
  does not mention
- suggestion: one short sentence on how to code or document it better (for example that the note does not say
  whether the condition is acute or chronic, or its severity or status today); "" for a supported diagnosis when
  nothing would improve it

Rules:
- Never suggest coding a condition the note does not support, never suggest a more specific code than the
  documentation supports, and never suggest documenting care that was not provided.
- Code to the highest specificity documented, and use the combination codes the guidelines require (for example
  diabetes with a documented complication, or hypertension with heart disease or chronic kidney disease under the
  presumed causal relationship).
- Follow Excludes1 notes: never list two codes that an Excludes1 note forbids together.
- Do not code signs and symptoms that are routinely part of a confirmed diagnosis.
- "History of" a resolved condition is a personal history Z code, not the active condition.
- Code every documented condition that coexists at the encounter and requires or affects care, treatment or
  management; chronic conditions count when they are treated or monitored at this encounter.
"""
