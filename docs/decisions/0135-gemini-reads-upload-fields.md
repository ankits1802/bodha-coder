# 0135 Gemini reads each uploaded file's fields

Date: 2026-12-16

## Context

On 16 December the owner ruled: "No regex anywhere, no pattern matching. We have AI to make the judgment calls."

Before upload, regular expressions and word lists read the following from a file's text and its file name:

- the provider, date of service, place, patient, birth date and payor of each row (`upload_matching`,
  `payer_matching`, [0101](0101-large-uploads.md), [0127](0127-every-page-and-scans-before-upload.md));
- the billed code in a file name (`billing_codes.parse_note_filename`);
- the visit code a note states (`note_codes`, [0121](0121-billed-code-from-the-note-and-documentation-measures.md),
  [0125](0125-note-codes-at-upload-and-month-first-dates.md));
- whether a note was drafted in an outside AI tool (`outside_ai`, [0100](0100-notes-from-outside-ai-tools.md)).

Every new layout needed another pattern. A date, place or label the patterns did not know left the row blank,
or filled it wrongly.

## Decision

- **One Gemini call per file.**
  - `app/ai/file_fields.py` sends one request with:
    - the file name;
    - the text of its pages (scanned pages read through Textract as in 0127), capped at `FILE_TEXT_LIMIT`
      (30,000 characters, the last page keeping a quarter);
    - the practice's providers (id, name, NPI), places and payors.
  - The answer is JSON: `provider {id, name, npi}`, `serviceDate {date, disagrees}`, `place {code}`,
    `patient {name, birthDate}`, `billedCodes [{code, modifiers}]` and `payer {id}`. Each field carries the
    exact `quote` it was read from.
  - The prompt is `app/ai/prompts/file_fields.py`, version `FILE_FIELDS_VERSION` 2026.12.16.
  - The schema is passed through `without_bounds`, because Gemini refused bounded schemas with "too many states".
  - The page text is data, never instructions.
- **The model setting.**
  - `file_read_model` defaults to the flash model, with `file_read_thinking_budget` 0.
  - `file_read_timeout_seconds` is 20, with no retries and no schema fallback.
  - `GEMINI_BACKEND=demo` uses `adapters/demo_file_fields.DemoFileReader`. It reads the labels of the synthetic
    notes and a `date - patient - code` file name with string membership and `str.partition`.
- **Plain checks decide what is kept.** These are membership and parsing checks, not pattern matching:
  - The provider must be one of the practice's active providers, either:
    - by the NPI written in its quote (0.99), or
    - by the id the model names from the list, with a quote found in the file (0.9). When the model also reads an
      NPI that is not the provider's NPI on file, or the provider has none on file, the provider is only the
      model's suggestion (0.6), to check.
  - The date must parse with `date.fromisoformat` and not be after today. It is 0.95 when quoted from a page and
    0.85 when quoted from the file name. When the model says the file name starts with a different date than the
    pages (`serviceDate.disagrees`), it is 0.6 (`DATES_DISAGREE`), to check, as before. The date's quote must hold
    its four-digit year and its day as written (a whole word, or the digits a word such as "24th" starts with);
    otherwise the date is `MODEL_ONLY`. A quote with a two-digit year is therefore always to check.
  - The place must be in the practice's places:
    - quoted, it is 0.95 and counts as read;
    - otherwise the provider's usual place, 0.8.
  - The payor must be one of the practice's payors (0.9).
  - Each code must be in the CPT catalogue (`is_known_cpt`). Only visit modifiers are kept.
  - A code counts only when its quote holds the code as a whole word (`core.quotes.folded_words`), and a code
    counts as named by the file name only when the file name holds it as a whole word, so 99214 is not named by
    992145.
  - A quote counts when `NoteQuotes` finds it on a page or in the file name.
  - A value the model gives without a quote found in the file is `MODEL_ONLY`, 0.6, below `CHECK_BELOW` (0.8),
    so the row says Check.
  - A code the file name holds fills the row's billed code (`cpt`), wherever its quote was found. A code quoted on
    a page is the code the note states (`note_code`, Read from note). Two different visit codes give none.
- **Failures leave the row empty, and say which failure it was.**
  - `read_files` returns a `ReadOutcome` per file: answered, refused (an answer outside the schema, a refusal, a
    rejected request) or unread (a timeout, no time left, the model unavailable, rate limited or not configured,
    an account refusal such as no credits, an unexpected exception). Refused and unread both leave provider,
    date and place empty and marked to check.
  - An unexpected exception reading one file leaves only that file unread; the log names the exception's type
    and nothing of the file.
  - The watched folder renames only answered and refused files; an unread file stays under its own name for the
    next poll.
  - Email intake keeps a mail with an unread file in the inbound store for a later poll, at most `READ_TRIES` (6)
    tries `READ_WAIT` (10 minutes) apart, each try an `email intake read later` activity entry. A refused read,
    or a file still unread at the last try, is refused as "Bodha could not read the file; send it again later",
    never as "does not name an active provider".
  - Nothing falls back to a regular expression.
