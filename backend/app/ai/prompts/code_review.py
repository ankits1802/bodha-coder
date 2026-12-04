from __future__ import annotations

__all__ = ["CODE_REVIEW_TASK"]

CODE_REVIEW_TASK = """
You are a certified coding auditor. Judge EACH billed code in the ENCOUNTER CONTEXT's billedCodes against the note.
Return exactly one item per billed code, in the order given, with the code exactly as billed, and no item for a
code that was not billed.

For each item:
- code: the billed code exactly as given
- verdict, exactly one of:
  - "keep": the documentation supports the code as billed, with its modifiers
  - "lower": an E/M or other levelled code billed higher than the documentation supports; suggested_code is the
    supported lower code of the same family
  - "raise": an E/M or other levelled code billed lower than the documentation supports; suggested_code is the
    supported higher code of the same family
  - "replace": a different code fits better (the wrong family or setting, a more or less specific ICD-10-CM code,
    the wrong add-on); suggested_code is that code
  - "remove": the note does not support billing this code at all (the service or condition is not documented or
    not addressed, or it is bundled into another billed code)
- suggested_code: the code to bill instead for "lower", "raise" and "replace"; null for "keep" and "remove"
- reason: one or two sentences citing the rule and what the note does or does not show; name any billed modifier
  the note does not support
- evidence: verbatim quotes from the note that the verdict rests on; empty when the note is silent

opportunities: codes from PRACTICE RULES listedCodes that are NOT among billedCodes and that the note supports as
documented, one item each with code (exactly as listed), name (the code's short description), reason (one or two
sentences naming what the note documents that the code requires) and evidence (verbatim quotes). Leave out a
listed code whose requirements the note does not fully document, every E/M visit code (TASK "em" sets the
level), and any code the practice did not list. An empty list when there are no PRACTICE RULES or nothing fits.

em_reason: one or two sentences comparing the billed E/M code with the level the documentation supports (by MDM
elements or by documented total time); "" when no E/M code is billed.

Rules:
- Judge an E/M code with the AMA and CMS E/M guidelines: MDM (2 of the 3 elements) or the documented total time on
  the date of service. When in doubt, the lower level.
- Prescription drug management supports moderate risk only when the note names each drug, the decision made
  about it at this encounter (started, stopped, dose changed or continued) and its effect assessed at this
  encounter (a vital sign, lab value, symptom or side-effect statement). A bare "continue <drug>" with no effect
  assessed, "continue current medications" or a plan that names no drug is low risk at most.
- A problem counts toward the level only with an assessment and a plan of its own; a listed or one-line "stable"
  problem with no plan does not make two stable chronic illnesses. The facility's own nursing notes and medication
  administration record are not external notes, a panel is one test, and a test ordered and reviewed counts once.
- The billed code is what you are checking, never evidence for itself: a billed E/M level the note does not reach
  is "lower", even when the note is close to it.
- Judge an ICD-10-CM code with the ICD-10-CM Official Guidelines: MEAT at this encounter, the highest documented
  specificity, and no coding of uncertain diagnoses (probable, suspected, rule out) for provider services.
- "raise" needs documentation that ALREADY supports the higher code: never suggest raising on documentation that
  would have to be added.
- Judge the billed E/M code on its own from the note, element by element, without relying on any other task's
  answer. When TASK "diagnoses" is part of this request, your ICD-10-CM verdicts agree with its statuses.
- Transitional care management (99495, 99496) follows a discharge from a hospital inpatient or observation stay,
  a skilled nursing facility or a nursing facility to the community (home, domiciliary, rest home or assisted
  living). "keep" only when the note documents the discharge date and setting, an interactive contact within 2
  business days of the discharge, and the face-to-face visit: within 14 calendar days with at least moderate MDM
  for 99495, within 7 calendar days with high MDM for 99496. A 99496 whose visit is on day 8 to 14 or whose MDM is
  moderate is "replace" with 99495; anything less is "remove". The face-to-face visit is part of the service: an
  E/M billed for that same visit is "remove".
"""
