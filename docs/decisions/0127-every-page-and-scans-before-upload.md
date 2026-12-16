# 0127 Every page, and scanned pages, are read before upload

Date: 2026-12-16

## Context

Before a note is sent for reading, the upload table (and email intake) filled provider, date of service, place,
patient, payor and a visit code the note states from page one's text layer only. On 16 December the owner asked
why only page one, and asked that scanned notes be handled too. A scanned PDF has no text layer, so its rows
stayed blank: Textract ran only after a note was read, to place highlights on its pages ([0096](0096-highlights-on-scanned-pdfs.md)).

Production showed what later pages hold. The stored Textract words of a clinical customer's three scanned
sample notes (3 to 5 pages) give the provider's name on page one of one note and only on a later page of the
other two, and no visit date, patient name or birth date anywhere: every "Date:" in them belongs to a vital
sign or a lab, and page one of one note has a medication's end date. Taking the first date of every page would
have filled a vital-sign date; a bare date is not evidence of the visit.

The full read was never limited this way: Gemini gets the PDF itself with every page, and for a scan it
transcribes the note, which the scan for a visit code then reads ([0125](0125-note-codes-at-upload-and-month-first-dates.md)).

## Decision

- **Every page's text layer is read.** `note_files.page_texts` and `readable_page_texts` replace the page-one
  readers; the preview, the manual upload's same-visit check, email intake and the watched folder use them.
- **Scanned pages are read through Textract before upload.** For the preview and email intake,
  `scanned_text.with_scanned_text` reads the pages with less than `MIN_TEXT_LAYER_CHARS` (100) of text among the
  first five and the last (a cover sheet and a signature page), four at a time a request, at most 20 seconds a
  page and 75 seconds a request. A page that is refused, unavailable or out of time keeps its text layer, so a
  Textract outage leaves a scan's row blank, as before. The api's task role already allows
  `textract:DetectDocumentText`. The watched folder and the manual upload's own checks read text layers only.
- **Page one first; later pages only fill what it leaves empty, and only from evidence.** A later page gives:
  - the provider by NPI (as sure as on page one) or by a provider's name, always marked Check;
  - a labelled date of service, place of service or patient, as sure as on page one;
  - never an unlabelled date. Page one's own fallbacks (the file name's date, then page one's first date,
    marked Check) are unchanged.
- **The visit code, payor and patient for the same-visit check** are looked for in the whole note.

## Consequences

- A scanned file's row takes a few seconds longer to fill; each scanned page costs a Textract page (about
  $0.0015), at most six a file.
- The words read before upload are not kept; the scheduled scan reading reads the pages again after the
  note is read.
- The manual upload's server-side same-visit check still reads text layers only, so for a scan it is looser
  than the preview, which shows Same visit and waits for Upload anyway; after reading, two decided readings
  of one visit still hold approval ([0109](0109-same-visit-duplicates.md)).

## Amended 2026-12-16

The page texts, scanned pages included, now go to one Gemini call per file instead of the page-by-page patterns ([0135](0135-gemini-reads-upload-fields.md)).
