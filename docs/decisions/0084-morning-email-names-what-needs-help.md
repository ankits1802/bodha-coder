# 0084 The morning email names what needs an admin's help

Date: 2026-12-04

Context: the owner asked that a practice's admin get an email every day when anything needs their help. The
07:00 daily summary (0015) gave every note reader the same lane counts, and only to people who kept it on; a
separate hourly email told admins about provider questions unanswered for 48 hours (0017). Nothing told an
admin about a note nobody had picked up, a note Bodha could not read, a compliance case past due, refused
emailed notes, a failed EHR pull or a payment, plan, rejected-claim or join notice waiting in their Inbox.

## Choice

- **One morning email per person, per practice, at 07:00 practice time.** It opens with **Needs your help**
  when the reader's role has something waiting, followed by the summary for people who keep the summary on.
  The subject is "Needs your help at {practice}" when the help section is there, "Daily summary for
  {practice}" otherwise.
- **What needs help** (`services.attention.ATTENTION_ITEMS`), each a count with a link, never a patient
  detail:

  | Item | Counted | Who |
  |---|---|---|
  | Provider questions with no answer after 48 hours | requests `sent` whose provider was told 48 hours or more ago (`notify_at`, else when written), link still live | admin |
  | Provider requests that expired in the last day | requests `expired` whose deadline passed in the last 24 hours | admin |
  | Notes due within 24 hours with no one assigned | open notes, not waiting on a provider, unassigned, due within 24 hours | admin |
  | Notes Bodha could not read | notes with status `failed` | admin |
  | Compliance cases past their due time | open notes in the compliance lane past `due_at` | admin, compliance |
  | New copied-text patterns in the last day | `copied_text.count_new_patterns` since 24 hours ago (0083) | admin, compliance |
  | Emailed notes refused in the last day | `intake_messages` refused in the last 24 hours | admin |
  | EHR pulls that failed in the last day | `ehr_pull_runs` failed in the last 24 hours | admin |
  | Invites that expired before the person joined | live `invited` memberships whose person's latest invite link has expired, until the invite is sent again or removed (added by [0086](0086-organization-only-sign-in.md)) | admin |
  | Payment, plan, rejected claim and join notices | the reader's unread Inbox items of those kinds | admin |

- **Help is not optional; the summary is.** An admin or compliance reader with the summary turned off
  still gets the email on a day something needs them, with only the help section. Other roles get nothing
  when the summary is off.
- **The 48-hour escalation email is folded in.** The hourly `escalate_unanswered` job and its email are
  gone; when the morning email reaches at least one admin with unanswered questions, those requests get
  `escalated_at` and `provider requests escalated` is recorded with the count, as before.

## Consequences

- An admin gets at most one email a day about the practice's work, instead of a summary plus escalations.
- Unanswered questions now reach admins at the next 07:00 after 48 hours, not within the hour.
- Copied-text patterns (0083) are in the list for admins and compliance.

Amends [0015](0015-assignment-digests-and-provider-switch.md) (who gets the morning email and what it says)
and [0017](0017-remittance-intake-query-governance.md) (escalation).

Amended by [0088](0088-colour-groups-sampling-and-provider-level-steps.md): Today and the queue count the colour groups.

Amended by [0098](0098-today-checks-and-least-certain-samples.md): the provider item counts notes waiting more than 2 days from the first email, linking to that view; samples to check join the help items; admins' summary adds the week's level correct share.

Amended by [0100](0100-notes-from-outside-ai-tools.md): notes with signs of an outside AI tool are in the list for admins and
compliance.
