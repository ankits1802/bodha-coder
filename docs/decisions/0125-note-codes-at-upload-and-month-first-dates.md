# 0125 Visit codes a note states, from the upload table on, typed dates read month first, and exam findings written without a label

Date: 2026-12-15

## Context

On the call of 15 December a clinical customer pointed out that his sample notes say "CPT coded - 99306" (or 99310)
on their first line, yet Bodha showed no billed code for them. Production showed why: those notes were read on 14
December before the scan for a visit code written in the note was released (19:05 UTC), and nothing reads a note
again on its own, so they kept no billed code and the note screen only offered Read again. Notes read since take the
code from the note. The upload table still said "without codes" for such a file, because page one was not scanned.

The same day the owner asked that dates typed as numbers be read the way US practices write them.

## Decision

- **The upload table shows the code a note states.** The page-one preview returns `note_code`, the visit code
  `visit_code_in_note` finds on page one (as text, modifiers joined with a hyphen). The row shows it in Billed codes
  with "Read from note" under it, counts the file as ready, and a project limited to codes leaves the file out when
  the code is outside them, as it does a typed code. Left untouched, the upload sends no billed code, so the read
  takes the code from the note and the note screen keeps saying Read from the note. Typing over it makes it a typed
  code. A code in the file name still fills the field first.
- **Notes read before the scan.** The three open sample notes read before the release were read again on 15 December
  at the owner's word, from the server as Read again does (reason "billed code in note").
- **Typed dates are read month first.** `parseCalendarDay` reads `03/04/2026` as 4 March and refuses `27/11/2026`;
  ISO and written dates (`27 Nov 2026`) read as before, and the app still writes dates as `27 Nov 2026`.

- **Exam findings written without a label count their system.** A prose exam ("No distress. Mildly prolonged
  expiration, no wheeze or crackles. Heart regular. No edema.") counted one system, so a project rule on fewer than
  four exam systems flagged a three-system exam. This extends 0121's exam systems: a sentence of the exam that no
  system label opens and that follows no labelled system now counts the system of each finding it names
  (`EXAM_FINDINGS` in `codes/documentation_terms.py`: distress constitutional, PERRL eyes, supple neck, crackles
  respiratory, murmur and edema cardiovascular, bowel sounds gastrointestinal, CVA tenderness genitourinary, range
  of motion musculoskeletal, rash skin, alert and oriented neurological, mood psychiatric, lymphadenopathy
  hematologic/lymphatic, and so on). A sentence that says a part was deferred or not assessed adds nothing. Under a
  label nothing changes: "HEENT: PERRLA" is still one system and "Extremities: no edema" still musculoskeletal.
- **Heart rate is a vital sign.** Scanned notes write their vitals inside the exam as "Heart Rate: 72 Beats/Min",
  which read as a heart exam, so a note whose exam held only vitals showed "Exam: 1 system". "Heart rate" or
  "respiratory rate" followed by a colon or a number no longer opens a system, and beats or breaths per minute are
  read as part of a vital sign, so "Cardiovascular: HR 72 beats/min" counts as vitals only.

## What follows

A visit code stated only on a later page still fills at read time, not in the upload table. A coder who typed
day-first dates must now type them month first. The note screen measures the exam each time it is shown, so its exam
count changes for every note at the release; a project's rule hits on exam systems change when the note is read
again or the project's rules are checked again (a rule approved, edited or removed).

## Amended 2026-12-16

Visit codes a note states and typed dates are read by the per-file Gemini call, which is told to read a numeric date month first ([0135](0135-gemini-reads-upload-fields.md)).
