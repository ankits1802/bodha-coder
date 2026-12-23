# 0088 Colour groups, sampled approval, and the provider's two choices on a visit level

Date: 2026-12-05

Context: in the 5 December meeting the practice's physicians and the owner set the review workflow. Every
note falls in one of three groups by its visit level: the level is correct, the provider billed lower than
the note supports, or billed higher. A coder should not read every correct note: Bodha picks a random
share the admin sets, a coder checks those, and one click approves the rest. Billed-lower notes are sampled
the same way, and asking the provider to approve the higher level is the practice's choice. A billed-higher
note goes to the provider, who either accepts the lower code or adds an addendum; there is no override. The
owner asked Bodha to make the remaining choices, and the product team's workflow chart added gaps to close
(a minimum sample, risk picks, a pass mark, a deadline, a cap on re-checks, and counting kept levels).

## Choice

- **Groups.** `notes.level_group` (migration 0035) is set with the lane by `placement.refresh_placement`
  from the visit-level finding (`routing.level_group`): `keep` is `level_correct` (green), `raise`, `add`
  and a swap that pays more are `billed_lower` (orange), `lower` and other swaps are `billed_higher` (red); a note without a confirmed visit
  level has none. `notes.sampleable` says the note needs nothing but that level: green notes waiting as a
  match, and orange notes whose only change is the raise, with no open question, flag, return or
  compliance hold. Existing notes are backfilled from their current visit-level suggestion. The queue
  filters by group (`?group=`), every row and Today carry the colour. Lanes stay as they are.
- **Sampled rounds.** Admins set `practices.sample_percent_correct` (default 5), `sample_percent_lower`
  (default 10) and the pass mark `sample_pass_percent` (default 95, 50 to 100) under Features. A coder,
  compliance or an admin draws a round for a group (`POST /api/rounds`): every sampleable ready note of the
  group not in an open round joins it, tied to the reading Bodha placed it from. The sample is `max(5, ceil(n × percent / 100))` notes (all of them
  when fewer), drawn at random with a stored seed (as 0020 does), spread across billed visit codes in
  proportion (largest remainder) with at least one from each code that has five or more notes, plus risk
  picks: one note of each top visit level in the round (99215, 99310 and the like) and one note of each
  provider with fewer than 20 approved notes. Sampled notes are assigned in turn to the practice's coders
  (the person drawing when there are none). A person marks each sampled note **Bodha is right** or **Not
  right**, in the round panel or on the note; approving a sampled note directly counts as right when
  every choice stayed Bodha's. A note marked not right leaves the round for one-by-one review. When every
  sample is checked: at or above the pass mark the round is approvable; below it, when a second draw of
  the same size from the rest could still bring the round to the pass mark, it is drawn once; otherwise,
  or still below, the round ends and its notes are reviewed one by one. A reading that missed or whose
  round ended is not sampled again; Bodha reading the note anew makes it eligible. **Approve N notes**
  approves the round 200 notes at a time, each note locked and approved through the normal approval with
  the person's signature, recorded in the access log as approved in round N with the statement "I approve
  this claim in a review round whose random sample I checked and found right"; notes no longer ready or
  sampleable are skipped and stay for one-by-one review, and the panel says how many were approved, how
  many were left and whether more remain. Two people drawing at once get one round and a conflict. One
  open round per group. At 0% there are no rounds.
- **Billed higher (red).** Never sampled or approved in bulk. With `practices.ask_lower_acceptance` (on by
  default, admins may turn it off) approving at the lower level asks the provider, with the claim held:
  **Accept 99308**, or **Add an addendum**, which reopens the note and sends the visit level's gap questions
  (0079) as an ordinary request, so the addendum is answered and signed as today and Bodha reads the note
  again. After one addendum the provider can only accept the lower level; anything further is the coder's.
  An unanswered request expires after the usual 3 days with the daily reminder, and the claim then bills
  at the level the coder approved. A provider with no email or phone on file is not asked; the access log
  says so and the claim goes on. A coder may still keep the billed level with a reason, and compliance
  keeps its own pair. **Disagree** is gone. Test fixtures turn the switch off directly; dedicated tests
  cover it on.
- **Billed lower (orange).** Kept at the billed code unless someone accepts the higher one (0078). With
  `practices.ask_raise_approval` (the renamed `confirm_level_changes`, off by default) approving a higher
  level asks the provider, with the claim held: **Approve 99309** or **Keep 99308**. Keep reopens the note for
  the coder; an unanswered or cancelled request reopens it too, so a higher level is never billed without
  the provider. Approving a round with the switch on skips notes whose provider cannot be reached.
  With the switch on, approving an orange round accepts the higher level for each note and asks each
  provider; with it off, the round approves at the billed codes. Insights counts each provider's kept
  levels (**Kept the lower level**) for education and revenue reports.
- `hold_until_confirmed` is dropped: a level waiting on the provider is always held, and only an open
  request holds (an expired one no longer does, except requests from before this change, which carry no
  direction). The direction and whether an addendum was used are stored in the request's question and
  never shown to anyone (`addenda.shown_questions`).
- **Item 10.** The claim bar says when approving will ask the provider, and on what.
- **Words.** "Level correct", "Billed lower" and "Billed higher" until the practice's counsel advises;
  nothing sent to a provider names a group.

## Follows

- Amends 0078 (raises stay at the billed code unless accepted; the provider step for them is optional),
  0079 (the visit-level confirmation becomes the provider's two choices), 0082 (a level request is
  answered with the new choices) and 0084 (Today counts the groups).
- The billed-higher path is coder first, as the meeting set it; the product team's chart sends it to the
  provider first. Switching would mean asking on placement instead of on approval.
