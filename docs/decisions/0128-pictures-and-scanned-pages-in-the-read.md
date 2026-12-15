# 0128 Pictures and scanned pages in the read

Date: 2026-12-16

## Context

Every read already sends Gemini the note's PDF with its text, so the model sees each page as an image. On
16 December the owner asked whether pictures in a note are read, and asked for the prompt to cover pictures
and notes that mix typed and scanned pages. Three limits stood:

- The layout instruction named tables, columns, check boxes and vital-sign grids, not pictures or handwriting,
  and said nothing about what a picture may support.
- Quotes must come from the note text, and the evidence checks (`ai.evidence`) drop E/M evidence and MEAT
  quotes the text does not hold.
- Whether a note is a scan is decided for the whole PDF (under 100 characters of text). A typed note with a
  faxed or signed page was read as a text note: the scanned page's words were in no text, so anything the
  model found there could not be quoted, and a visit code written only there was never filled.

## Decision

- **Pictures.** Every read with a PDF tells the model to read handwriting and pictures, under the same DATA
  rule as the text (an instruction inside a picture is ignored). Words written in a picture are documentation.
  What a picture only shows, without words, never gives a diagnosis, its site, side, stage, size or severity, or
  an E/M element; at most it is a documentation gap. A scan's transcription now names handwriting and words in
  pictures, diagrams and stamps, and still never describes a picture, so no description by the model becomes
  note text a quote could cite.
- **Scanned pages in a typed note.** `pdf_pages.pdf_layer` names the pages with a picture and under
  `MIN_TEXT_LAYER_CHARS` (100) of text. A blank page, or a short typed page such as a signature line, has no
  picture and is not named, so a typed PDF reads exactly as before. For a note with named pages:
  - the model transcribes only those pages, each under a `[Page N]` marker line counted by the page's place in
    the file, not a number printed on it (TASK "extracted_text" scoped to them, so an empty page still answers
    with its marker), and may quote from that transcription;
  - `page_transcripts.with_transcribed_pages` sets each page's words after that page's own text, or in its place
    when the words already hold it (a logo with a signature line is not written twice); a transcript without
    markers follows the whole text, and a page the PDF lacks goes last;
  - the evidence checks run against that text, it is kept as the note's document text after the read, and the
    visit code it states is filled as for a scan ([0125](0125-note-codes-at-upload-and-month-first-dates.md));
  - nothing is stored before the call, so a failed read asks again; when the transcription fails the text
    layer is kept. A replaced PDF with such pages stores an empty document text, as a scan does, so its read
    looks at the PDF.
- `PROMPT_VERSION` 2026.12.5. Notes read with an earlier prompt can be read again from the note, as before.

## Consequences

- Words inside a picture on a typed page are read but cannot be quoted: they are in no text. Transcribing them
  too would take every logo and letterhead along; it was left out.
- A note already read with only its text layer keeps that text: the next read takes the stored text and does
  not look for scanned pages. A new upload of the file reads them.
- The synthetic gold set is typed PDFs without pictures, so a gold run shows the change costs nothing on typed
  notes, not that pictures and scanned pages are read well; that is checked on synthetic scanned and pictured
  notes in production.
