# 0131 Project rules as questions Gemini answers, and a note's rules on its Overview

Date: 2026-12-16

Context: Dr A K asked a bulk audit to "Look for system wise ROS and physical exam". The catalogue of
[0123](0123-google-drive-and-project-rules.md) could not say it. Its documentation kinds measured the review of
systems and the exam by matching patterns in the note text (`measure_documentation`), and the first plan for this
request added more measured kinds. The owner then ruled out regular expressions and pattern matching for judgment
calls: "We have AI to make the judgment calls." Coders also had no way to see, on a note, which of the project's rules
it met. This record amends 0123's "A fixed catalogue, judged without the model", "Turning words into rules" and the
drafting points of its 15 December review.

## Choice: a rule is a yes or no question about the note

- **Kinds.** `custom {question, codes}` is one precise yes or no question that a reader of the note alone can answer,
  phrased so that yes flags the note, at most 300 characters. `codes` is optional: when it names billed CPT or HCPCS
  codes, the rule applies only to visits billed with one of them. Codes are checked by membership in the code
  catalogue (`is_known_cpt`), never by pattern. `required_element_absent {element}` stays, because the read's audit
  already judges required elements. `billed_code_in` and `all_of` remain only so existing rows still read; drafting
  never proposes them.
- **Retired: `ros_minimal`, `exam_systems_below`, `exam_vitals_only`.** Each judged documentation by patterns over the
  text. A system named inside a sentence, a blanket line such as "all other systems negative", a deferred exam or an
  unfamiliar heading each gave a wrong answer the reviewer could not see the reason for. Asked as a question, the same
  check is answered from the whole note, and the answer quotes the words it rests on. `measure_documentation` stays
  for Audit readiness's documentation lines; rules no longer read it.
- **Answers come from the read.** The note read answers each approved question (the model rules change, in
  `app.services.rule_answers`: `answers_for_notes(db, project_id, note_ids)` gives `flagged`, `met` or `not_applicable`
  per rule, and `quotes_for_note(db, note_id)` gives the quote). Judging a project's rules again never calls the
  model.
- **Statuses.** `codes.project_rules.rule_status` is the one pure judgment, and `FLAGGED`, `MET`, `NOT_APPLICABLE` and
  `ANSWERS` live beside it:
  - **Flagged:** a question answered `flagged`, inside its codes when it has any, or an element the audit marked absent.
  - **Doesn't apply:** a question outside its codes, or one answered `not_applicable`.
  - **Met:** a question answered `met`, or an element the audit found.
  - **Not checked:** a question with no answer, or an element the audit did not check.
  - **A combined rule:** flagged when every part is flagged. Otherwise it doesn't apply if any part doesn't, is met if
    any part is met, and is not checked if not. It is also not checked when a part is missing or combined itself.

## Turning words into questions

- **The whole text.** The request goes to the model whole, its spacing tidied and cut at 2,000 characters, as fenced
  JSON marked untrusted. Nothing splits it into sentences or picks codes out of it. The project's billed codes are
  given only as context.
- **The answer.** It holds rules, each with a kind (`custom` or `required_element_absent`), a question, codes, an
  element and `source`, and unmapped words, each with a `source` and the reason `outside_records`. `source` is the
  exact words of the request the rule came from. The answer format has no bounds and no list of codes, because Gemini
  refused a bounded format on 15 December. Bodha checks each rule after reading the answer:
  - the kind and the question's length;
  - its codes, by catalogue membership;
  - its element;
  - its `source`, which must be contained in the request once spacing is tidied;
  - at most 10 rules.
- **Refusals.**
  - A refused rule whose words are in the request voids every rule from the same words, and those words come back
    `incomplete`.
  - A refused rule whose words are not in the request voids them all, and the whole request comes back `incomplete`.
  - An answer with nothing in it does the same.
  - A reason other than `outside_records` is dropped.

  `not_recorded` and `no_check` stay readable for drafts already stored.
