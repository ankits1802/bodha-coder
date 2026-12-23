# 0161 Choices, approvals and clearances follow the reading they were made on

Date: 2026-12-22

Amends [0066](0066-ask-for-addendum-and-questions-first.md).

## Context

A note is read again after a signed addendum, a replaced document, a visit type change or a payer change. A coder's
choice was stored by the suggestion's key only (`em`, `dx:I10`), so a choice carried over to whatever the next reading
suggested under the same key. An approval named the note, not the claim on the screen, and compliance's clearance had
no end.

## Decision

- **A choice stands for the change it was made on.** `standing_choices.standing_decisions` keeps a choice from an
  earlier reading only when that reading's suggestion proposed the same change: kind, action, default, codes, units,
  modifier and the raise it waits for. New wording or quotes do not end it. Choices on questions and guidance carry
  over by key as before. Every choice stays in the history.
- **Hand-linked diagnoses** made before a replaced document do not apply to the new one.
- **An approval names the claim it was given for.** The note view returns `claim_version`, a digest of the reading and
  the claim's codes, modifiers and units. Approve and the compliance decision send it back, and a claim that has
  changed is refused with 409. Saved choices send the reading's id, and approving several notes sends each row's
  reading and passes over a note read again since. The fields are optional, so a screen opened before a release works.
- **A clearance covers what compliance saw.** `notes.compliance_cleared_analysis_id` (migration 0076) names the
  reading. It holds for that reading, for a reading after the signed addendum unless that finds a new large level gap,
  and for a later reading that brings no new reason. A replaced document ends it. When the provider does not answer,
  or the request is cancelled, the note returns to compliance with its flag.
- **A billed-lower round records the visit choice it relied on** when the coder made none, so the approved record
  says why the level stayed.

## Consequences

- A coder may be asked again about a code after a new reading, and only when the suggestion is a different one.
- A clearance given before this migration is kept for a returned note and for one waiting on compliance's own request.
  Otherwise it no longer counts, and the note goes to compliance if a reason remains.

Amended by [0178](0178-a-visit-level-choice-holds-until-the-note-is-read-again.md): compliance's Confirm records `accept` on the visit, and an edit of the billed codes keeps a clearance.
