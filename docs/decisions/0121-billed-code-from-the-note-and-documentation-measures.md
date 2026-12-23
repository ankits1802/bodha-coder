# 0121 The billed visit code from the note, an explicit visit type that keeps its family, and ROS and exam measures

Date: 2026-12-14

## Context

A physician uploaded nursing facility notes whose text states the billed visit code, and every one showed "Visit
code missing" (an E/M finding with action `add`). Read-only queries on that practice (11 notes in 3 days,
aggregated, no patient data here) found:

- **Billed codes were empty at upload on all 11.** Billed codes are filled from the upload form, else from the file
  name (`uploads.billed_codes_for`; the upload preview pre-fills them from the file name only,
  `upload_preview._view`). Email intake, the watched folder and the EHR pull send no billed codes, so they too have
  only the file name, and the EHR arrival name never carries a code.
- **Nine file names were `<name> - <n> - <code>.docx.pdf`.** `parse_note_filename` stripped only the last
  extension, so `99214.docx` failed the code pattern. Two names carried no code.
- **The code is in every stored text**: 19 mentions in 10 notes, one distinct code per note, top ("CPT coded") and
  bottom ("CPT codes code"). The reading never looked: `analysis._read_inputs` read the stored billed set only, and
  the one text scan (`stated_codes`, [0110](0110-visit-level-fixes-of-12-december.md)) stopped when nothing was
  billed.
- **An initial visit read as subsequent.** One note, an initial nursing facility visit with Initial chosen at
  upload, was given 99309 (subsequent, Moderate); read again it gave 99305 (initial, Moderate). The model is told a
  visit type a person or the upload setting gives is ground truth, but nothing enforced it: the supported level
  takes its family from the model's code (`visit_level.supported_level`).

The physician also asked for two documentation measures in note review: "ROS minimal" and "physical exam N systems".

## Choice

### 1. File names

`parse_note_filename` strips any run of `.pdf`, `.docx` and `.doc` that ends in `.pdf` or `.docx`, so
`x - 1 - 99214.docx.pdf` gives 99214. A bare `.doc` name still gives no code: Bodha never reads a `.doc` file
([0068](0068-word-notes.md)).

### 2. One scanner of the visit codes a note states

`codes/note_codes.py` is the one home; `stated_codes` (the "Note documents 99310; claim bills 99309" item) now
uses it instead of its own pattern.

- A visit code is exactly five digits, 9xxxx, an E/M family level (`codes.em.is_em_code`), on word boundaries, not
  inside a longer digit run, a decimal, a date with slashes or a ZIP+4. A code right after `WA`, `Washington`,
  `ZIP` or `postal code`, `MRN`, `ID`, `account`, `acct`, `room`, `phone`, `fax` or `#` is not a visit code
  (Washington ZIP codes 990xx to 994xx overlap the E/M codes).
- It is stated when (a) a label (`CPT`, `code`, `codes`, `coded`, `E/M`, `level`, `bill`, `billed`, `billing`,
  `charge`, `charges`, `charged`, `visit`, `service`) stands before it on the same line, within 30 characters and no
  full stop between, or a stated code on that line does (so `CPT: 99309, 99310` is two codes); (b) it is alone on
  its line under a line that ends with a label (`CPT coded` then `99214`); or (c) it starts or ends one of the last
  12 non-empty lines (a signature or billing block). "CPT coded", "CPT codes code", "CPT code - 99306",
  "E/M 99306", "Billing: 99306-25" and "Level of service: 99306" all read.
- `visit_code_in_note(text)` gives the billed visit code only when every visit code written anywhere in the text,
  stated or not, is one and the same code and at least one mention is stated. Two different codes, or a range
  (`99304-99306`), give none: Bodha never guesses between them. The same code at the top and the bottom is one.
- Modifiers written with the code (`99306-25`) are kept when they are visit modifiers
  (`codes.modifiers.VISIT_MODIFIERS`) and every mention that carries modifiers carries the same ones; otherwise
  the code is taken without them.

### 3. The billed visit code from the note (no migration)

