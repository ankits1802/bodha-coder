# 0083 Copied text across notes

Date: 2026-12-04

Context: providers paste the same paragraphs into many notes. Cloned documentation is an OIG and CMS audit
target, and in nursing-facility practices (about 3,000 notes a day at scale) the usual pattern is one
assessment pasted into notes for many patients over weeks, or one patient's history carried forward visit
after visit. The same-day check of [0018](0018-defensibility-features.md) compared whole notes of one provider
on one day (character 5-gram Jaccard at 0.85, pairwise, on request), so it missed both. The owner agreed the
design below; it amends 0018's near-duplicate rule. No model is called.

## Passages

- `core/passages.py` splits the stored `document` text into paragraphs. A line that starts with a known heading
  (followed by a colon, a dash or the end of the line) starts a section: history of present illness, interval
  history and subjective (`hpi`); review of systems (`ros`); exam, physical exam and objective (`exam`);
  assessment, plan, impression and their combinations (`assessment_plan`). Medications, allergies, vitals,
  labs and results, orders, diagnoses, problem lists, demographics and headers are known headings whose
  sections are skipped; a signature or attestation line ("Electronically signed", "Attestation" and the like)
  ends the clinical part. A heading may carry its abbreviation in brackets ("History of present illness
  (HPI):") or a second heading after a slash ("CC/HPI:"); the first of them that names a kept section names
  the section. A blank line or a numbered or bulleted item starts a new paragraph, so each problem
  of a numbered plan is its own passage. Notes read from a PDF rarely have blank lines; the headings carry
  the structure.
- A passage is a paragraph of a kept section with at least `MIN_PASSAGE_WORDS` (20) words after
  normalising: casefolded, punctuation dropped, any token with a digit (numbers, dates, doses, A1c) and a
  month name beside one replaced by one placeholder, runs of placeholders collapsed, the patient's name words
  of two or more letters dropped (an initial would drop every "a" or "I" from the note), whitespace collapsed.
  Two notes that differ only in dates, numbers and names normalise to the same words.
- A total-time statement is any sentence, in any section, with a number of minutes and "total", "spent" or
  "time". It keeps its numbers, because the same words with other minutes are not a template; it is stored
  with section `time` and matches only identical statements.

## Fingerprints

- `core/fingerprints.py`. Each practice has its own key: HKDF-SHA256 of `SECRET_KEY` (the application secret
  that already signs sessions) with "bodha passage fingerprints v1 " and the practice id as its info. Every
  value is an HMAC-SHA256 under that key cut to 64 bits, so a fingerprint cannot be reversed by hashing a
  dictionary of phrases, and two practices' fingerprints never compare. The key is never logged (its
  `repr` is empty) and no secret is stored.
- Per passage: an exact hash of the normalised words, and a 64-bit SimHash of the word 3-grams (each gram
  hashed with the key). Near copies are SimHashes at Hamming distance 3 or less (`NEAR_DISTANCE`). The
  SimHash is cut into four 16-bit bands; three differing bits touch at most three bands, so a near copy
  shares at least one band. Each band is stored as a 64-bit band key: a 48-bit salt from the practice key
  and the band's position, then the 16 bits. One GIN index over the four band keys finds candidates with
  `&&`; because the salt differs per practice and position, the index needs no practice column and one
  practice's lookups never return another's rows.
- Patient key: the keyed hash of the patient's name words without initials, sorted, with the birth date
  (empty when unknown), so "Diaz, Ana M." and "ANA DIAZ" are one patient. A note without a patient name has no patient key and never
  counts as a different patient.

## Storage (migration 0032)

| Table | Rows |
|---|---|
| `passage_notes` | one per indexed note: practice, provider, note (unique), patient key, date of service, the `note_texts` revision read, when it was indexed. Indexes: provider and date, patient key and date, date |
| `passages` | one per passage: `note_ref` (its `passage_notes` row, deleted with it) and ordinal as the key, section, start and end offsets into that text revision, word count, exact hash, SimHash, `band_0` to `band_3`, cluster. GIN index on `ARRAY[band_0, band_1, band_2, band_3]`; partial index on `cluster_id` where set |
| `passage_clusters` | one per passage that recurs: practice, first note, first seen (its date of service), `template`, `flagged_at` (when a note first crossed a threshold with it), `approved_by` and `approved_at` (set together). Partial index on practice and `flagged_at` where set |

