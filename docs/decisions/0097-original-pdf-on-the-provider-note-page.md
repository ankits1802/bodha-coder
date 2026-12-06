# 0097 The original PDF on the provider's note page

Date: 2026-12-06

Context: the plan of 5 December (part 2, what the provider sees) puts the original PDF with its highlights on
the left of a signed-in provider's note page and the provider's own panel on the right.
[0090](0090-original-pdf-in-note-review.md) built the PDF view for note review only, and
[0089](0089-provider-accounts.md)'s note page showed the request cards at their own width, each with the note
text folded inside it and Open PDF through a signed link.

## Choice

- **The page.** `/my-notes/{note}` shows two panels across the full width: Your note on the left, with the
  Text / PDF control (PDF by default, the device's choice in `bodha.noteView`, shared with note review), and
  the request cards on the right. They wrap into one column when both do not fit (31 rem and 28 rem), so a
  phone shows the note first and the questions under it. On this page a card no longer folds the note text
  and has no Open PDF button: the toolbar's Open in new tab opens the same signed link
  (`GET /api/my-notes/requests/{id}/document`, the note's first request). The secure link at `/respond` is
  unchanged.
- **What is highlighted.** Only the quotes the page already shows: each question's quotes (`context`) in the
  warn tone, and each visit-level row's quotes, ok when the row is Met and warn otherwise
  (`features/respond/providerNote.providerMarks`, also used by the folded note on the link). The provider's
  answer carries no findings, audit risks, money, compliance notes or reviewers' comments, so nothing else
  can be drawn, and no field was added to it. The highlights are not buttons, since a provider has no finding
  card. Quotes the PDF cannot place are listed under the toolbar as in note review; choosing one opens the
  Text view at it.
- **The bytes through the API, for the account only.** `GET /api/my-notes/notes/{note_id}/document/file`
  takes the provider account guard (`core.deps.provider_account`): a staff session is refused (403) and the
  secure link, which has no session, keeps its signed link. It answers only for a note on which the session's
  provider, at the session's practice, has a request the note page shows (`provider_session.provider_pdf_note`,
  the rule of `provider_requests(note_id=)`: open, signed and still being read, or a level answered within 12
  hours). Another provider's note, another practice's note or a note whose requests are all closed answers
  404 and writes nothing. It serves `notes.file_key` with the staff route's headers and non-PHI file name
  (`services.note_files.served_pdf`, now shared by `note_view.pdf_file`) and writes `opened PDF` for the
  provider (`record_provider_access`, with "signed in to Bodha Assure as" the login), the row the signed link
  writes. Rejected: opening the staff route to providers, which would put the provider role into the note
  readers every staff route relies on; and a file route per request, because the page and the PDF belong to
  the note.
- **One viewer.** The parts of 0090's viewer that lived in note review moved to `components/shared/note-pdf/`
  (`NotePdfView`, `UnplacedQuotes`, the Text / PDF choice `useNoteView`, the kept download `useNotePdfFile`,
  which now takes the download function, and their words `NOTE_PDF_TEXT`), and both pages use them.
  `components/shared/pdf-view/` is unchanged and took no new prop: `NotePdfView` already accepted any
  `load(signal)` and any list of marks.

- **Scanned pages too.** `GET /api/my-notes/notes/{note_id}/document/words` answers the words read from a scanned
  PDF ([0096](0096-highlights-on-scanned-pdfs.md)) under the same rule (`provider_session.provider_shown_note`),
  and writes `opened scanned page text` for the provider only when words come back, as the staff route does; the
  provider's page passes it to `NotePdfView` as `loadWords`, so a scan carries the provider's highlights too.

## Follows

- Amends [0089](0089-provider-accounts.md) (the note page spans the width and no longer folds the note) and
  [0090](0090-original-pdf-in-note-review.md) (the viewer is shared and reaches providers).
- The provider's page keeps the downloaded PDF per note and text revision while it is open, so switching Text
  and PDF writes one `opened PDF` row; opening the page again downloads it again.
- Tests: `backend/tests/api/test_provider_note_pdf.py` (the provider's own note with its headers and access
  row; another provider's note, a note never asked about and a cancelled request answer 404 and write
  nothing; a staff session 403), the new route in `test_provider_route_guards.py`,
  `frontend/src/features/respond/__tests__/AccountNotePdf.test.tsx` (the PDF beside the questions with exactly
  the provider's quotes marked, and the Text view with an alert when the PDF cannot be fetched),
  `RequestSet.test.tsx` (the link keeps its folded note and Open PDF), and the provider-account journey,
  which sees the PDF toolbar and its first page.