- When a note is read and its latest billed set has no E/M code, and no person has edited its billed codes,
  `services/billed_from_note.billed_with_note_code` scans the document text (the extracted text of the note, never
  an addendum). One code becomes a new billed revision: the earlier codes with the visit code first, reason
  `note`, no actor. The visit type then follows it exactly as a billed-code edit does
  (`visit_types.follow_billed_codes`: unless a person ever set the visit type, recorded as "from billed code
  99306" by Bodha), so 99306 makes the visit a nursing facility initial visit and the model is told the code and
  where the visit type came from.
- This runs in `analysis._read_inputs`, before the model call and the level comparison, for every channel
  (upload, watched folder, email intake, EHR pull) and every read, including a read again. A scan with no text
  layer has its text only after the model reads it: the scan then runs on that text before the findings are
  built, and when it moves the visit type the note is not placed but queued and read again (reason
  `visit_type`), as after a billed-code edit, because the visit type steers the reading.
- A person's removal wins: once a person edited the billed codes the note's code is never filled again.
- `codes_edited` now means a person edited the billed codes (a revision after the first with an actor), so a
  revision Bodha took from the note neither stops automatic approval nor keeps the note from sampling.
- Evaluation runs read the claim as uploaded with the same fill (`with_note_visit_code`), so a repeated review
  sees what the reading saw. Blind audits still read the claim exactly as uploaded
  ([0053](0053-blind-audits-read-the-claim-as-uploaded.md)).
- `NoteDetail.note.billed_source` is derived, not stored: `none` when the latest billed set has no E/M code,
  `note` when that set's reason is `note`, else `upload` (the upload form, a file name, intake, the EHR, or a
  coder's edit in the billed codes editor). With `none` the E/M finding still shows the suggested level, and the
  comparison happens once the coder adds the code. The billed revision is a `CodeSet` row with reason `note`, so
  the history shows where the code came from. Considered and refused: a column (a migration for a fact the code
  sets already hold) and the analysis JSON (the claim, estimates, placement and worklists read the billed code
  sets, and would disagree with the finding).

### 4. A visit type a person chose keeps its family

`services/chosen_visit_types.visit_type_visit`, after the telehealth recoding: when the visit type binds, an
answer in the sibling family is recoded in the family of the visit type at the same MDM level (or the same time
when the level was read by time), with the reason first in the finding (`codes.em.visit_type_family_code`, the
pairs in `SIBLING_FAMILIES`: office and home new and established, nursing facility and hospital initial and
subsequent). 99309 under Initial gives 99305, 99307 gives 99304, 99213 under New patient gives 99203.

- It binds when a person chose the visit type (`person`: a per-file choice at upload or a change on the note), or
  when the upload or intake setting names it and the billed visit code's visit type is the same (`setting`
  agreeing with the claim). The batch select at upload is a setting: it defaults to Established patient and is
  sent for every file, so alone it cannot tell an initial nursing facility visit from a subsequent one and binds
  nothing. A visit type taken from the billed code (`billed_code`) binds nothing either, as the prompt lets the
  reading code the family the note shows ([0117](0117-engine-fixes-after-review.md)).
- Discharge, same-day stay, consultation (Medicare codes consultations in the other families), emergency and
  critical care have no sibling and are left as read. The gold set uploads with a per-file visit type, so its
  readings now always keep their case's family; nothing about the expected codes changes.

### 5. Documentation measures

`codes/documentation.measure_documentation(text) -> DocumentationMeasures` (`ros_sentences`, `exam_systems`,
`vitals_only_systems`, then `ros_words`; `ros_minimal`, `exam_count`).

- **Sections.** A header starts a line (after a bullet) and is followed by a colon, a dash or the end of the line:
  "Review of systems", "ROS"; "Physical exam(ination)", "Exam(ination)", "PE", "Objective". A section ends at the
  next known header (Assessment, Plan, A/P, Impression, Data, Labs, Results, Imaging, Medications, Allergies, HPI,
  History, Chief complaint, Subjective, Diagnoses, Orders, Procedures, Follow up and the like, or another ROS or
  exam header). "Vitals" ends a ROS but stays inside an exam. All exam sections of a note count together, so an
  Objective followed by a Physical exam is one exam. "Exam was limited" or "had a PE" in prose open nothing.
