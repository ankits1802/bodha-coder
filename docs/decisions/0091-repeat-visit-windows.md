# 0091 Repeat visits checked against windows the practice sets

Date: 2026-12-05

Context: the owner and two physicians asked for a check of a provider seeing the same patient again and again
for the same problem with no change in management (dizziness every second or third day, the same plan each
time). Frequent visitors need short windows and specialists who see a patient monthly need long ones, so the
physicians asked for several windows checked together, "not either-or but all". [0087](0087-wider-screens-and-quicker-setup.md)
left the windows for the owner's answers; this records them. The copied-text index of
[0083](0083-copied-text-across-notes.md) already knows each read note's provider, keyed patient and date of
service and fingerprints its assessment and plan, so no model is called and no new text comparison is made.

## Setting

- **Windows.** Each window is "N visits within D days": 2 to 50 visits, 1 to 365 days, at most 5 windows, no two
  with the same days, kept sorted by days. Every window is checked on every note. A practice with no saved
  value checks `3 visits in 7 days`, `6 in 30 days` and `10 in 90 days`. An admin may remove every window;
  then nothing is checked, and the panel says so.
- **Specialties not checked.** Up to 20 names of 1 to 80 characters (the length of `providers.specialty`),
  each once in any case; a provider whose specialty matches one, ignoring case and outer spaces, is not checked.
  A provider without a specialty is checked.
- **Storage without a migration.** `practices.setup["repeat_visits"]` =
  `{"version": 1, "windows": [{"visits", "days"}], "skip_specialties": [...]}`, beside the other keys of the
  practice's setup JSON (`appeal_days`, `charge_schedule`, `first_run`), written under a row lock like
  `appeal_days`. The version is checked on every read; an unknown version or a value the rules above refuse
  fails loudly rather than falling back to the defaults.
- **API.** `GET /api/practice/repeat-visits` (every practice role) and `PUT` (admins) with
  `{windows: [{visits, days}], skip_specialties: [...]}`, both answering the saved value; both fields are
  required. The body is checked by Pydantic (ranges, at most 5 windows and 20 names) and again by the service
  (the same days twice, a name listed twice); a refusal is 422 and nothing is saved. Activity
  `repeat visits saved` with the windows and the specialties.

## Signal

`services.repeat_visits.repeat_visit_findings(db, note, billed)` runs where the copied-text findings are built:
after the note is indexed when it is read, and again when its billed codes are edited.

- **Primary diagnosis.** The first ICD-10-CM code in the note's billed codes, as billed (the claim's first
  diagnosis, without the manifestation reordering of claim pointers). A note with none is not checked. Earlier
  visits use their latest billed code set.
- **Visits.** The `passage_notes` rows of the same practice, provider and patient key whose date of service lies
  in the longest window ending on this note's date, leaving out voided notes, then those whose primary
  diagnosis is this note's. A note without a patient key (no patient name) is not checked. Notes dated after
  this one never count.
- **Windows.** A window of D days holds the note's date and the D − 1 days before it; its count includes this
  note. A window is reached when its count is at least its visit number. When any is reached, the reported
  window is the shortest one reached.
- **Unchanged plan.** The previous visit is the latest other counted visit (by date, then index order). The
  plan is unchanged when both notes have assessment-and-plan passages and every one of each note's passages
  has a copy in the other by the 0083 rule: the same exact hash, or SimHashes within 3 bits. Templates and
  approved clusters count here: a template plan still repeated visit after visit is still no change.
- **Finding.** One `audit_risk` per note, key `repeat_visit:<code>`, action `info`, default choice keep,
  severity Medium. Title "Seen 3 times in 7 days for R42 with the same plan"; reasoning neutral; evidence the
  note's assessment-and-plan passages cut from its indexed text; detail `source: repeat_visit`, `code`,
  `section`, `days`, `seen`, the counted `dates` of the reported window, `previous`, every window with its
  count, and `text_revision`. No patient name.
- **Routing.** As copied text: Medium is never Critical, so the finding never sends a note to compliance by
  itself and `services/routing.py` is unchanged; the coder sees it among the audit risks and flags the note
  for compliance when it holds.

## Where it shows

- **Settings → Setup → Features**: a Repeat visits panel below Level changes.
- **Note review**: an audit risk like the others, labelled Repeat visits (copied text now reads Copied text),
  its plan marked in the warn highlight.

## What follows

- Per note: one indexed lookup of the note's `passage_notes` row, one query over the patient's visits by the
  provider within the longest window (index `ix_passage_notes_patient` on patient key and date), one for their
  billed code sets, one for two notes' passages and one for the note text. Nothing scans the practice.
- A passage needs 20 words after normalising, so a short plan has no passages and raises nothing, and a short
  line added to a long plan can go unseen. Normalising replaces numbers, so a changed dose reads as the same
  plan; the coder decides.
- An earlier visit read after this note is not in this note's finding until the note is derived again (its
  billed codes edited, or read again); the finding keeps the counts of its read, as copied text does, and a
  later visit raises its own.
- `passage_notes` keeps 180 days ([0083](0083-copied-text-across-notes.md)), so a window longer than that sees
  only the last 180 days of visits.
