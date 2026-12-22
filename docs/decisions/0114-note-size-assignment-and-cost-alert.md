# 0114 Note size limits said where they bite, new notes assigned to coders automatically, and costly notes for HQ

Date: 2026-12-13

## Context

Three requests of 13 December.

- **Limits that said nothing.** Bodha refuses a file over `MAX_UPLOAD_MB` (40) as "scan.pdf is larger than 40 MB",
  without the file's size, and a request over `UPLOAD_REQUEST_MB` (100) as a bare 413, which the screen turned into
  "scan.pdf is too large to upload". A password-protected PDF passed page one (`first_page_text` swallows the
  refusal) and failed only when read. Textract reads at most `OCR_PAGE_CAP` (20) scanned pages a document
  ([0096](0096-highlights-on-scanned-pdfs.md)); the rest were counted in `ocr_runs.pages_skipped` and shown nowhere.
  An EHR pull stops at `MAX_DOCUMENTS` (200), `MAX_PAGES` (200 search pages) or `RUN_SECONDS` (600) as `partial`,
  which the report showed as "Continues next pull" with no reason, and an attachment over the limit as "Too large"
  with no size ([0060](0060-ehr-connection-over-fhir.md)).
- **A note too long for the model.** The reader sends the note's whole text in the prompt and the whole PDF beside
  it, with no check on size. Gemini answers an input over its window with a 400; the adapter took that as a schema
  fault, sent it again without the schema, and the note failed as "Gemini rejected generate_content (HTTP 400)". An
  answer stopped at the output limit (`MAX_TOKENS`, likely for a long scan, where the model writes the note out)
  came back as cut-off JSON, every part failed, the top-up failed the same way, and the note was placed as read with
  nothing found.
- **Assignment by hand only.** A note reached a coder only when someone assigned it, apart from the sampled notes of
  a round ([0088](0088-colour-groups-sampling-and-provider-level-steps.md)).
- **Cost per note unseen.** HQ saw spend by practice and provider ([0035](0035-model-spend-per-provider.md)); a
  note read again and again, or one very long note, was visible only as a slightly larger total.

## Choice

### Limits in plain words, where the person meets them

- **Size.** `note_files.check_size` is the one place the size limit is enforced for every channel (preview, upload,
  replace, watched folder, email intake); it now says "scan.pdf is too large: 52 MB, limit 40 MB". Sizes are shown in
  tenths of a megabyte rounded up (`note_files.megabytes`, `formatMegabytes` on the screen), so a file just over
  the limit never reads as the limit. `GET /api/uploads/limits` (`{max_file_mb}`, every uploader) gives the screen
  the limit, because `MAX_UPLOAD_MB` is a setting: a file over it is never sent, its row is Left out with "Too large:
  52 MB, limit 40 MB", and a file of 150 MB no longer travels to be refused as a whole request. Upload complete lists
  the files left out with their reasons in a bad alert (counted past five, like the other lists).
- **Protected or broken PDF.** Page one is read with `note_files.readable_first_page`, which refuses "locked.pdf is
  password protected; save it without a password" (`pdf_text.DocumentProtected`) or "scan.pdf is not a readable
  PDF", so the row is Left out as a protected Word file already was. Intake channels keep taking the file; its
  reading fails with the same reason as before.
