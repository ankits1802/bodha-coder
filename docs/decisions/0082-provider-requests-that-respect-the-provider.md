# 0082 Provider requests that respect the provider

Date: 2026-12-04

Context: an audit of Ask for addendum from the provider's side found that every reminder rotated the link
so the earlier one stopped working, and an answered, cancelled or expired link still asked for a code and
then showed "this link is no longer valid". A provider with five notes got one email per note at once and
two reminders each (about fifteen emails in 36 hours, plus a code email per open), each "Questions from
{practice}" from "Bodha Assure" with one sentence and a button, which reads like phishing. The session
lasted 30 minutes and expiring lost the answers and the signature. Each note was answered, signed and
attested on its own behind an Other requests switcher, headed "Seen {date}". On the sender's side an
expired request blocked asking the same questions again while Remind worked only on open requests;
nobody saw the deadline, the reminders sent or whether the link was opened; compliance could ask but
neither remind nor cancel; a manual Remind silently extended the deadline by 72 hours, without limit;
cancelling told the provider nothing. The addendum read the full question wording followed by "Yes.",
and the provider could not word it. Edited Bodha questions skipped the money and code checks, only 99xxx
codes were blocked, and suspected diagnoses were offered Yes or No against the CDI prompt's own rule.

## Choice

- **Stable links.** A link belongs to a message, not to a request: `provider_messages` keeps the SHA-256
  of each message's token (never the token) and `provider_message_requests` the requests it named with a
  role (`asked`, `reminder`, `withdrawn`). A reminder is a new message with a new link; earlier links keep
  working. Existing requests became one message each (the message id is the request id) so links already
  in inboxes still open. `POST /api/respond/open` says at once, without a code, whether the link's
  requests are closed: Answered on, Cancelled by the practice on (`cancelled_at`, new), Expired on. A link
  with an answered request may still be verified, to see what was signed. Codes live on the message.
- **One email a day per provider and practice.** A request that holds the claim is sent at once, together
  with any unsent open requests of the same provider at the practice; the others get `notify_at` at the
  next 09:00 in the practice's time zone. From 09:00 the worker sends each provider with open requests one
  message: the requests now due, and a reminder for those last emailed before that local day. A
  per-provider advisory lock keeps the at-once send and the morning run from both sending. The deadline
  stays `ADDENDUM_LINK_HOURS` (72), so a request gets at most three reminders; escalation to admins after
  48 hours is unchanged.
- **The message.** From "{Practice} via Bodha Assure" on `MAIL_FROM`'s address, Reply-To the asker (the
  practice has no contact email field; Setup's practice details hold a phone, which the email gives when
  present). Subject "3 visit notes need your answers - Sunrise SNF", greeting by name, who asked with
  their role, the count of notes and questions with an estimate of a minute each, the earliest deadline,
  what happens, the button, withdrawn requests, the practice's contact, why the provider received it, and
  a footer the HTML draws small after a `--` line. Never a patient name, age, date of service or clinical
  detail. Texts stay off until set up ([0030](0030-texts-only-when-set-up.md)) and carry the practice, the
  count, the deadline, the link and "Reply STOP to opt out.".
- **Signing in.** A session is for the provider, the practice and the link it came from
  (`sub`, `prc`, `lnk`), lasts `PROVIDER_SESSION_MINUTES` (now 120) and is renewed by the page while the
  provider works. After a code the provider may remember the device for `PROVIDER_DEVICE_DAYS` (30): a
  random token in an HttpOnly, SameSite=Lax cookie on `/api/respond`, stored hashed in `provider_devices`
  with the provider, practice, address and device, revocable from the page, and every use logged.
  Answers and wording are saved as the provider works in `addendum_drafts`, one row per request, never
  part of the record and removed when signed, so an expired session returns to the same answers.
- **One sitting.** After verifying, the provider sees every open request at that practice (and the link's
  answered ones), each headed "Visit {date}", answers each, reviews each preview and signs once. Each
  addendum is still its own record: one provider statement and one KMS-sealed signing event per request
  ([0040](0040-e-signatures-and-sealed-records.md)), one note text revision per note. The switcher and its
  routes are gone.