- The note's facts sit once in `passage_notes` instead of on every passage: three 36-character ids on 15 rows
  a note would double the largest table and its indexes. No text is copied anywhere; offsets point into the
  stored note text.
- A passage seen once has no cluster; a cluster row is made when a second passage matches it, so clusters
  count recurring text only. Indexing takes a per-practice advisory transaction lock
  (`core.db.hold_transaction_lock`, `passages:<practice id>`), held to the end of the read's transaction so
  two notes read at once see each other. A note whose latest stored document text is empty is indexed with
  no passages, so a document replaced by a scan keeps none of the old document's passages. Each new passage
  finds its candidates through the band index in one query, which returns one row per cluster and fingerprint
  (its earliest), so a passage copied into thousands of notes comes back once; it keeps those with the same
  exact hash or within the Hamming distance (time statements: the same
  exact hash only), and joins the cluster of its earliest match (by date of service), else the lowest
  cluster among its matches, else a new cluster; matched passages without a cluster join it too. Clusters
  are never merged. A cluster used by `TEMPLATE_PROVIDERS` (3) providers of the practice is marked
  `template`. Counting is a `GROUP BY` over the cluster index; nothing compares notes pairwise.
- The tables hold derived data, not the record: they are rebuilt from `note_texts`, so they carry no
  append-only triggers, and the runtime role may update and delete them. `bodha_purge_practice` deletes them
  before the practice's notes.

## Signals

Constants in `services/copied_text.py`, all on the note's date of service:

| Signal | Rule | Severity |
|---|---|---|
| `same_passage` | the provider used the passage for `SAME_PATIENTS` (3) or more different patients from `PATTERN_WINDOW_DAYS` (60) days before the visit through the visit | High in the history or the assessment and plan, Medium in the exam or review of systems |
| `carried_forward` | the patient's last `CARRIED_VISITS` (3) visits in the practice, this one included and any provider, all hold the passage in the history or the assessment and plan | High |
| `time_statement` | the provider's identical total-time statement in `TIME_PATIENTS` (3) different patients' notes within the same 60 days | Medium |

A cluster marked `template` or approved by compliance raises nothing. The first time a note raises a signal
on a cluster, the cluster's `flagged_at` is set.

## Where it shows

- **Note review.** The read adds one `audit_risk` finding per signal and cluster, key
  `copied_text:<signal>:<cluster>`, action `info`, default choice keep, severity High or Medium and never
  Critical, so it never sends a note to compliance or stops anything by itself. Its title is computed when
  the note is read, for example "This assessment and plan also appears in 8 other patients' notes by Elena
  Varga since 3 Nov 2026"; its evidence is the passage from this note's text, highlighted in the note like
  other evidence (warn tone); its detail carries `source: copied_text`, the signal, cluster, section,
  offsets, text revision, notes, patients and since. Editing the billed codes keeps it (the findings are
  derived again with the current counts). The finding is part of the read's record and keeps the counts of
  that moment; notes read before the pattern crossed its threshold carry no finding, and Compliance shows
  the whole pattern.