- **Scanned pages past the cap.** The cap stays at 20. The words file becomes version 2 with `skipped`, the numbers
  of the scanned pages not read (past the cap, or refused by Textract); version 1 files have no list and are read as
  before. `GET .../document/words` adds `unread` (the run's `pages_skipped`) and `unread_pages`. The shared PDF view
  says under its toolbar "Scanned pages 21–48 not read for highlights" (runs joined, "21–23, 48"), or "28 scanned
  pages not read for highlights" when only the count is known, in note review and on the provider's note page.
- **EHR.** A `too_large` refusal keeps the size the EHR offered in `ehr_documents.file_bytes` (the declared size, or
  the decoded size of inline data; empty when unknown or past a 32-bit integer), the document page answers
  `max_file_mb`, and the report reads "Refused: Too large (52 MB, limit 40 MB)" or "(over the 40 MB limit)". A partial
  run answers `stopped_by` (`documents`, `pages` or `time`) and `stop_limit`, derived in `ehr_views.run_view` from
  the run's counts, and reads "Continues next pull: Stopped at 200 documents". Derived, not stored:
  `ehr_pull_runs.reason` is for failed runs only (`failed_with_reason`), and a new reason would need a migration.
- **Too long to read.** Before the model is called, `reading_limits.refuse_too_long(text, pdf)` counts the PDF's
  pages and estimates the tokens: the text at 4 characters a token, 258 tokens a page (Gemini's documented averages)
  and 50,000 for the prompt (its templates are about 127,000 characters). Over `GEMINI_PDF_PAGES` (1,000, Gemini's
  page limit for a PDF) the note fails as "Too long to read: 1,240 pages, limit 1,000"; over `GEMINI_INPUT_TOKENS`
  (1,048,576) as "Too long to read: about 1,312,000 tokens, limit 1,048,576". Both are settings because
  `GEMINI_MODEL` is. The error is `ai.errors.ModelTooLong`, a `ModelRequestRejected`, so it is permanent: no retry,
  the note fails and note review shows the reason. When the estimate undercounts, Gemini's own refusal is turned
  into the same words by `adapters/gemini_limits.input_too_long` ("Too long to read: 1,234,567 tokens, limit
  1,048,576", built from the numbers, never the provider's text) and is not sent again without the schema. An
  answer stopped at `MAX_TOKENS` raises `ModelTooLong` ("Too long to read: the answer reached the model's output
  limit") instead of failing every part; a top-up cut the same way still fails only its parts.
  Rejected: reading a long note in pieces (a visit level is read from the whole visit); counting tokens with the
  provider before every read (a request per note for a case that almost never happens).
- **Proof.** `tests/large_notes.py` builds the synthetic notes: 1,001 blank pages, a 48-page scan, a scan mixed with
  text pages, 200,000 characters of text, a file of a given size and a protected PDF.

### New notes assigned to coders automatically

- **The setting.** Settings → Setup → Features, in the Review workflow panel, admins: "Assign new notes to coders automatically", off by
  default, and under it Coders, folded, with every active coder as a switch (all on means every coder, including
  coders added later). Stored in `practices.setup["auto_assign"]` as `{version: 1, on, coders}`: no migration. The
  review settings carry `auto_assign` and `auto_assign_coders` (the body defaults to off and none, so an older page
  leaves it off); a chosen person who is not an active coder is refused ("only active coders of this practice can be
  chosen"), and the page leaves out a chosen coder who has since left. `GET /api/practice/setup` adds `coders`.
- **When.** `placement.place_read`, once the read note is placed: every first reading and every reading again, never
  on a decision or a refresh.
- **To whom.** Active coders (`memberships.active_members` with role coder: membership and person active), only the
  chosen ones when some are chosen, the one with the fewest open notes assigned (`QUEUE_STATUSES`: queued, reading,
  ready, failed), ties by name, so equal coders take turns. Readers work in parallel
  ([0111](0111-parallel-reading.md)), so count and assignment run under the transaction lock
  `auto assignment:<practice>`.
- **Never.** A note that is not ready (approved in the same placement), in the compliance lane, assigned already (read
  from the row the reading holds locked, not from the session), or whose assignee a person ever changed, including a
  hand unassignment.
- **Recorded as a manual one is.** A `note_changes` row, field `assignee`, with no actor (History shows "by Bodha"),
  and an `assigned` access-log row "to Avery Lane" by the system actor Bodha.
- Sampled round notes go to coders through the same query, so a blocked person is no longer handed samples.

### Costly notes for HQ

- **The line.** `costly_notes.COSTLY_NOTE_CENTS`, 20. A note's cost is every analysis it ever had (succeeded,
  superseded, set aside, failed), unpriced ones counted as nothing; it is costly when the total is more than 20 cents.
- **Where HQ sees it.** `GET /api/hq/expenditure` answers `costly`: `threshold_usd`, `total` and up to 100 notes
  (`COSTLY_LIST_LIMIT`), costliest first, that were read in the range and whose total passed the line, scoped like the
  report. Each has the note id, practice, provider, readings (analyses that used tokens), input and output tokens,
  cost and last read; no patient, file name or date of service. The HQ Spend page and a practice's or organization's
  Spend tab show it as Costly notes; the overview's `month.costly_notes` is "Costly notes this month", which opens
  Spend for the month ([0058](0058-figures-open-their-records.md)).
- **The alert.** HQ has no morning email; its push channel is the alarms topic. When a reading takes a note's total
  over the line, the worker logs "note passed the cost alert" (logger `bodha.costly_notes`, warning) with the
  embedded metric `CostlyNotes` 1, the practice id, the analysis id and the total, and the `costly-note` alarm
  (`infra/tofu/modules/watch`) emails the topic when the five-minute sum is above zero. A reading rolled back after
  the line may log it twice. Alert only: nothing is capped or held.

## Follows

- No migration. `GEMINI_INPUT_TOKENS` and `GEMINI_PDF_PAGES` are new settings; the alarm needs `tofu apply`.
- Amends [0096](0096-highlights-on-scanned-pdfs.md) (words file version 2, unread pages in the view),
  [0101](0101-large-uploads.md) (the size refusal on the screen and in the result), [0060](0060-ehr-connection-over-fhir.md)
  (the size and the stopping limit in the report), [0015](0015-assignment-digests-and-provider-switch.md) (Bodha
  assigns) and [0035](0035-model-spend-per-provider.md) (costly notes beside spend).

## Amended at the merge with 0113

[0113](0113-bulk-audit.md) was written beside this record; together they hold as follows.

- **Audit notes are never assigned.** `auto_assignment._assignable` passes over a note of a bulk audit
  (`audit_guard.is_audit_note`), which takes no lane, and the open notes counted for the next coder leave out audit
  notes (`outside_audits()`), as the morning email's assigned counts do. A person may still assign an audit note by
  hand.
- **Size limits in a project upload.** New project and Upload more load the limit with the providers
  (`uploadReferences.loadReferences`), leave a file over it out before page one is read, and count it, with a file
  refused at page one, as "too large or unreadable" in its folder (bad dot), never as outside the project's codes
  (`projectFolders`).
- **Costly notes and spend.** An audit read counts in its note's cost and in HQ spend with its practice and provider,
  as 0113 says, and the cost alert fires for it the same way.
- `UserToken` moved to `models/accounts.py` to keep `models/tables.py` in budget.

Tests: `backend/tests/api/test_auto_assignment.py` (an audit note left unassigned and not counted),
`frontend/src/features/upload/__tests__/projectFolders.test.ts` (refused files counted apart from the codes).

## Amended after review

A review of this record on 13 December found the following, recorded with the rest of the review in
[0111](0111-parallel-reading.md). Each is fixed with a test.

- **A PDF secured only against changes is read.** `pdf_text.opened_pdf` refused every PDF with an `/Encrypt` entry
  as password protected, also a "secured" PDF that opens without a password and only restricts printing or editing.
  It now refuses only when the empty password does not open the file (`decrypt("")`), or when pypdf cannot open its
  encryption at all. Page one, the reading, the page count before the model is called (`pdf_pages.page_count`, which
  had turned a protected PDF into "not a readable PDF") and the scanned page reading all open PDFs through it.
  Fixture: `tests/large_notes.secured_pdf` (pypdf, AES-128, an owner password only). Tests:
  `tests/adapters/test_pdf_pages.py`, `tests/services/test_note_files.py`, `tests/api/test_large_notes.py`.
- **A PDF that breaks the reader is refused alone.** Page one caught only `PdfReadError`. pypdf raises other errors
  for malformed files, for example `LimitReachedError` for a `/ToUnicode` map of four billion codes, and the
  preview or upload request failed with a 500. Every PDF read now goes through `pdf_text.guarded_read`, which turns
  pypdf's errors and the built-in errors a malformed file raises (`BROKEN_PDF`, the list `pdf_pages` already caught)
  into `DocumentUnreadable`, and lets `DocumentProtected` through. The preview refuses that file ("broken.pdf is not
  a readable PDF"; the screen splits a refused request until it finds the file), and an upload or intake takes it
  and its reading fails with that reason. Fixture: `tests/large_notes.unmappable_pdf`.
- **The upload screen knows the dates of service a code set covers.** It knew the gap only for the date page one
  read, so a row moved to a date without a code set was sent and refused with a 422, which stopped the chunked send.
  - `GET /api/uploads/limits` adds `code_sets_from`, `code_sets_through` and `visit_rules_from`: the first date of
    service an upload takes (`service_dates.first_readable_date()`, 1 Jan 2023, as [0117](0117-engine-fixes-after-review.md)
    refuses visits before the 2023 visit rules), the last a code set covers (`icd.served_through`) and the start of
    the visit rules (`em.VISIT_RULES_FROM`), the dates the upload's own refusal (`service_dates.service_date_gap`)
    names. The screen reads them once with the providers.
  - Each row's gap is derived from them while rendering (`uploadCodeSets.withCodeSetGap` in `useUploadEntries`):
    a row dated outside reads "No code set" with the server's reason ("Visit levels before 1 Jan 2023 follow the
    older E/M rules" before the visit rules start, else the code-set wording) and is left out. A gap page one
    reported for its own date stays.
  - A refused request no longer stops the send. `uploadSending` splits it until it finds the refused file, leaves
    that file out with the server's reason (`refuse`, listed on Upload complete) and sends the rest. Any other error
    still stops the send.
  - The earliest date is whatever the server reports; the screen holds none of its own.
  Tests: `tests/api/test_large_notes.py` (the reported dates are the ones uploads refuse outside),
  `uploadCodeSets.test.ts`, `useUploadEntries.test.ts`, `uploadSending.test.ts`, `useUploadSending.test.tsx`.
- **An EHR "Too large" never shows a size under the limit.** When a download outgrew the limit, the refusal kept the
  size the EHR had declared, which can be under it. It now keeps the declared size, or the size of inline data, only
  when that is over the limit; otherwise none, and the report reads "(over the 40 MB limit)". Test:
  `tests/api/test_ehr_limits.py`.
- **A Word file is refused with its own size.** A `.docx` under the limit whose PDF was over it read "visit.docx is
  too large: 52 MB, limit 40 MB", the PDF's size. It now reads "visit.docx is too large: 12 MB, 52 MB as a PDF,
  limit 40 MB". Test: `tests/services/test_note_files.py`.
- **Words files stay readable by the release before this record.** Its API tasks read only version 1 with no other
  field, so a version 2 file was a 500 there while a release rolled, or after a rollback. The worker now writes
  version 1 when no page was skipped, which every release reads, and version 2 (`SKIPPED_WORDS_VERSION`) only when
  it names skipped pages; both are read. After a rollback past this record only notes with skipped scanned pages
  lose their highlights. Test: `tests/services/test_page_words.py` reads the file with the older model.
- **A stored assignment setting Bodha cannot read leaves assignment off.** It raised `ValueError`, which failed every
  read of that practice for good, and its setup page. It now reads as off and is logged as a warning that names the
  kinds found, never the values (logger `bodha.assignment`). Test: `tests/api/test_auto_assignment.py`.

## Amended by 0116

[0116](0116-project-notes-through-review.md) no longer passes over audit notes. With the setting on, a bulk audit note
goes to the coder with the fewest open notes of its own project, and a regular note counts only regular open notes
(`audit_guard.in_scope`).

Amended by [0153](0153-limits-on-reading-files-and-requests.md) (2026-12-22): a file also has limits on pages, characters and the work of reading it.
