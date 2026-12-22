# 0162 No claim with a known problem is approved unopened

Date: 2026-12-22

Amends [0019](0019-ncci-edits-and-payer-rules.md) and [0020](0020-measured-accuracy-and-earned-autonomy.md).

## Context

The claim checks ran only on the review screen, as advice for the coder reading it. Automatic approval, approving
several notes together and approving a sampled round do not open that screen, so they did not see the checks.

## Decision

- **One set of checks.** `services/claim_problems.py` holds them. The screen shows all of them as before, with no lane
  change. `needs_a_person` answers whether the claim may be approved unopened: not with an NCCI pair that no modifier
  on the claim bypasses, an add-on without its primary, units over the limit, a flag of severity `denial`, an
  Excludes1 pair, or two visit codes. When no NCCI table covers the date, only the other checks count.
- **Where it applies.** Automatic approval, approving several notes, `notes.sampleable`, and each note of a round when
  the round is approved. The note stays in its lane, and a person who opens it may approve it.
- **Diagnoses.** Bodha never approves automatically a note to which it adds a diagnosis, or one with a billed
  diagnosis whose evidence was not verified in the note.
- **A restored note.** An approved note that is restored while another note holds the same visit returns to review.

## Consequences

- Fewer notes are approved automatically, by design. The measure that earns automatic approval is unchanged.
