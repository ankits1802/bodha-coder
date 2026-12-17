# 0151 A verified total time may raise a visit one level

Date: 2026-12-17

## Context

[0078](0078-evidence-locked-visit-levels.md) suggests a higher level than the billed one only when the verified
decision making reaches it, "never on time alone", because a pasted time statement was the easiest way to
overstate a visit. Since then Bodha has learned to check a time statement on its own:

- the minutes must be stated in the quote, and the quote must be in the note;
- the statement must be a total time for the date of service (`em_evidence.is_total_time`);
- a statement the practice's other patients' notes repeat is not counted (`copied_text.is_templated_time`,
  [0083](0083-copied-text-across-notes.md)).

CPT lets a visit be coded by total time or by decision making, whichever the documentation supports. Blocking
the raise left a visit the note supports by time at the billed level. Gold run c26f6752 showed it: GS-05, a new
patient with a verified total of 32 minutes billed 99202, stayed at 99202 because the decision making that read
was Straightforward, while the reference is 99203.

The owner chose this change on 17 December after the gold run.

## Decision

- A counted total time may raise the visit like the decision making can. The level is still the lowest of the
  reading's own code, the verified evidence (the higher of decision making and counted time) and a lower
  billed-code review verdict, so the reading must reach the level too.
- Every other raise rule stays: no raise with a Critical audit risk, one level above the billed code at most
  (`raise_capped`, with the higher level in `raise_target`), kept at the billed code until the coder accepts it,
  no reason needed to keep it, and a note with a raise is never auto-approved.
- `raise_blocked` is now only `critical_audit_risk`. Readings stored before this change keep `time_only`, and the
  screen still names it for them.
- A prolonged-service add-on (99417, G2212, 99418, G0317) needs the top level of its family, so with a raised visit
  it is valid only if the raise is accepted. Such an add-on follows the raise (`code_additions.follows_raise`): it
  is kept by default like the raise, carries `detail.with_raise` (the raised code) and a sentence saying it goes
  on the claim with the raise, and `routing.claim` leaves it off the claim unless the visit raise is accepted.
  Bodha's suggested claim (`findings.suggested_claim`) accepts both. This also covers a raise on decision making,
  which could put 99214 and 99417 on a claim before.

## Consequences

- More "Billed too low" notes in the coder lane where the time supports one level more; the coder decides each.
- Evaluation runs score the raised level, so a gold case billed below its verified time now scores the level the
  time supports.
- [0078](0078-evidence-locked-visit-levels.md) and [0079](0079-visit-level-card-and-why.md) are amended: a raise
  held back says why as a critical audit risk or more than one level above the billed code.

Amended by [0152](0152-a-raise-and-the-prolonged-code-beside-it.md) (2026-12-17): the reason of a capped raise on
time, a prolonged code already billed beside the lower visit, and agreement when an add-on is accepted with its raise.
