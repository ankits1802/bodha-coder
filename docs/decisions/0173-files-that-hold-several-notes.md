# 0173 A file that holds several notes is split by a person before any note is made

Date: 2026-12-23
Amended 2026-12-23 by [0175](0175-word-pages-and-notices-of-files-to-split.md): the PDF made from a Word file keeps its page breaks, and the inbox tells of files waiting to be split.
Amended 2026-12-23 by [0177](0177-a-file-that-could-not-be-checked-waits.md): a file that could not be checked waits too.

## Context

One PDF can hold the visits of several patients. Read as one note, it was coded as one visit and put one patient's words
on another patient's claim. The doctors say such files are seldom scanned, that two notes never share a page, and that
lab results usually follow the note they belong to.

## Decision

- **Every way in is checked.** The read of a file's fields also says whether it holds one note or several. A file that
  holds several, or that could not be read whole, waits in Files to split: from upload, bulk audit, email, the watched
  folder and the EHR. No note is made from it until a person decides.
- **Gemini proposes, a person confirms.** `ai/note_boundaries.py` reads the pages in windows and names the note of each
  page; a value counts only with its exact words on that page. The person moves the cuts, leaves pages out, or keeps the
  file as one note. Bodha never splits by itself.
- **Records are only added.** The original is kept as it came. Each confirmed split is a new revision with who made it
  and when; each note's file holds only its own pages, and its name never repeats the original's, which may name a
  patient.
- **The original stays within reach.** A split note shows its original file and its pages to an admin, a coder or the
  person who sent it, and each opening is logged. Providers, provider links, blind audits and claim files never show it.
  The audit package holds a record of the split and not the original, which may hold other patients.
- **Correcting a split.** Voiding every note of a file returns it to Files to split. A voided note can be restored until
  the file is split again, never after.
- **Charging.** Each split note is one chart. A file split again is charged only for notes beyond the most it had in one
  split. This adds to the charging rules of [0160](0160-subscriptions-charges-and-figures.md).
- **Same day.** Two notes of one patient, provider and day in one file are two visits, each coded on its own.
- **Two of the worker's reading loops** split files ([0111](0111-parallel-reading.md)); the reader process does not.
- **Measured on files whose cuts are known.** `tools/split_set/` joins the gold set's notes into files with labs, covers,
  repeat visits, families and stamped orders, beside single notes that look like several.

## Consequences

- A Word file that holds several notes is split as the PDF made from it. A PDF with layers cannot be split and is saved
  again as a plain PDF first.
- Made files are typed, share one letterhead, and half of them restart their page numbers with each note. They hold no
  scans, handwriting or notes of other systems, so the figures are a best case.
