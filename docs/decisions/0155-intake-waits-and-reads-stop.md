# 0155 Intake waits for what can be cured, and reads stop with the practice

Date: 2026-12-22

Amends [0060](0060-ehr-connection-over-fhir.md), [0101](0101-large-uploads.md),
[0135](0135-gemini-reads-upload-fields.md), [0148](0148-storage-errors-locks-ehr-pull-and-release-notes.md) and
[0149](0149-model-fixes-after-the-december-audit.md).

## Decision

- **A storage failure is not a refusal.** Email, folder and EHR intake add a message's or a group's notes in one
  savepoint. When file storage does not answer, nothing is kept or refused and the item is tried again.
- **Curable EHR refusals.** A document refused as `no_provider`, `no_place`, `attachment_unavailable` or
  `upload_refused` is asked for again by its id, at most 50 a run, once a provider, the intake settings or the
  connection was saved after the run that refused it. Each new outcome is a new `ehr_documents` row. Saving the
  connection again is how an admin asks for refused documents.
- **A crowded EHR period.** A window that needs more than 20 pages is read again at half its width, down to a minute,
  and widens again when pages are few.
- **Mailed files** are placed by names the quote holds: the provider's surname or NPI (and the first name when two
  share a surname), the place's code or name, the payer's name. Common short forms count, so SNF and BCBS are names.
  Otherwise the provider is refused as before, and the place and payer fall back.
- **Reads** are claimed only for a practice on trial or active, and the queue figure counts only those. They wait while
  a practice is blocked or ended and go on if it returns. Closing a practice also supersedes the reads running, whose
  answers are dropped. A read taken back keeps its spend.
- **Scans.** When one group of pages fails, the others stop. Pages no answer could be read for are recorded as
  `pages_not_read` in the analysis context.
- **Jobs.** Reminders, provider messages, daily summaries and folder intake handle each request, provider or practice
  apart: one failure is logged and the rest go on, then the job reports the first error (`core.each.each_apart`).
- **Responses.** File storage not answering never counts toward the three tries of a clearinghouse response.
- **Evaluations** send the PDF, the practice's rules and its project's rule questions as a live read does. A storage
  failure is recorded on its case.
- **The defence packet** prints as quotes only words the note holds.
- **The note's fence.** A `clinical_note` tag inside a note is replaced by a bar.

## Consequences

- Evaluation figures from before this record describe a slightly smaller prompt.
