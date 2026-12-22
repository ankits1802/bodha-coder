# 0068 Word (.docx) notes are set into a PDF where they arrive

Date: 2026-11-30

Context: the 2026-11-28 review call asked for Word notes beside PDFs, since some practices keep visit
notes as documents rather than scans. Every later step (page-one matching, the stored document, text
extraction, the model's attached PDF, the viewer, defense packets and audit packages, file checksums and
duplicate detection) is built on one PDF per note. Legacy `.doc` (the binary Office format) was ruled
out on the call.

## Choices

**Convert at the boundary, keep the pipeline PDF-only.** `services.note_files.note_file(name, data)` is
the one gate every entry point passes: manual upload and its preview (`uploads.create_upload`,
`upload_preview.preview_files`), the watched folder and email intake (`uploads.received_file`), the EHR
pull (a `DOCX` attachment, preferred after PDF and before HTML and text) and Replace PDF
(`records.replace_document`). A PDF passes as it is. A Word file becomes a PDF and nothing downstream
changes. The file name shown to people stays the name that was sent.

**Pure Python, no new dependency.** The note is read from `word/document.xml` with lxml (already pinned
for SAML) through the hardened parser, now `adapters/safe_xml.py` shared by SAML and Word, and rendered
with the existing `pdf_writer` (reportlab) in reproducible mode. python-docx would add a dependency only
to walk two element types; LibreOffice would add hundreds of megabytes to the image and a process to
sandbox. What is carried: body paragraphs and tables in document order (content controls, inserted text,
hyperlinks and field results included; deleted text, field codes, tab-stop definitions and the
`mc:Fallback` copy of text boxes left out), header and footer parts once each, one-column layout tables
as plain paragraphs, and `≥ ≤ → ←` written as `>= <= -> <-` because the standard Helvetica cannot draw
them. Images, comments, footnotes and styling are not carried; the original keeps them. A multi-column
table with a cell taller than a page cannot be laid out by reportlab, so that document is drawn again
with every table row as one line of text, cells joined by ` | `.

**The same file gives the same PDF.** Reproducible rendering means a Word note uploaded twice gives the
same SHA-256, so the existing duplicate rule (`uq_notes_practice_file` on the PDF's checksum) holds and
`notes.file_sha256` still describes the stored document that sealing, analyses and snapshots reference.

**The original is kept next to the PDF, without a schema change.** `object_store.word_original_key`
derives `document.docx` and `document-r{n}.docx` from the PDF key, so no column is needed: the file
sweep treats it as a note file (kept while the note exists), the audit package adds every original it
finds, and retention removes it with the practice. The intake folders keep what arrived (`processed/` and
`rejected/` hold the `.docx`), and an email file outcome reports the SHA-256 and size of the attachment
as sent.

**Untrusted input is checked before it is read.** By content, not name: `%PDF` is a PDF; a ZIP is opened
as OOXML and must hold `[Content_Types].xml` declaring `/word/document.xml` as a WordprocessingML main
document; an OLE compound file is refused as an older Office file, or as password protected when it
carries `EncryptedPackage`; anything else is "not a PDF or a Word (.docx) file". Refused as well: a
macro-enabled main part or a `vbaProject.bin` part, encrypted ZIP entries, more than 2,000 parts, a
declared unpacked size over 64 MB, any part over 16 MB when read and more than 64 MB read in all (the
read is bounded, so a part that lies about its size stops at the limit), a document with no text, and a
file over `MAX_UPLOAD_MB` before it is unpacked. Every refusal names the file and what to do.

## Consequences

- File-name parsing strips `.docx` as it does `.pdf`, so a billed CPT in the name survives the checksum
  rename.
- Email intake's message refusal `no_pdf` keeps its stored value and now means no PDF or Word attachment.
- The web pickers and the drop overlay accept `.pdf` and `.docx` (`lib/noteFiles.ts`).
- Reading the original back is possible only through the audit package for now; no screen offers it.

Amended by [0102](0102-engineering-leftovers-of-6-december.md): note review offers **Original Word file** when the current document arrived as `.docx`.

Amended by [0153](0153-limits-on-reading-files-and-requests.md) (2026-12-22): Word files are read in a process of their own, with limits on time, memory and length.
