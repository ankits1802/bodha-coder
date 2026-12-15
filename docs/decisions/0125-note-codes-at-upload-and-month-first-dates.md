# 0125 Visit codes a note states, from the upload table on, and typed dates read month first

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

## What follows

A visit code stated only on a later page still fills at read time, not in the upload table. A coder who typed
day-first dates must now type them month first.