- **The addendum.** "Late entry by {name, credential} on {signed day} for the visit of {date of service}:"
  then one statement per question: its topic (the diagnosis name for a diagnosis question, otherwise the
  question's last sentence without "Please clarify" and the like), a colon, and the provider's answer as
  one sentence, so no full stop doubles. The provider sees the full text and may rewrite the statements;
  the text built from the answers is kept as `built_text`, the provider's wording becomes the addendum, and
  `edited addendum wording` is logged as the provider's.
- **Sender's side.** The request shows its deadline, when it will be or was emailed, the reminders sent
  and the last one, and whether the link was opened and verified. Remind sends at most once per 24 hours
  after the last message (409 with the times) and may extend the deadline once by 48 hours, shown.
  Compliance may remind and cancel the requests it sent (`REQUEST_MANAGERS`, checked again in the
  service). An expired request no longer blocks the same questions; Ask again sends them as a new
  request. The asker is emailed, PHI-free with a link, when the provider answers or a request expires,
  unless they turn it off (`users.notify_request_updates`, default on, beside the daily summary).
- **Neutrality.** The money and code checks apply to written questions and to edited Bodha questions:
  CPT (five digits, or four with F, T or U), HCPCS Level II (a letter A to V and four digits) and
  ICD-10-CM (a letter, a digit, a digit or A or B, then an optional extension), except B12 and T10 to T12,
  which name a vitamin and vertebrae far more often than codes. A suspected diagnosis without the model's
  options is offered Confirmed, Ruled out, Clinically undetermined and Other; Ruled out counts as not
  agreeing, like No.
- **Context.** A written question may carry a quote of the note (a finding's evidence or text the asker
  selected), refused unless it is in the note's current text. Bodha's queries carry the note section the
  model named (`targetSection`), shown as "Belongs in".

## Consequences

- Migration 0033 (down from 0032) adds the four tables, moves the token and code columns of
  `addendum_requests` to the messages, drops `remind_at`, adds `built_text`, `notify_at`, `link_opened_at`,
  `verified_at`, `extended_at` and `cancelled_at`, extends the write-once guard to `built_text` and
  `notify_at`, adds `users.notify_request_updates`, and purges the new rows before the requests. A
  downgrade refuses once new-style messages, devices or drafts exist.
- `POST /api/respond` now signs a set (`items`); `GET /api/respond` lists the session's requests;
  `/others`, `/switch` and `/document` gave way to `/open`, `/renew`, `/device/forget`,
  `/requests/{id}/document` and `/requests/{id}/draft`; `/level-change` names its `request_id`.
- A provider whose requests do not hold the claim waits until the morning email. Practices that need an
  answer sooner hold the claim.

Amends [0005](0005-provider-addenda.md) (one link per message that outlives reminders, an addendum worded
as a late entry the provider may edit), [0015](0015-assignment-digests-and-provider-switch.md) (sessions
cover all open requests; the switch is gone) and [0017](0017-remittance-intake-query-governance.md) (an
expired request no longer blocks a repeat).

## Amended 2026-12-05

- A provider session carries `ath`, the moment of the code or remembered-device check, and is never renewed past
  12 hours after it; a stolen or forgotten session no longer lives for as long as someone keeps renewing it.
- A code check locks the message row, so wrong codes sent at once still use up the five attempts.
- Remind and Cancel name the request (`request_id`); a note with two open requests no longer reminds or cancels
  whichever the database returns first.
- Email subjects are kept to one line, so a practice or provider name with a line break cannot add a header or stop
  the morning run.

## Amendment, 2026-12-05: signing twice and closed drafts

- Signing locks each request (`SELECT ... FOR UPDATE`) before it is checked. A request this provider already
  signed at this practice comes back as signed, with its addendum, instead of an error: a double click, a
  retried request or two signs sent at once make one addendum, one sealed signing event and one "provider
  answered" email (`provider_signing.sign_set` returns `SignOutcome(signed, already)`; only `signed` tells
  the askers).
- Draft answers are working rows, never the record: each expiry pass of the worker (every 5 minutes) deletes
  the drafts of requests that are no longer open, whether answered, expired or cancelled
  (`provider_session.drop_closed_drafts`). Signing still deletes its own draft at once.

Amended by [0088](0088-colour-groups-sampling-and-provider-level-steps.md): a level request is answered with the provider's two choices, holds the claim while open, and an expired one releases a lower level or reopens a higher one.

Amended by [0089](0089-provider-accounts.md): a provider with an account is nudged to sign in, with no link token or code, instead of sent a link.

Amended by [0106](0106-whats-missing-for-the-provider.md): the email lists, before the button, each visit numbered without its date with the kinds of things missing and how many ("Visit 1 · 3 things missing: Visit level · Medical necessity · Diagnosis detail"); still never a patient, date of service, diagnosis, code or question.

Amended by [0113](0113-bulk-audit.md): a note read for a bulk audit never gets a request, a message, a reminder or an escalation, and never appears on My notes, the provider's note page or the secure link; `audit_guard` refuses or leaves it out at each point.