- **The system-wise request.** The prompt gives Dr A K's sentence as its example. "Look for system wise ROS and
  physical exam" drafts two custom questions, each with the sentence as its source: "Is the review of systems missing
  or not documented system by system?" and "Is the physical exam missing or not documented system by system?". A
  number stays in the question: "ROS under 10 systems" becomes "Does the review of systems cover fewer than 10 organ
  systems?".

## Migration 0056

- **Retired kinds.** Every row of a retired kind becomes a custom question with no codes:
  - `ros_minimal`: "Does the note have a review of systems that names one body system or none?"
  - `exam_systems_below {count}`: "Does the physical exam cover fewer than four body systems?", with the count in
    words up to fifteen ("no body system" for one).
  - `exam_vitals_only {systems}`: "Does the physical exam of the cardiovascular or respiratory system record only
    vital signs?"
- **Combined rows.** A combined rule whose parts are only retired kinds and at most one `billed_code_in` becomes one
  question, the parts' questions joined with ", and", scoped to the billed part's codes. "Flag 99214 visits where the
  exam covers fewer than four systems" becomes "Does the physical exam cover fewer than four body systems?" with codes
  `["99214"]`.
- **Folded parts.** A proposed part folded into a converted combination, and named by no other live combination, is
  removed.
- **Hits.** Hits are deleted for converted rules, removed parts, and combinations whose parts changed kind. They come
  back as notes are answered; until then those rules show Not checked.
- **Running it.** `kind` is written once, so the conversion runs with `bodha.maintenance` on. A downgrade refuses
  while custom rules exist.

## Judging a project again, a page at a time

`reevaluate_project(db, project_id)` keeps its signature, and the caller commits, so a worker job can call it. Inside
the rules lock's transaction it:

- reads the project's read, not voided notes 500 at a time in note id order (keyset, no open cursor);
- loads each page's billed codes and answers;
- inserts hits 1,000 rows per statement with `ON CONFLICT DO NOTHING`.

It selects columns, not entities, so it holds one page in memory. `unchecked_counts` reads the same pages.

## A note's rules

- **The field.** `NoteDetail.rules` lists the approved rules of the note's project in project order, each as `{id,
  kind, params, source, status, quote}`. The list is empty without a project or an approved rule. The status is:
  - **not checked** for a note not read or voided;
  - **flagged** for a note with a hit row;
  - otherwise the judged status, where a judged flag without a hit row shows not checked, because the hit row is the
    record.

  The quote is the rule's own quote, or else its first part's.
- **Why kind and params.** The brief asked for flat `{id, question, codes, source, status, quote}`. Element rules and
  existing rows have no question, so the note carries `kind` and `params`, and one wording function names each rule
  the same way on the note and in the project's rules list.
- **On the Overview.** The Rules section sits just before Audit readiness, ordered flagged, not checked, met, doesn't
  apply. Flagged shows a red dot, met a straight tick in the ok colour, and the other two secondary text. A quote sits
  under its rule with Show in note, which marks it in the note.
- **Needs a decision.** Flagged rules follow the items that hold approval. They hold nothing and add no tab dot. The
  card shows for them alone, and each one scrolls to the Rules section and focuses it.

## What follows

- **The service still uses a shim.** `services/rule_drafts.py` still takes a rule's source from `request.parts` and
  the unmapped words from `(part, reason)` pairs. Until it reads `drafted.source` and `outcome.unmapped_words`, the
  shims (`DraftRequest.parts`, `DraftedRule.part`, `DraftOutcome.unmapped`) give the whole request as the source and
  the unmapped text.
- **Order in `_keep_read`.** The read's answers must be stored before `evaluate_read_note`, or a read note's questions
  wait for the next recheck.
- **Edited questions.** Answers are stored by rule id, so an edited question keeps its old answers until its notes are
  read again.
- **Combined parts.** An existing combined rule whose parts became questions needs those parts answered even when
  they are only proposed.
- **Practice rules.** They join through `live_rules` and `specs_of` in `rule_checks.py`, which feed the note's list,
  the counts and the recheck.