- **ROS.** Sentences end at `.`, `!` or `?` followed by a space, or at a line break; "98.6" is not a break. ROS is
  minimal when it has at most one sentence (`MINIMAL_ROS_SENTENCES`) or at most eight words
  (`MINIMAL_ROS_WORDS`). None when the note has no ROS.
- **Exam systems.** A system is named at the start of a line or of a sentence: its label then a colon or a dash,
  or, except for the ambiguous labels (general, appearance, head, back, chest, allergic, ext), a space and its
  findings ("Lungs clear"). "No skin breakdown" under Extremities is not skin. The catalogue (`SYSTEM_LABELS`) is
  the organ systems of the 1995 and 1997 CMS Documentation Guidelines for Evaluation and Management Services
  (constitutional; eyes; ears, nose, mouth and throat; cardiovascular; respiratory; gastrointestinal;
  genitourinary; musculoskeletal; skin; neurological; psychiatric; hematologic, lymphatic and immunologic, which the
  review of systems splits into hematologic/lymphatic and allergic/immunologic, with endocrine) and the 1995 body
  area neck. HEENT, head, ears, nose, mouth and throat count as one system, `ent`; eyes count on their own; chest
  is respiratory, abdomen gastrointestinal, extremities, back and spine musculoskeletal. Names are lower case, in
  note order, each once; a label with nothing after it is not counted. `exam_count` counts every system named,
  vitals-only ones included. None when the note has no exam.
- **Vitals only.** A system whose every line holds only vital signs with numbers (BP, HR, pulse, RR, SpO2,
  temperature, weight) and nothing else ("Cardiovascular: BP 130/80, HR 72") is in `vitals_only_systems`.
- **Exposed** as `NoteDetail.documentation: {ros: {sentences, minimal} | null, exam: {systems, count, vitals_only} |
  null} | null`, computed on each note detail from the latest document text: the extracted text the reader used,
  OCR text included for scans, never an addendum (these measures describe the note as written at the visit). Null
  when the note has no text yet. Computed, not stored: the rule is cheap and pure, it works for notes read before
  this change, and a rule change needs no stored-format version or migration.

## Follows

