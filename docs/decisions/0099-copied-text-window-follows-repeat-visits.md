# 0099 The copied-text window follows the longest repeat-visit window

Date: 2026-12-06

Context: [0083](0083-copied-text-across-notes.md) counts copied text within 60 days (`PATTERN_WINDOW_DAYS`).
[0091](0091-repeat-visit-windows.md) lets each practice check repeat visits over windows of up to 365 days, and its
amended section "Not changed: the copied-text window" left the 60 days alone because they are shared by the note's
copied-text signals, Compliance → Copied text and its month list, Providers by month and the E/M engine's
templated-time check. A practice that looks for the same patient seen again over 90 or 120 days needs the same
reach for a plan pasted across those visits and patients. The owner asked for the window to follow.

## Choice

- **The window.** A practice's copied-text window is the longer of 60 days (`BASE_WINDOW_DAYS`) and its longest
  repeat-visit window, capped at the 180 days passage rows are kept (`passage_index.PASSAGE_RETENTION_DAYS`):
  `services.copied_text_window.copied_text_days(settings)`, answered for a practice by
  `practice_window_days(db, practice_id)`. A practice with no saved value gets 90 days (its default
  10 visits in 90 days); one that removed every window, or whose longest window is 60 days or fewer, keeps 60;
  a 365-day window gives 180. Specialties not checked and hospital rounds do not change it: the window belongs
  to the practice, not to a provider or a place. As before, a window of N days holds the visit's date and the
  N days before it (60 days before 28 Nov is 29 Sep; 90 days before it is 30 Aug).
- **One function, every consumer.** `PATTERN_WINDOW_DAYS` is gone and no consumer keeps a number of its own.
  The note's signals take `window_days` (`note_signals(..., window_days=)`, and the provider's passages read for
  them), so the E/M engine's `is_templated_time` and the backfill's crossings follow too; Compliance → Copied
  text reads dates of service from the window before the month through its end; Providers by month counts
  with the same list (`copied_text_counts`).
- **On screen.** Copied text on Compliance shows "90-day window" beside the Month menu, from `window_days` on
  `GET /api/compliance/copied-text`. Settings → Setup → Features → Repeat visits shows a **Copied text window**
  row with its days, from `copied_text_days` on `GET` and `PUT /api/practice/repeat-visits`. The stored setting
  is unchanged (version 2, no new key); the days are derived on every read, so no migration.
- **Findings already raised keep their counts.** A copied-text finding is part of its read's record (0083) and
  suggestions are append-only: it keeps the notes, patients and first date it counted, and its detail now
  records `window_days`. Every read, read again or billed-code edit after a change uses the practice's window
  at that moment.
- **Saving the repeat-visit settings derives only repeat visits again.** The save still derives the
  repeat-visit finding of the practice's `ready` notes (0091). It does not derive copied-text findings again:
  the templated-time check feeds the visit-level finding, so deriving copied text again would mean rebuilding
  the visit level of every waiting note from its stored report, far more than a settings save should do; the
  live views (Copied text, its month list and Providers by month) follow the new window as soon as they are
  opened; and every later read or edit uses it. A cluster's `flagged_at` (the morning email's new patterns) is
  set by the read that first crosses a threshold, so a longer window flags a pattern when the next note
  holding it is read, not at the save.

## What follows

- Practices on the default settings count copied text over 90 days instead of 60 from their next read, and
  Copied text lists passages used from 90 days before the month. This is the effect of following the default
  90-day repeat window, so the default is not treated specially.
- A practice that shortens its windows keeps findings raised under the longer window on notes still waiting;
  they hold those notes from auto-approval and sampling (0091) until the note is read again or its billed codes
  are edited. A practice that lengthens them sees new findings only on notes read or edited afterwards.
- One more lookup per copied-text check: the practice row, already in the session on a read. The member query
  stays bounded by the provider-and-date index, now over up to 180 days instead of 60.
- Amends [0083](0083-copied-text-across-notes.md) (the 60-day window in Signals and Where it shows) and
  [0091](0091-repeat-visit-windows.md) (its "Not changed: the copied-text window").
