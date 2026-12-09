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

## Amended 2026-12-06

A review of the first build found four faults, and the owner answered the open question on the audit switch
(P2). This section replaces the rules above where they differ.

- **More than three a week.** The meeting of 5 December asked for "more than three a week, except
  cardiology", and a window is reached at its visit number, so the default week window is `4 visits in 7
  days`: the fourth visit raises the finding, not the third. 30 and 90 days are unchanged. `Cardiology` is a
  default specialty not checked (specialties are free text on the provider, matched ignoring case). Both
  apply only to a practice with no saved value; a saved value is never rewritten.
- **Hospital rounds.** Daily rounds in a hospital are routine, so a note whose place of service is inpatient
  (21) is not checked against windows of 7 days or fewer (`ROUNDING_WINDOW_DAYS`) unless the practice turns
  on **Include hospital rounds**. Nursing facility visits (31, 32) are always checked: frequent visits there
  are what the meeting asked to flag (0094 narrowed this from all facilities); longer
  windows still apply. The setting is version 2 of `practices.setup["repeat_visits"]`, adding
  `include_facility_rounds` (default off). A version 1 value, saved before the setting existed, reads with it
  off; any other version, or a value that is not true or false, fails loudly. A save writes version 2. GET and
  PUT carry `include_facility_rounds`, and PUT requires it. No migration: the setting lives in the setup JSON.
- **Specialties one per line.** The panel split names on commas, so "Surgery, General" could not be listed. It
  takes one name per line; the API was already a list.
- **Order no longer matters.** A note's finding counts the visits dated on or before it, and it used to be
  built only when the note was read or its billed codes edited, so a backlog read Friday, Wednesday, Monday
  raised nothing. Now, after a note is indexed on its read and after its billed codes are edited,
  `services.repeat_visit_refresh.refresh_later_visits` derives the repeat-visit finding again for the
  provider's other notes of the same keyed patient dated from this note's date through the longest window
  after it, any diagnosis, that are still `ready`. Notes being read are left alone: their read indexes under
  the same per-practice lock and derives its own finding after this one commits. Approved, exported and
  voided notes keep the finding they had. A note whose finding changes is locked, checked again and given a
  new analysis revision with reason `repeat_visits` that copies the read's report and every other finding
  (findings are append-only), then placed again; a note whose finding is unchanged gets nothing new.
- **Saving the settings** derives the finding again the same way for every `ready` note of the practice, in
  the save's transaction, so a removed window, a skipped specialty or facility rounds clear old findings and
  an added window raises new ones on notes still waiting.
- **The audit switch (P2).** Copied-text and repeat-visit findings are audit findings. They are added only when
  the read asked for the audit section (`"audit"` in the analysis `context.sections`, which follows the audit
  feature under Features and the service tier), as the model's audit risks are; a billed-code edit or a
  derivation from another note keeps the read's choice (`services.pattern_findings`). With audit off the
  copied-text index is still built and a crossed pattern still marked, so Compliance, Copied text and the
  morning email are unchanged.
- **Held from bulk approval.** The Medium severity never stopped auto-approval or sampling. A note carrying a
  copied-text or repeat-visit audit risk (`detail.source`, `services.finding.is_pattern_risk`) is now never
  auto-approved and never sampled for a review round (`routing.is_sampleable`), so a coder opens it; it still
  never sends a note to compliance by itself. This replaces "`services/routing.py` is unchanged" above.
- **Not changed: the copied-text window.** Making the 60-day window of [0083](0083-copied-text-across-notes.md)
  follow a longer repeat-visit window was considered and left. The 60 days are shared by the note's
  copied-text signals, Compliance, Copied text and its month list, Providers by month and the E/M engine's
  templated-time check; following a practice setting means passing it to all of them, beyond this change.

What follows:

- The bullet above on an earlier visit read after this note holds only once the note is approved, exported or
  voided.
- A read or a billed-code edit derives the few visits of one patient by one provider within the longest
  window, about five queries each. A settings save derives every ready note of the practice, about five
  queries each, and writes only where the finding changed.
- A derived revision changes the note's current analysis, as a billed-code edit does, so a note that left an
  ended review round and then loses its finding can be sampled again.

Amended by [0099](0099-copied-text-window-follows-repeat-visits.md): the copied-text window now follows the longest window
("Not changed: the copied-text window" no longer holds), and by [0100](0100-notes-from-outside-ai-tools.md): signs of an
outside AI tool are a third pattern risk.

Amended by [0107](0107-batch-void-sample-presets-and-window-rows.md): each window is laid out on one line, "[4] visits within [7] days" and Remove, with compact number fields.

Amended by [0107](0107-batch-void-sample-presets-and-window-rows.md) (after review): the lock a refresh takes on a
later visit is `SKIP LOCKED`, so a note another transaction holds keeps its finding until the next refresh instead
of being waited for.
