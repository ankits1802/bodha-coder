# 0093 Provider answers in the records and Insights, round agreement on Quality, and Remind all

Date: 2026-12-06

Context: [0088](0088-colour-groups-sampling-and-provider-level-steps.md) gave the provider new answers on a
visit level (Accept the lower code or Add an addendum; Approve or Keep a raise) and added sampled rounds, but
the records kept the old words: the defense packet's decision history left out every new access-log action
(the visit-level request, the four answers, the reopening after an answer, the provider not asked for want of
contact, the automatic addendum request, the sample check), its provider statements and the certificates
showed `accept` or `keep` as raw words, and the signing route told a provider to "confirm or disagree".
Insights counted only kept levels, while the product team's item 24 asks how often each provider goes against
the recommendation. Quality had no view of how often sampled checks found Bodha right. Plan 6e and the meeting
asked that notes waiting on a provider be followed up within 24 to 48 hours, which meant reminding notes one by
one. The claim checks still read "Likely downcode, document MDM", which names a payer action Bodha only
predicts.

## Choice

- **Records.** `defense_packet.HISTORY_ACTIONS` lists the new actions word for word as the services write them,
  and an action starting with `approved in round` counts too (`HISTORY_PREFIXES`), next to the plain `approved`
  a round approval writes today with its `round <id>` basis. The old actions stay for older notes.
  `defense_record_layout.ANSWER_WORDS` reads Accepted the lower level, Added an addendum, Approved the higher
  level and Kept the billed level; the certificates read the same table. A visit-level request sent to the
  addendum form is refused with "answer the visit level question with its own choices instead".
- **Item 24.** `provider_month` counts, per provider and month of the date of service, the notes (not voided)
  with a visit-level statement of each answer: `accepted_lower`, `added_addendum`, `approved_higher`,
  `kept_billed`. A note can count twice when an addendum was followed by an accepted level, because both
  happened. The Insights table shows them after Billed too low under those plain words; with fourteen columns it
  scrolls in its panel with the provider's name pinned.
- **Round agreement.** `GET /api/quality/rounds?from=&to=` (compliance and admins) reads `review_rounds` and
  `review_round_notes` only: per group, the rounds drawn in the practice's days, the samples checked (a result
  recorded, by a check or by approving the note), right (`agreed`), not right (`changed`), and the agreement as
  a Wilson 95% interval (`statistics.wilson`). The days default to the 90 to today and may span 366
  (`calendar.day_range`, now shared with the provider-day checks). It sits under the blind audits on Quality,
  where agreement with a person is already shown.
- **Remind all.** `GET /api/notes?long_wait=true` keeps notes with an open, unexpired request whose first email
  (the `asked` message) is more than 48 hours old; the queue offers it as Asked: More than 2 days in Waiting on
  provider only. `POST /api/notes/remind {note_ids}` reuses the single reminder: each note's oldest open
  request, the 24-hour gap since the last message, and per provider one message carrying every due request
  (with any unsent ones), as [0082](0082-provider-requests-that-respect-the-provider.md) bundles them. It checks
  every note and the compliance sender rule before sending anything, locks and commits provider by provider,
  writes `reminded provider` per note, never extends a deadline, and answers `{reminded, skipped}`.
- **Item 12.** The claim check reads "Payor may lower the level; document MDM". Remittance's Downcoded stays: it
  is what the payer did.

## Follows

- Amends [0088](0088-colour-groups-sampling-and-provider-level-steps.md) (Insights counts all four answers;
  Kept the lower level is now Kept the billed level), [0069](0069-providers-by-month.md) (four more columns),
  [0082](0082-provider-requests-that-respect-the-provider.md) (bulk reminders) and
  [0019](0019-ncci-edits-and-payer-rules.md) (the flag's words).
- No migration: every figure is read from existing tables.
- A failed send for one provider stops the bulk reminder after the providers already committed; sending again
  skips those within the day.

Amended by [0098](0098-today-checks-and-least-certain-samples.md): the long-wait definition is shared with Today, the morning email and the escalation.
