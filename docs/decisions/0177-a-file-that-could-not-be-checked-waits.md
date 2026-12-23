# 0177 A file that could not be checked waits for a person

Date: 2026-12-23

## Context

Decision [0173](0173-files-that-hold-several-notes.md) says every way in is checked for several notes. A file whose read
gave no answer, or whose text was only partly read, needs the same care as a file that reads as several: nobody has seen
whether it holds one note.

## Decision

- **One rule for files that arrive by themselves** (`several_notes.waits_for_a_person`): a file waits in Files to split
  when it reads as several or unsure, when it was not read whole (over 30,000 characters, or a scan with more unread pages
  than the first five and the last), or when it has more than one page and no answer says it is one note. The email, folder
  and EHR routes all use it. A page never holds two notes, so a file of one page goes on without an answer.
- **Scans are read first.** The folder and EHR routes send scanned pages to the page reader before Gemini is asked, as
  email and upload do. The page reader travels with the file reader (`FieldReader.pages`).
- **Replacing a note's PDF** is refused when a file of more than one page was not read; the person can try again.
- **Upload keeps today's flow** when there is no answer, because a person is placing the file.
- **Bodha approves on its own only a note whose file is known to be one note** (`several_notes.is_one_note`): an answer
  says one and none says several, or a person split the file or kept it whole.
- **A refused request is an error and raises the alarm** that schema fallbacks raise, on the first one.
- **Page reading for a split tries the pages left again**, in up to four rounds within the same ten minutes.
- **A file that cannot be split is marked failed** and the next one goes on, whatever the reason; only an unreachable
  store or database is tried again.
- **A split is not changed while its notes are being made** (`source_splits._notes_arriving`).

## Consequences

- A long single note that arrives by email, folder or EHR waits for a person, who keeps it as one note.
- While Gemini cannot be reached, chart documents of more than one page wait too. They are not lost and need no resend.