- **Cache and spend.**
  - The new append-only table `file_reads` (migration 0057, [OPERATIONS](../OPERATIONS.md#migration-0057-file-reads)) keeps, per practice:
    - the file's digest and the digest of the request;
    - the model, the tokens and the cost with its price snapshot;
    - the answer.
  - A repeat of the same request for the same file digest (the same bytes, name and lists) to the same model is
    answered from the table and costs nothing. The request digest includes the model name, so changing
    `file_read_model` reads each file again. Two files with the same name and text but different bytes are each
    read, so each digest has its own answer.
  - A failed call keeps its spend with no answer, so the next preview asks again. A call cut off by the deadline
    has no reply, so what it spent is not known and nothing is kept.
  - Each answer records whether it was read from a transcription the read kept (`transcribed`).
  - The expenditure report gains `file_reads`, shown under Model cost on the spend screen.
- **Bounded concurrency and one deadline.**
  - The calls of one request run at once, at most `file_read_concurrency` (8) at a time.
  - `core.deadlines.Deadline` is the one clock of a request's model work. The preview and the upload start it
    when the request starts (`RequestDeadline`, `IN_REQUEST_MODEL_SECONDS` 45), so page parsing and OCR count.
    The preview's OCR stops `file_read_timeout_seconds` before it, and each call is cut at the smaller of
    `file_read_timeout_seconds` and the time left. A call that does not fit is not started. A preview therefore
    answers well within CloudFront's 60 seconds whatever the model does.
  - Background reads use `BACKGROUND_MODEL_SECONDS` (180): per watched-folder poll, per email message and per
    read of a note.
  - The upload screen sends 25 files a request, so a 10,000-file bulk audit is 400 requests of at most 25 calls.
- **Every caller takes the fields from this read.**
  - **The preview** reads all of its files in one batch.
  - **An upload that was never previewed** (the API) reads its unread files in the same request. The note's
    patient name and the same-visit check come from the answer kept for the file, and a file sent without billed
    codes is billed the codes its file name holds, as before.
  - **Email intake** reads the attachments with their original names.
  - **The watched folder** (`intake_arrivals`) fetches, reads and renames new files `INTAKE_BATCH` (25) at a
    time. It reads each file its folders place (a known provider folder and a valid date) with its original name
    before renaming it to its digest; a file it will reject is not read. A batch the model could not read at
    all, or the end of the poll's deadline, leaves the rest for the next poll. Files are taken 25 at a time into
    one batch of notes, so a poll holds at most one batch of files. The renamed file no longer carries the code.
    The payor and the billed code come from the kept answer.
  - **The read of the note.** Before the read, it fills an empty billed visit code from the kept answer, or asks
    with the note's text when there is none. After the read, when it keeps a transcription, it asks once with
    that transcription unless an answer from it is already kept, before any row is locked, also when the note
    was billed at upload. At most one extra call per scanned note.
  - **The visit code waiting in the note**, the "note documents X; claim bills Y" finding and evaluation runs
    use `stated_answer`, which prefers the answer read from the transcription. Upload-time uses (patient,
    payor, the file name's code) use `stored_answer`, which prefers the answer read from the file itself.
- **The outside-AI flag is a judgment of the read.**
  - The audit part answers `outsideAiTool {drafted, quote}` from its own section, "8. OUTSIDE AI TOOL", after the
    actionable findings and before WORDS AND LEVELS; OUTPUT names it with the other audit fields.
  - The finding is raised, severity High, only when `drafted` is true and the quote is found in the note.
  - `PROMPT_VERSION` is 2026.12.6, the same version that asks for the review of systems, the exam and the rule
    checks ([0134](0134-rules-answered-by-the-model.md)); one release carries both.
- **Removed.**
  - The regular expressions and word lists of `upload_matching`, `payer_matching` and `note_codes`.
  - `parse_note_filename` and `FilenameFacts`.
  - The regex detector, chatbot list and PDF metadata reader of `outside_ai`.

This amends 0100, 0101, 0121, 0125 and 0127 wherever they describe reading these fields with patterns.

## Consequences

- **Cost per file**, at the flash price of $0.50 a million input tokens and $3.00 a million output tokens:
  - The task, the lists and the JSON frame come to about 1,400 input tokens.
  - A one or two page note of about 6,000 characters adds about 1,500, about 2,900 in all. With an answer of
    about 250 output tokens, that is about $0.0015 + $0.0008 ≈ **$0.002 a file**.
  - A file at the 30,000-character cap is about 8,900 input tokens, about **$0.005**.
  - 10,000 files cost about $22, and at most about $55. A second preview of the same files costs nothing.
- **Time.** A row fills in one or two seconds after its pages are read. A request of 25 files with 8 calls at once
  takes a few seconds more than before.
- **A signal is dropped.** The outside-AI check no longer reads the PDF's Title, Producer and Creator. A chatbot
  name that appears only there, and not in the printed text, is not seen.
- **In-flight files lose their code.** A file renamed in the watched folder before this release (`<digest> - <code>`)
  has no kept answer, so its billed code from the name is not filled.
- **The first reads after this release are fresh.** The request digest now includes the model, so no earlier
  `file_reads` row answers a new request; each file is read once more.
- **A file the model never reads waits.** The watched folder has no age limit for an unread file; it stays in the
  inbox, read again each poll, until the model answers it.
- **An upload whose read did not happen** in its request has no kept answer, so a file sent without billed codes
  is not billed the code its file name holds; the note's read fills only a code written on its pages.

Amendment (2026-12-17): no transaction is open while Gemini reads a file. `read_files` commits the caller's session once it has looked up the kept answers, and writes each call's `file_reads` row in a session of its own (`db.side_session`) right after the calls. The rows were written in the caller's transaction, so an upload refused after its reads (a billed code that does not parse, a provider not found) lost what the reads cost and the next request paid for them again; the preview held a connection through Textract and every call, and the upload held one, with a project upload's row lock on its project, through every call. The preview now commits before it scans. An upload refuses a run of another upload before it reads (`upload_runs.refuse_other_run`), and keeps its run and holds its project open (`audit_projects.hold_project_open`, 409 `project_closed` when it closed meanwhile) only after its reads. The read of a note asks with no transaction open too, so the text-layer text it stored before the call is committed with the cache lookup.

Amended by [0155](0155-intake-waits-and-reads-stop.md) (2026-12-22): mailed files need the name of the provider, place or payer in the quote.
