# 0096 Highlights on scanned PDFs, from the words Textract reads

Date: 2026-12-06

Context: [0090](0090-original-pdf-in-note-review.md) draws each finding's quotes over the original PDF by
matching them against the text pdf.js reports for every page. A scanned PDF has no text layer, so nothing can
be placed and the view says "This PDF is a scan, so highlights show in Text view". The findings and their
quotes already exist for a scan: the model reads the PDF itself and its transcript becomes the note's
`document` text. Only the position of each word on the page is missing. Part 4 of the design plan chose AWS
Textract to read the scanned pages. This amends 0090's rule for scans.

## Choice

- **One reader behind an adapter.** `adapters/ocr.py` is the contract: `PageReader` (`name`,
  `read_page(page_pdf) -> PageLines`), `OcrWord` (`text` and `left`, `top`, `width`, `height` as fractions of
  the page from its top left corner), `check_page_pdf` (one page, at most `MAX_PAGE_BYTES`, 10,000,000 bytes,
  the limit of the synchronous call), and two errors: `OcrRefused` (an `Invalid`: this page will never be read)
  and `OcrUnavailable` (an `Unavailable`: try again later). `TextractPageReader` sends the page's bytes to
  `DetectDocumentText` (synchronous, one page a call, in `S3_REGION` beside the documents, boto3's standard
  retries) and builds lines from the `LINE` blocks and their `WORD` children in Textract's reading order, each
  box clamped into the page. `BadDocumentException`, `UnsupportedDocumentException` and
  `DocumentTooLargeException` are refused; throttling, access denied, `InvalidParameterException` (which also
  answers a fault on Bodha's side, so a refusal would be final for a page that could be read), service errors
  and network failures are unavailable. It logs the error code only, never page content.
  `FakePageReader` checks the same contract, keeps the pages it was sent and answers the lines it was given
  (none by default). `adapters/ocr_readers.build_page_reader` picks one by `OCR_BACKEND`: `textract` (the
  default) or `fake`, which the settings refuse in production as they refuse the demo model.
  `backend/.env.example`, `docker-compose.yml` and the CI browser journeys set `fake`.
- **Only the pages without text, one at a time.** `adapters/pdf_pages.py` (pypdf, already pinned): `pdf_pages`
  lists the pages whose own text has fewer than 100 characters (`MIN_TEXT_LAYER_CHARS`, the document threshold
  of 0090 applied to each page) and `page_pdf(pdf, n)` writes page `n` as a PDF of its own. At most
  `OCR_PAGE_CAP`, 20, such pages are sent per document, in page order; the rest count as skipped. Twenty covers
  any visit note with room, keeps a document under three cents and about a minute of calls, and leaves a long
  faxed record's later pages to the "could not be placed" list. A page pypdf cannot cut out, or one Textract
  refuses, is skipped too.
- **When it runs, and the notes read before this change.** The worker's `scanned page reading` job runs every
  30 seconds. It takes up to 20 notes, newest first, that are `ready`, `approved` or `exported`, in a practice
  that is not closed, whose current PDF has no reading yet, and works through them for at most two minutes.
  A new note is read within half a minute of its review; a replaced PDF is read once its new review is done.
  The same job is the catch-up: notes read before this change have no reading, so they are read in turn,
  newest first, with no script to run. Rejected: reading on first open, which leaves the first coder to open a
  scan without highlights and puts a slow Textract call inside a request and its permission on the API.
  Rejected: reading inside the analysis, where a Textract outage would hold up or fail the review itself. When
  Textract is unavailable the job writes nothing, logs one warning and stops the pass; the note is tried on the
  next. Any other error on one note is logged by its type and the pass moves on.
- **Once per document.** `ocr_runs` (migration 0039) holds one row per note and PDF SHA-256, unique, written
  under the advisory lock `scanned page reading:<note>` taken on its own connection, so two worker tasks never
  read the same note. A replaced PDF has a new SHA-256 and is read again; the earlier row and its words stay.
  Each row records `outcome` (`read`: words stored; `not_needed`: every page has its own text and nothing was
  sent; `refused`: the PDF could not be opened or is missing from the store, or every page sent was refused; a
  page pypdf cannot cut out, whatever pypdf raises, counts as skipped, so a broken file is settled once and
  never sent again), `engine` (`textract` or
  `fake`, empty when nothing was sent), `pages_read`, `pages_skipped` and `words_key`. Rows are append-only
  (stamped by Postgres; updates, deletes and truncation refused) and removed with their practice by
  `bodha_purge_practice`.
- **Storage: the words in the documents bucket, the record in a table.** The words go to
  `practices/{practice}/notes/{note}/words/{run}.json` (ids only): one JSON object per document,
  `{"version": 1, "pages": [{"page": n, "lines": [[{"text", "left", "top", "width", "height"}, ...]]}]}`,
  validated when read (`services/page_words.WordsFile`). The words are page content, so PHI, and bulky
  (hundreds of words a page) and only ever read whole, like the model's raw replies: they live with the note's
  files, under the documents key, are deleted with the practice's folder, and the orphan sweep knows their
  shape. The table is what lets the worker find the notes still to read without opening every PDF, what makes
  a reading happen once per document, and the record of each machine reading, as every model run has one.
  Rejected: a `note_page_words` table, many rows of PHI per page in Postgres for data never queried by word.
- **The API.** `GET /api/notes/{id}/document/words` (note readers through `SightedReader`, the same check as
  `/document/file`) answers `{state, pages}`: `waiting` (not read yet), `not_needed` or `refused` with no
  pages, or `read` with them. It writes `opened scanned page text` to the access log only when it returns words.
  `services.page_words.document_words(db, store, note)` takes a note whose access the caller has checked, so
  another route can serve the same words.
- **In the viewer.** `usePdfDocument(load, { open, words })` takes an optional `words` loader. Once every
  page's text is read, and only when some page has fewer than 100 characters of its own text, it fetches the
  words with the view's abort signal, and `scanText.withScanWords` gives each such page that has words a text
  built from them: one run per word, placed so `placeMarks` draws exactly the word's box, a space run of no
  width between words, a line break after each line, in the page's own space. The matcher, the boxes, the
  keyboard, the card and the "could not be placed" list then work as for any PDF. A page with its own text
  keeps it. With no words yet, a failed fetch or a page Textract did not read, the page stays as it was, and a
  PDF still under 100 characters shows the same notice. The Visit note panel keeps the words per note and text
  revision once read (`useNoteScanWords`) and asks again while they are waiting.
- **Cost.** `DetectDocumentText` is listed by AWS at $1.50 per 1,000 pages ($0.0015 a page) for the first
  million pages a month and $0.60 per 1,000 after that (us-east-1). A page with its own text costs nothing; a
  three-page fax costs under half a cent; the cap bounds a document at three cents. Each document is read once,
  the catch-up included.

## Follows

- The app task role (`infra/tofu/modules/app/roles.tf`, shared by `api` and `worker`) gains
  `textract:DetectDocumentText` on `*`, since the action takes no resource. Until it is applied every pass ends
  on `AccessDeniedException` with one warning and nothing is written, so no note is marked refused for it.
- No new dependency: boto3 and pypdf are already pinned.
- A document with some scanned pages gets highlights on them too, and a page with only a short text (a
  signature line) is read and shown with Textract's words.
- The quotes come from the model's transcript and the boxes from Textract's words. A quote whose words
  Textract read differently (a misread character, a word split across lines) is listed as not placed, as a
  quote split by a page header is today.
- Textract's boxes are fractions of the page as it is drawn, as pdf.js's are; a rotated page whose rotation
  the two read differently would place its boxes wrongly. None was seen in testing.
- The model's transcript stays the note's text for a scan; Textract's words are used only to place
  highlights.
- A provider-side route would check the provider's access to the note, call
  `page_words.document_words(db, store, note)`, write `SCAN_TEXT_ACTION` with `record_provider_access` when
  pages come back, and its viewer would pass a loader for that route as `words`.
- Tests: `backend/tests/adapters/test_page_readers.py` (the contract with the fake and Textract on a stub
  client, Textract's blocks, the error categories, pages without text, the settings),
  `backend/tests/api/test_scanned_pages.py` (only pages without text are sent, one at a time; the cap; a PDF
  with text sends nothing and is not read again; a replaced PDF is read again; an unavailable reader writes
  nothing; the words route, its access log and another practice refused; append-only rows),
  `backend/tests/migrations/test_0039_ocr_runs.py`, the words key in `test_file_sweep.py`, the blind-audit
  routes in `test_quality_samples.py`, `components/shared/pdf-view/__tests__/scanText.test.ts` (words to
  placeable text with hand-computed boxes, quotes not placed), `usePdfDocumentWords.test.tsx`,
  `features/note-review/__tests__/NotePdfView.test.tsx` and `lib/api/__tests__/noteDocumentFile.test.ts`.

## Amended after review

- `InvalidParameterException` is unavailable, not refused (above).
- Any pypdf failure (`PyPdfError` and the plain errors its writer raises on a broken page) refuses the document
  or skips the page, and a PDF missing from the store is refused, so no note is retried every pass and sent
  to Textract again.
- The access log records `opened scanned page text` only when a page with words is served
  (`page_words.shows_words`), not for blank scanned pages.

Amended by [0097](0097-original-pdf-on-the-provider-note-page.md): the provider-side route above is built,
`GET /api/my-notes/notes/{note_id}/document/words`, and the provider's note page passes it to the viewer as
`loadWords`.

Amended by [0114](0114-note-size-assignment-and-cost-alert.md): the words file is version 2 and adds `skipped`, the
numbers of the scanned pages not read (past `OCR_PAGE_CAP` or refused); version 1 files are read as before, without
it. `GET .../document/words` answers `{state, pages, unread, unread_pages}`, and the PDF view says "Scanned pages
21–48 not read for highlights" (or "28 scanned pages not read for highlights" for a version 1 reading) under its
toolbar.