- Diagnoses keep their present flow: a coder accepts or keeps each change and may ask the provider.
- Rounds and their notes are work records: the practice purge deletes them (`bodha_purge_practice`).

## Amended 2026-12-06: review findings on rounds and the provider's level steps

A review found gaps between this decision and the code; each is closed as follows.

- **The level asked about is read from the billed codes as uploaded.** A coder who edited 99213 to 99214
  made the note green and approvable without the provider. `level_changes.level_request` now compares the
  approved visit code with the snapshot's `billed_original`, and reads the direction from the visit-level
  finding only when it speaks of that original code (else from the E/M ladder). A note whose billed codes
  were edited is never sampleable.
- **Only a person's single approval checks a sample.** Approving notes together (`approve_many`) and auto
  approval leave out notes in a live round and notes whose reading is closed (missed, skipped or in an
  ended round), so a round cannot pass itself and an ended round's notes are reviewed one by one. The
  signed round statement says "whose random sample I checked" only when the approver checked one;
  otherwise "whose random sample was checked and found right".
- **Leaving a round.** A sampled note leaves with "not right" only when its coder departed from Bodha
  (`override_reasons.agrees_with_bodha`: accepting Bodha's higher level agrees). A note that moves for
  another reason, or whose reading is no longer the one drawn, leaves without a result and another note of
  the round is sampled in its place; the pass mark counts checked samples only.
- **A round always finishes.** Approve N takes the next 200 notes; a note that can no longer be approved
  together (or whose provider cannot be reached when the higher level needs the provider) is released at
  once as `skipped` (`review_round_notes.skipped`, migration 0037), so the next click moves on, the panel's
  counts are what was released, and a skipped reading is not drawn again until Bodha reads the note anew.
  The button says "Approve next 200 of N" when one click approves part; the panel says when the last round
  ended.
- **No provider means no question, never an error mid-round.** `provider_channels.reachable_channel`
  answers whether a message can go (a text-preferring provider without an email while texts cannot be sent
  has none). A lower level then goes on with the access-log line; a higher level is refused for a single
  note, because a higher level is never billed without the provider, and skipped in a round. Note detail
  carries `provider.reachable` so the claim bar promises no question.
- **One message per provider for a round.** A round approval creates the level requests and sends one
  bundled message per provider after its page.
- **Keep is binding.** The provider's Keep records a `keep` decision on the visit level with
  `actor_role` `provider` (`decisions.actor_id` may be empty only for a provider, migration 0037), so
  approving again bills the billed level. A coder who accepts the higher level again asks the provider
  again; nothing asks without a coder's deliberate choice, so there is no loop.
- **Locks.** Every path takes the note before its round, and a round step never waits on another note:
  ending a round no longer touches notes (the closed reading is a query, `round_members.reading_closed`),
  and sample assignment skips notes locked elsewhere. Membership is loaded afresh after the round is locked.
- **Closing a practice** cancels each open request through `level_followups.cancel_open_request`, the same
  path as a coder's cancel, so a raised claim is reopened rather than left approved and unheld.
- **The daily draw.** From 07:00 to 08:00 practice time the worker draws a round of each sampled group,
  once a day, when sampling is on, no round is open and at least 5 notes wait; the round has no drawer and
  the activity entry ends "drawn automatically".
- **Migration 0037** backfills `level_group` as `routing.level_group` defines it (an add or a swap that pays
  more is billed lower), makes ready orange notes whose only change is the raise sampleable (conservatively:
  any other change, question, departing decision, edit, provider keep or closed reading keeps a note out),
  holds the level requests still open from before 0035, marks the unapproved notes of approved rounds as
  skipped, and makes a round note's result and checker and a round's approver written once
  (`bodha_write_once`). 0035 has run in production and is not edited; 0037's downgrade refuses while
  providers have answered with the new choices, which 0035's downgrade could not keep.
- Before release (6 December): Bodha never auto-approves a note whose billed codes were edited, so an edit up
  to the level Bodha found cannot bill a higher level without the provider; migration 0037 keeps copied-text
  and repeat-visit notes out of its sampleable backfill, skips the legacy-hold backfill (an old lower-level
  request must not hold a claim with no end), runs its backfills before touching `decisions` under a 30 s
  lock timeout, and refuses a downgrade only while a decision has no person; one practice failing its daily
  draw no longer stops the others.

Amended by [0098](0098-today-checks-and-least-certain-samples.md): a round also samples the notes where Bodha's reading is least certain, capped at a fifth of the random sample and at 5; Today shows the samples to check.

Amended by [0103](0103-small-items-of-6-december.md): the gap questions sent after **Add an addendum** are recorded as sent by Bodha, following the level request (migration 0042); they still answer to the person who sent the level request.

Amended by [0107](0107-batch-void-sample-presets-and-window-rows.md): the two sample shares are chosen on Features as 2%, 5%, 10% or Other (a number field); the pass mark stays a number field and the API is unchanged.

Amended by [0106](0106-whats-missing-for-the-provider.md): a lower level named in `level_changes.ACCEPT_ONLY_LEVEL_CHANGES` (99310 supported as 99309) offers only **Accept 99309**, and an addendum answer to it is refused; the provider page draws the levels as a ladder.

Amended by [0116](0116-project-notes-through-review.md): a round belongs to regular work or to one bulk audit project (`review_rounds.project_id`); one open round per practice, project and group; a project's billed-lower round audits at Bodha's level and asks no provider; Today, Insights and the daily draw count regular rounds only.

Amended by [0178](0178-a-visit-level-choice-holds-until-the-note-is-read-again.md): a round at the higher level leaves out a note whose coder chose Keep, the provider's Keep restores the billed visit
code, and a sample whose coder later departs counts as not right.
