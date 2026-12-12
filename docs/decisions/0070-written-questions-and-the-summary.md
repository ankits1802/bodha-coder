# 0070 Questions the coder writes, and a summary that names the billed and supported codes

Date: 2026-11-30

Context: in the 28 November review Dr A K expected Request Addendum to be there on every note, as on the
old platform, with the coder deciding what the provider is asked. Bodha offered Ask only when the model
had produced questions, so a thin note the model asked nothing about could not go to the provider at all.
He also read the summary's "CDI score 68" while looking for the answer to "what should this be billed
as", and the headline "Bill 99308, not 99309" did not say plainly that 99309 was what the provider billed.

## Choice

- **Ask for addendum is always offered** to whoever may ask on the note (decision 0066 for the compliance
  lane). With Bodha's questions open it stays the primary button; without them Approve is.
- **Written questions.** `AskBody.written` carries up to five questions in the asker's own words, alone or
  with Bodha's. `services.written_questions` trims each one and refuses it when shorter than 3 or longer
  than 1000 characters, when it mentions payment (dollar sign, payment, paid, reimbursement, revenue,
  RVU, fee, charge, money) or when it names a visit code (99xxx): queries stay non-leading and free of
  money wording, the domain rule that already binds the model's questions. A written question is keyed
  `written:` plus 12 hex characters of the SHA-256 of its lower-cased wording, so writing the same question
  twice in one request, or again on the note while the first is open or answered without new
  documentation, is refused by the existing repeat rule.
- **Open answers.** A written question has no quotes and the single option Other, so the existing answer
  rules hold without a new format: the provider's page shows one answer field instead of choices, the
  answer is required, and the addendum line reads the question followed by the answer. Query metrics leave
  written questions out of the agreed share, since an open answer neither agrees nor disagrees.
- **The summary.** The heading reads "Billed 99309, the note supports 99308" when the codes differ and
  "Bill 99308" when they match. The Audit risk figure shows the highest severity with its status dot and,
  with more than one risk, the count ("Critical · 2"). The severity-to-tone table has one home in
  `note-review/findings.ts` for the summary and the rows. The Questions group's own button now reads Ask
  for addendum, like the claim bar.

Amends [0066](0066-ask-for-addendum-and-questions-first.md) (Ask for addendum no longer needs Bodha's
questions).

## Amended 2026-12-13 by [0112](0112-note-review-after-12-december.md)

Ten questions of one's own may go in a request (`MAX_WRITTEN`), since the items of To fix go as written
questions; Ask for addendum is never the primary button, Approve is.
