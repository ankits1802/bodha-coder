# 0079 A visit-level card, gap questions, and a Why for every suggested code

Date: 2026-12-04

Context: with the visit level locked to verified evidence ([0078](0078-evidence-locked-visit-levels.md)) the coder
needs to see that evidence: what the billed level needs, what the note shows, which quotes carry each element, what
was dropped and what would change the answer. A coder who sees "Billed 99309, the note supports 99308" had only a
sentence to go on, and nothing told them which rule a diagnosis, modifier or add-on rests on. An upcoded visit also
had no questions for the provider unless the CDI task happened to write one.

## Choice

- **The visit-level card.** On the note review (staff only; never on the provider's page) the summary keeps its
  heading ("Billed 99309, the note supports 99308") and gains the card below it: the verdict as a dot and a word
  (Upcoded when billed above what the note supports, Downcoded when billed below, Supported, Could not confirm),
  then a row each for Problems, Data, Risk and Time with what the billed level needs and what the note shows, Met or
  Short as a word, and the verified quotes of that row. A quote is a button: it marks the quote in the note
  (`hl-focus`, a focus-coloured outline over the note's existing highlight) and scrolls to it, without smoothing
  under reduced motion. The summary's own reasoning line is left out while the card is shown, so the text is not
  repeated; readings without the card's detail show the summary as before. Upcoded lists "To support 99309 the note needs one of:" with one
  line per way to get there, computed from the gap (`services/level_card.level_gaps`: which elements fall short of
  the billed level, so many of them as 2 of 3 still needs, or a total time); Downcoded says the note supports the
  code because of its evidence; a raise held back says why (a critical audit risk, time alone, or more than one level
  above the billed code). Quotes Bodha could not find in the note are listed as not found, and items that did not
  count say why (no plan of its own, the facility's own records, no effect assessed, and so on). The finding detail
  carries `verdict`, `levels`, `gaps`, `evidence_items`, `unverified` and `raise_*` for it.
- **Gap questions.** An upcoded visit adds a `cdi_query` finding for each MDM element short of the billed level
  (`level:problems`, `level:data`, `level:risk`), which Ask for addendum lists like any other question. The wording
  is fixed and neutral: it asks the provider to document the status and plan of each condition addressed, the
  results, records and sources reviewed or ordered, or the decision about each medication or treatment managed and
  how the patient is responding. It never names a code, a level or money, and offers three clinically reasonable
  answers (one of them that nothing more happened), Clinically undetermined and Other. Time is never asked about.
  The quotes of that element go with the question as context. After the provider's addendum the note is read again
  and the level recalculated as before.
- **A Why for every suggested code.** Each E/M, ICD-10-CM, modifier and add-on finding carries `detail.why`: the
  rules it rests on with their source, the verified quotes, the alternatives considered and why they lost, and what
  documentation would change it. Rules come from one fixed citation library, `codes/rule_sources.py` (an id to a
  title, source, section and link): the AMA CPT E/M guidelines' MDM table rows and time, the ICD-10-CM Official
  Guidelines sections (I.B.2, IV.H, IV.I, IV.J), the CMS Claims Processing Manual chapter 12 (§30.6.1, §30.6.6,
  §30.6.13, §190), the NCCI Policy Manual and MLN006764. The finding row shows a Why button that unfolds a compact
  panel.
- **Billed too low on Compliance.** The flagged providers' line on Compliance adds "N billed too low" after "N
  billed too high"; Insights' providers by month already has the column
  ([0069](0069-providers-by-month.md), [0073](0073-flagged-providers-on-compliance.md)).
- **Quotes match the same way on both sides.** The note highlight folds punctuation like whitespace and joins a word
  hyphenated across a line end, as the backend's quote check does, so a verified quote can be marked in the note.
- **Card details.** The lowest code of a family that covers straightforward or low MDM (99304, 99221, 99231, 99234)
  needs Straightforward in the card's rows, as `code_by_mdm` already reaches it. A billed code of another family is
  "a different family of visit codes" in the Why, never above or below the evidence. A visit level that could not be
  confirmed is headed "Billed 99309, the level could not be confirmed", never "Bill 99309".

## Consequences

- The section numbers and links in the citation library are Bodha's reading of the sources; a certified coder
  should confirm them, as for the gold set. Linking to the publishers' pages rather than to a page number keeps the
  links valid across editions.
- An upcoded visit now carries questions, so its question count on the summary rises; the note still goes to the
  coder first, because a code change outranks questions.
- The card is built from the finding detail alone, so readings stored before 2026.12.1 show the summary heading
  without the card.

Amended by [0087](0087-wider-screens-and-quicker-setup.md): the verdicts read Level correct (green), Billed higher (red), Billed lower (orange) and Could not confirm (grey), and the summary strikes through the billed code.

Amended by [0088](0088-colour-groups-sampling-and-provider-level-steps.md): the visit-level confirmation becomes the provider's two choices: accept the lower level or add an addendum (one addendum at most), approve the higher level or keep the billed one; Disagree is gone.

Amended by [0104](0104-note-review-in-four-tabs.md): the visit-level card becomes the Overview's suggested code, level ladder and meters, with the element table and its notes in the Visit level row of Details.

Amended by [0151](0151-verified-total-time-may-raise-one-level.md): a raise held back names a critical audit risk or more than one level above the billed code; time alone no longer holds one back.