- **Compliance, Copied text.** `GET /api/compliance/copied-text?month=` (admin and compliance; the
  practice's current month by default) lists, per provider, each cluster that crossed a threshold, is not a
  template and is not approved, where the provider used it for three or more patients, or three or more
  visits of one patient, with dates of service from 60 days before the month through its end and at least one
  in the month; voided notes are left out. Each pattern has its section, notes, patients and first and last
  dates, and the provider the number of the month's visits in any pattern. It writes `listed copied text`.
  `GET /api/compliance/copied-text/{cluster}?provider_id=` returns the passage, cut from the earliest note's
  stored text, and the provider's notes with it, and writes `opened copied text` naming that note.
  `POST /api/compliance/copied-text/{cluster}/template` marks the cluster an approved template (who and when
  on the cluster, `approved copied text template` in the activity log); it then raises nothing more and leaves
  the list. Findings already recorded stay on their notes.
- **Providers by month** ([0069](0069-providers-by-month.md)) gains `copied_text`: the provider's visits in
  the month that belong to a listed pattern, counted by the same function.
- **For the morning email.** `services.copied_text.count_new_patterns(db, practice_id, *, since)`: clusters
  of the practice whose `flagged_at` is at or after `since`, not templates and not approved.
- **For the E/M engine.** `services.copied_text.is_templated_time(db, note_id)`: true when the note's
  total-time statement raises `time_statement` now; false for a note with no indexed text. The read indexes
  the note before building findings, so the engine can ask it and treat that time as not verified.
- **Same day.** The day's cloned-text flag and pairs now come from the index: two notes of the provider's day
  are a pair when they share a cluster that is not a template or approved (time statements left out);
  `similarity` is the share of both notes' passage words in shared clusters; `compared` counts the day's
  notes with passages. The response shape of 0018 is unchanged; the character-shingle check is removed.

## Retention, backfill and cost

- The worker deletes, every night and one worker at a time, the rows of notes whose date of service is more
  than `PASSAGE_RETENTION_DAYS` (180) old and of voided notes, then each practice's clusters left without
  passages. Both deletes take the practice's indexing lock, as does marking a cluster crossed, so a read and
  the prune never wait on each other's rows. A template or approval lapses once its passage goes 180 days without use.
  Until the nightly run, a voided note's passages still count. A restored note is indexed again on its next
  read or by the backfill.
- `python -m app.scripts.backfill_passages [--practice ID] [--days 180] [--batch 500] [--refresh]` indexes
  existing notes by date of service, one transaction per note, and sets `flagged_at` to the note's read time,
  so a backfill does not appear as new patterns in the morning email. It is safe to run again. A note already
  indexed from its current text is left alone unless `--refresh` asks for its fingerprints again.
- The worker also catches up on its own: every 5 minutes it indexes read notes of the last 180
  days that have no `passage_notes` row (`passage_backfill.unindexed_notes`, oldest date of service first,
  the same `backfill_note`), so notes read before migration 0032 are indexed after a deploy without a
  one-off task. It takes batches of 200 and keeps going for up to 2 minutes while each batch is indexed in
  full, so a large backlog clears in about a day rather than ten (amended 2026-12-05). A note that fails is
  logged, ends that pass, and is tried again on the next one.
- Changing `SECRET_KEY` changes every fingerprint: run the backfill with `--refresh` after a rotation, or old
  and new passages will not match. Refreshed passages form new clusters, so approved templates need
  approving again.
- Sizing at about 15 rows a note: 3,000 notes a day for 180 days is 540,000 notes and about 8 million
  passages. A passage row is about 120 bytes (about 1 GB), its key about 0.2 GB, the band index 0.1 to
  0.4 GB (each practice has at most 262,144 band keys, so it grows with the number of practices), the cluster
  index and clusters under 0.2 GB, and `passage_notes` with its indexes about 0.15 GB: about 1.5 to 1.9 GB.
  That is above the first estimate of 1 to 1.5 GB because the four band keys are their own columns (32 bytes
  a row) so that the GIN index needs no practice column; a per-practice number on each row could replace them
  later.
- Per note: splitting, normalising and about 600 HMACs take under 2 ms; the SimHash loop a few ms in Python;
  then one advisory lock, one band-index query (true matches plus about one random candidate per 65,536 of the
  practice's passages per band key), one batch insert and a few updates.

## What follows

- SimHash at three bits catches small edits in long passages; short passages differ by more bits after one
  changed word, so most copies are caught by the exact hash after normalising.
- A cluster is a passage's text as first seen; a passage edited a little at a time can drift into a new
  cluster, which then counts on its own.

Amended by [0099](0099-copied-text-window-follows-repeat-visits.md): the 60-day window is now the practice's copied-text window,
the longer of 60 days and its longest repeat-visit window, at most 180 days.