- Amends [0110](0110-visit-level-fixes-of-12-december.md) (the note-code check reads with the shared scanner; the
  visit type also follows a code taken from the note; `codes_edited` counts a person's edits only).
- Notes already read keep "Visit code missing" until they are read again: every read (a changed visit type, a
  payer change, a new prompt, a failed read retried) now scans the text. A coder can also type the code in the
  billed codes editor, which compares at once.
- No migration, no prompt change, `PROMPT_VERSION` unchanged. The API gains `NoteHeader.billed_source` and
  `NoteDetail.documentation` (`frontend/openapi.json` and `src/lib/api/schema.ts` regenerate with them), and a
  billed code-set revision can carry reason `note`.
- Files: `backend/app/codes/note_codes.py`, `documentation.py`, `em.py`, `billing_codes.py`;
  `backend/app/services/billed_from_note.py`, `chosen_visit_types.py`, `stated_codes.py`, `analysis.py`,
  `code_sets.py`, `visit_types.py`, `review_actions.py`, `evaluation_runs.py`, `finding.py`,
  `coding_conventions.py`, `findings.py`, `note_view.py`; `backend/app/api/responses/notes.py`.
- Tests: `backend/tests/codes/test_note_codes.py`, `test_documentation.py`, `test_visit_type_families.py`,
  `test_code_libraries.py`; `tests/services/test_chosen_visit_types.py`; `tests/api/test_billed_from_note.py`,
  `test_note_documentation.py`.

## Amended 2026-12-15

### The billed code from the note

An adversarial review after the release found that a code Bodha took from the note could be approved with no
person looking, and that the scanner took numbers that were not the billed code. A code read from text is a guess
about billing, so the rule is now that a person confirms it, the scanner refuses what it cannot be sure of, and the
upload always wins.

- **A person confirms a code read from the note.** The model is given the filled code as billed, so its
  agreement is not independent, and a filled code that equals Bodha's level is placed as Matches the note.
  `billed_from_note.visit_code_from_note` (the note's `billed_source` is `note`) now keeps the note from automatic
  approval (`auto_approval._eligible_but_for_the_visit`) and from sampling (`placement._kept_from_sampling`).
  Round approval asks again for each note (`round_approval._approvable`) and releases such a note as skipped,
  because `notes.sampleable` is stored at placement and a note placed before this change can still hold true.
  `codes_edited` still means a person's edit, because the refill depends on it. The same guard stops automatic
  verdicts and rounds on audit-project notes. A person can still approve such a note, alone or with Approve
  together.
  Notes Bodha approved automatically from a filled code between 14 and 15 December are not reopened by this
  change.
- **The scanner refuses more.**
  - `visit` is no longer a label. "Seen at visit 99213 last week" and "Next visit 99309" named another visit,
    and "visit code" and "visit level" still read through `code` and `level`.
  - A closing line counts only with a label or a signature on that line (`Jane Roe, MD 99310`,
    `Electronically signed: 99309`). A code that merely starts or stands alone on one of the last 12 lines no
    longer counts. That line was a ZIP code ("Spokane, WA" then "99204"), a fax number's next line, a street
    number, or, in a note of 12 lines or fewer, the letterhead. "Electronically signed by Jane Roe, MD" then
    "99306" and "99305 Initial nursing facility care" now give no code; the test says so.
  - A code is written but never stated when the word right before it is `no`, `number`, `num`, `nbr`, `bed`,
    `unit`, `pager`, `box`, `suite`, `ste`, `apt`, `full code` or `code status` (so "Visit No: 99213" and "Code
    status: Full code Bed: 99213"); when `address`, `addr`, `street`, `avenue`, `blvd`, `boulevard`, `suite`, `PO
    box`, `zip` or `postal` stands anywhere earlier on its line ("Billing address: PO Box 99204"); when an unchecked
    box (`[ ]`, `( )`, `☐`, `□`) stands right before it ("Billing: [ ] 99309"); and when `next`, `last`, `prior`,
    `previous`, `preceding`, `earlier`, `upcoming`, `future`, `ago`, `yesterday` or `tomorrow` stands between its
    label and the code or in its own clause after it ("CPT code from last visit: 99213", "Billing: 99213 two
    weeks ago").
  - A line under a label counts only when that label line passes the same screens ("Zip code" then "99204",
    "Last visit code" then "99213" and "Billing: [ ]" then "99309" give none).
  - A refused code is still written, so it stops a different stated code from being taken, and a refusal never
    makes a fill happen that did not before. `stated_codes` reads the same scanner, so "Note documents 99204;
    claim bills 99309" no longer comes from a number the note does not state.
- **The upload always wins.** `with_note_visit_code` fills only when the billed set is empty. A claim uploaded
  with a procedure alone (20610) keeps it and is not offered Read again for the code in the note
  (`code_waiting_in_note` asks the same question as the fill).
- **The provider's level request counts the code read from the note as billed.** A snapshot's `billed_original`
  is `code_sets.received_revision`: the upload with Bodha's own later revisions (reason `note`, and `document`
  below), before any person's edit. It used to be revision 1, the empty upload, so a note that said 99309 and was
  approved at 99308 asked the provider to approve a raise instead of accepting a lower level. Snapshots written
  before keep what they stored.
- **A replaced PDF is scanned again.** When the PDF is replaced and the latest billed revision is reason `note`,
  `billed_from_note.withdraw_note_fill` writes a new billed revision, reason `document`, no actor, holding the
  codes from before the fill (append-only: nothing is updated or deleted). The next read scans the new text. A
  person's edit is never withdrawn. A visit type the withdrawn code set stays as it was until another code moves
  it or a person changes it.
- **Project rules see the filled code** of a scanned note: `analysis._keep_read` passes the codes after the fill.
- **`billed_source` gains `edited`.** The source is that of the revision that first carried the latest billed
  visit code, followed back while the visit code is the same: `note` (Bodha read it from the note), `edited` (a
  person typed it in the billed codes editor; "Entered by a coder"), else `upload`; `none` when the latest set
  has no visit code. A diagnosis added beside an uploaded 99214 keeps "From the upload".
- **The To fix card agrees with Read again.** With no billed visit code it says "The note states a visit code;
  read again" when `analysis.code_in_note` is true, else "No visit code on the upload or in the note". A claim
  that bills a procedure and no visit code shows no warning card.
- History names the new revisions: reason `note` reads "Read from the note", `document` reads "PDF replaced".
- No migration. The API's `BilledSource` gains `edited` (`frontend/openapi.json` and `src/lib/api/schema.ts`
  regenerated).
- Tests: `backend/tests/codes/test_note_codes.py`, `tests/services/test_billed_from_note.py`,
  `tests/services/test_coder_checks.py`, `tests/api/test_billed_from_note.py`,
  `tests/api/test_raise_never_auto_approved.py`, `tests/api/test_round_approval.py`; `frontend/src/features/note-review/__tests__/ProviderCodeCard.test.tsx`
  and `FixLayout.test.tsx`.

### The ROS and exam measures

Three adversarial reviews on synthetic notes found section 5's measures flagging notes falsely: unrecognised exam
headers gave a count of 0, so "fewer than N systems" fired on every note of that template; common labels (Gen,
Pulm, Cardio, Derm, Extr, MS) and exams written as prose or joined onto one line by OCR were missed; "GU:
deferred" counted as examined; "- PE - on Eliquis" in a problem list opened an exam; a ROS of 11 systems on one
line, or four "Label: Negative" lines, read as minimal; vitals-only rules never matched the two systems whose
names hold a slash; and "Exam: N systems" showed in warn colour for any exam, even twelve systems or none.

- **Unknown is not zero.** `DocumentationMeasures(ros_systems, exam_systems, vitals_only_systems)`; `ros_count`
  and `exam_count` are None when the note has no section Bodha recognises. Every consumer treats None as "do not
  flag": Audit readiness says nothing and `exam_systems_below` does not hold. A section found with no system
  examined in it ("Physical exam: deferred") is a known 0: the rule holds, since the exam does cover fewer
  systems, but Audit readiness says nothing, since "Exam: 0 systems" beside the audit's ticked Physical
  examination contradicts it.
- **Headers.** Any header may carry a parenthetical ("Physical Exam (limited):", "Review of Systems (ROS):") and
  spaces around a slash. New exam headers: Exam findings, Examination findings, Physical findings, Physical,
  Focused exam, Focused physical exam, Objective findings, Objective/Exam, Objective/Physical exam and O. New
  headers that end a section: S, A and P (SOAP), Impression/plan, Medical decision making and MDM; VS is vitals;
  Systems review is a ROS. The one- and two-letter headers (`SHORT_HEADERS`: PE, O, S, A, P, VS) open a section
  only with a colon and never after a list bullet, so "- PE - on Eliquis" (a pulmonary embolism) opens nothing;
  "P:" before a number is a pulse, not a plan.
- **Labels.** Added: Gen, Const, Ophth, ENMT, Cardio, Pulm, Extremity, Extr, MS, Derm, Heme, Endo, Immuno and
  Allergy/immunology. General no longer needs a colon ("General NAD"); MS and Heme do. A compound label
  ("HEENT/Neck:") names each of its systems. The vocabulary moved to `codes/documentation_terms.py`.
- **Findings without a label** count their system since [0125](0125-note-codes-at-upload-and-month-first-dates.md).
- **Splitting.** Clauses break at commas and semicolons as well as at a full stop followed by a space or a
  capital, and before any system label followed by a colon in mid-line, so a prose exam ("General NAD, lungs
  clear, heart RRR") or one the OCR joined onto one line counts each system. A clause that is only vital signs
  ("Resp 16", "heart rate 70") names no system and stays with the system before it.
- **Not examined.** A system whose findings begin with deferred, not examined, not done, not performed, not
  assessed, not evaluated, not tested, not applicable, N/A, omitted, declined, refused or unable to assess,
  examine or obtain (optionally after "exam") is not counted, in the exam or the ROS. "Abdomen: soft, rectal
  deferred" still counts.
- **The ROS counts systems, not sentences.** `ros_systems` are the systems the ROS names by label, as the exam
  does, or by a symptom anywhere in it (`ROS_SYMPTOMS`: fever and chills constitutional, chest pain
  cardiovascular, cough respiratory, dysuria genitourinary and so on), in catalogue order. `ros_minimal` holds when
  it reviews at most `MINIMAL_ROS_SYSTEMS` (1) system, the guidelines' problem-pertinent review; "ROS: negative"
  and "All other systems negative" review none. `ros_sentences`, `ros_words`, `MINIMAL_ROS_SENTENCES` and
  `MINIMAL_ROS_WORDS` are gone. A missing ROS is not minimal: an unrecognised ROS header would otherwise flag every
  note of a template, as the exam did, and a missing ROS is what `required_element_absent review_of_systems`
  checks. So the rule is relabelled rather than widened: "Review of systems names one system or none" (chip "≤ 1
  system"), and the rule-draft catalogue tells the model to map a missing ROS or exam to the missing element.
- **Exam minimal.** `exam_minimal` holds when the exam names 1 to `MINIMAL_EXAM_SYSTEMS` (2) systems, vitals-only
  ones included. No guideline sets this number (the 1995 guidelines call one system problem focused and eight
  comprehensive); it keeps the call's example "Exam: 2 systems" and leaves a focused exam of three or more
  unflagged. Audit readiness shows "Exam: N systems" only then; "· cardiovascular is vitals only" shows whenever a
  system is examined by vitals alone, on its own beside a fuller exam.
- **Rules compare system names as stored.** `exam_vitals_only` intersects the measured `vitals_only_systems` with
  its stored systems directly; the lower-case-and-underscores key ([0123](0123-google-drive-and-project-rules.md))
  turned `hematologic/lymphatic` and `allergic/immunologic` into names no rule stores.
- **API.** `RosMeasure {systems, count, minimal}` replaces `{sentences, minimal}`; `ExamMeasure` gains `minimal`;
  `ros` and `exam` stay null when the section is absent. Audit readiness reads "ROS minimal · 0 systems" (or
  "· 1 system").

### What follows for the measures

- No migration and no reading prompt change. The measures are computed on each note detail, so every read note
  shows them at once. Stored rule hits (`audit_rule_hits`) keep the earlier judgement until the project's rules are
  approved, edited or removed (which judges every note again) or the note is read again.
- Files: `backend/app/codes/documentation.py`, `documentation_terms.py`, `project_rules.py`;
  `backend/app/services/note_view.py`; `backend/app/api/responses/notes.py`; `backend/app/ai/rule_drafts.py`;
  `frontend/src/features/note-review/auditView.ts`, `strings.ts`; `frontend/src/components/shared/project-rules/strings.ts`;
  `frontend/src/features/help/strings.ts`.
- Tests: `backend/tests/codes/test_documentation.py` (each reviewed text with its hand count),
  `test_project_rules.py` (unknown exams, names with a slash, and the measures of real notes fed to the rules);
  `tests/api/test_note_documentation.py`; `frontend/src/features/note-review/__tests__/AuditSection.test.tsx`,
  `components/shared/project-rules/__tests__/ruleWords.test.ts`, `features/audit/__tests__/ProjectFlags.test.tsx`.

## Amended 2026-12-16

The code in a file name and the visit code a note states are read by the per-file Gemini call, not by `parse_note_filename` or the note-code patterns ([0135](0135-gemini-reads-upload-fields.md)).

Amended by [0178](0178-a-visit-level-choice-holds-until-the-note-is-read-again.md): a visit read by time takes the higher of its time and decision-making codes in the family of the visit type.
