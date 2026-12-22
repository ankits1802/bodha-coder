# 0141 CMS code sets and rules by date of service, and the lines a claim keeps

Date: 2026-12-17

## Context

The engine review of 17 December found that drug, vaccine and lab codes blocked approval. Bodha checked each
billed procedure code against `catalog_pfs`, the CY 2026 physician fee schedule list, whatever the date of service.
That list leaves out drug codes (J1100), vaccine products (90686), vaccine administration (G0008) and lab codes
(36415). Each became a `review` finding that only a change to the billed codes cleared
([0078](0078-evidence-locked-visit-levels.md)). An ordinary Medicare flu shot visit, 99214-25, G2211, G0008, 90686
and Z23, could not be approved.

## Decision

### CMS code sets

- **Data.** The owner approved downloading CMS's free public code files from cms.gov only.
  - `tools/vendor_cms_codes.py` builds `codes/data/cms_codes.tsv.gz` and its manifest `cms_codes.meta.json`, which
    holds the SHA-256 of each source zip and source file.
  - The artefact holds every procedure code of the HCPCS Level II alpha-numeric file (January 2027, record
    identification code 3) with its CMS add and termination dates.
  - It adds, undated, each code of the clinical laboratory fee schedule (26CLABQ4) and the ASP payment limit file
    (January 2027, preliminary) that the HCPCS file does not list. Most are CPT lab codes such as 36415, or
    proprietary laboratory codes such as 0001U.
  - It holds code numbers and dates only: no descriptors, so no AMA CPT text. HCPCS short descriptions were not
    needed.
  - The RVU files were not downloaded again. The vendored fee schedule years already list every status, 94760
    (status T) and 90686 (status X) among them.
- **Rule.** `codes.cms_codes.code_standing(code, service_date)` decides whether a billed code is a CMS code for the
  date of service:
  - A code with a HCPCS row counts from its add date through its termination date. G2211 counts through
    31 Dec 2026. J1030 counts through 31 Mar 2024. J0671 counts from 1 Apr 2027.
  - A lab or drug code without dates always counts.
  - A code with no row counts when the fee schedule of the date's year lists it under any status. A year outside
    2023 to 2027 uses the nearest of them, and an undated check reads 2026.
- **90686.** The owner expected the ASP file to cover vaccine products such as 90686. The January 2027 file does not
  list it, and neither does the lab file. 90686, like every CPT vaccine product the fee schedule lists, counts
  through its status X row in the fee schedule.
- **Not priced is information.** A CMS code without a payable status and relative values (`is_priced`) gets an
  `info` finding: "Not priced on the physician fee schedule", default keep. It never holds approval, never changes
  the claim and is not counted in the estimate. The prolonged CPT codes 99417 and 99418 have their own check and
  get no such finding.
- **No CMS code may be kept with a reason.** A billed code in no CMS set for the date, or outside its CMS dates,
  gets a `review` finding: "Not a CMS code for this date", with `detail.keep_with_reason`.
  - The coder corrects the billed code, or keeps it with a reason.
  - Approval accepts the kept code as it accepts a kept visit level (`approval.is_unconfirmed`,
    `billed_code_checks.keeps_with_reason`).
  - The finding's status line offers "Add reason" before anything is chosen. Adding the reason records keep.
- **A procedure the reading questions may be kept with a reason too.** A billed procedure the reading would lower,
  raise or replace, with no CMS code for the date to put in its place, was a `review` finding that only a change to
  the billed codes cleared.
  - It now takes the same path (`billed_code_checks.with_keep_reason`): its reasoning ends "Correct the billed
    code, or keep it with a reason." and it carries `detail.keep_with_reason`.
  - Kept with a reason, it lets approval proceed, and the reason is written to the access log and the claim
    snapshot like every override.
  - Its Why panel names the correct-coding rule, as for the reading's other verdicts on a billed code, not the
    code sets.
- **Suggested codes.** A replacement code the reading suggests must be a CMS code for the date. Add-on and
  practice-listed codes and practice project rules still use the fee schedule list (`is_known_cpt`).
- **Codes a file states.** The codes an uploaded file states on a page or in its name (`upload_matching.stated_codes`
  and `named_codes`, [0135](0135-gemini-reads-upload-fields.md)) were kept only when on the fee schedule list. They
  are now kept when they are CMS codes for the date of service the file reads (`is_cms_code`). J1030 in a file dated
  29 Mar 2024 is kept, and in one dated 2 Apr 2024 is not.
  - The file name's codes are the row's billed codes, so a lab, drug or vaccine code in the file name, such as
    87635 or 90686, now reaches them.
  - A page still gives only its one visit code ([0125](0125-note-codes-at-upload-and-month-first-dates.md)): a lab
    or vaccine code written only on a page is not billed from the page.
  - A date that does not parse is checked as undated. A date after today, which the upload refuses as the date of
    service, still dates this check.
- **Defense packet.** The packet names the code sets checked, and leaves `info` findings out of the suggestions
  decided.
- **Limits.**
  - Lab and drug codes carry no dates, because those files list only current codes.
  - The artefact is one quarter's snapshot: a code CMS adds later is not confirmed until the next refresh
    ([OPERATIONS.md](../OPERATIONS.md#refresh-the-cms-code-sets)).
  - A note already read keeps its findings until it is read again or its billed codes change.

### Diagnoses added only with verified evidence

- **Context.** A supported diagnosis the claim does not bill was offered as an addition whatever its MEAT elements
  showed: [0108](0108-meat-by-element.md) showed the elements and never used them.
- **Rule.** A supported diagnosis that is not billed is an `add` only when its elements show Assess met and at
  least one of Monitor, Evaluate or Treat met (`finding.has_verified_meat`). The states come from the quote check
  of `ai.evidence.verified_diagnoses`, so an element is met only when its quote is in the note.
- **Otherwise an ask.** It becomes an `ask`: a question for the provider, never on the claim until a person adds
  it. The reasoning says Bodha could not find the condition assessed with its monitoring, evaluation or
  treatment, and the Why panel names the coexisting-conditions rule and what would change it.
- **Auto-approval.** A note with an accepted diagnosis addition whose stored elements are not verified, as in a
  reading stored before this rule, waits for a person (`auto_approval`).

### A visit beside a billed procedure

- **Context.** A claim billing a procedure and no visit code, whose note supports a visit (20610 and M17.11 with
  a note supporting 99213), got "No billed visit code" with 99213 accepted by default, yet the claim never took
  the visit: it was inserted only when no procedure line was kept.
- **Owner's choice: the coder decides, adding with 25.** With a procedure billed and no visit code, the
  suggestion starts as not added (default keep, `detail.beside_procedure`), and its reasoning says accepting
  adds the visit with modifier 25. Accepted, the visit goes first on the claim as 99213-25, and the price impact
  of the suggestion is the visit's amount. With no procedure billed the visit is added by default, as before.
- **What counts as a procedure.** Any billed procedure line other than a visit add-on (G2211, the prolonged-service
  codes, 99292), which needs the visit itself and takes no 25: a claim of only G2211 and I10 gets 99213 added by
  default, without 25. Drug, lab and vaccine lines count as procedures here, so the coder sees the 25 and decides.
- **Evaluation.** `suggested_claim` reads the default choices, so an evaluation scores these notes without the
  visit.

### One line per code and modifiers

- **Context.** A code list keyed its lines by code alone, so `20610-RT, 20610-LT, M17.0` became one line,
  20610-RT, with no warning, and the left-knee injection was never billed.
- **Decision.** A line is its code and its modifiers (`billing_codes.line_key`, modifiers compared in any order):
  `20610-RT` and `20610-LT` stay two lines through uploads, billed-code edits and the derived claim, and only a line
  repeated with the same modifiers is read once. An audit project's code list still names codes. Bodha's findings
  stay one per code: a verdict on 20610 changes each 20610 line and keeps its modifiers, a modifier already on any
  of the code's lines is not suggested again, and diagnosis pointers stay chosen per code, so both lines point to
  the same diagnoses. `99214-25` and `99214` typed together are now two lines as well, so the person sees both and
  decides.

### Rules by the date of service

- **Telehealth place.** Medicare's `telehealth_place` flag (modifier 95 at an in-person place of service) rests
  on the CY 2024 change to POS 02 and 10 ([0019](0019-ncci-edits-and-payer-rules.md)). Through 2023 CMS asked for
  the in-person place with modifier 95, so the flag starts with 1 Jan 2024 dates of service
  (`payer_rules.TELEHEALTH_PLACES_FROM`).
- **Nursing facility times.** CPT 2023 printed 99306 at 45 minutes and 99308 at 15; CPT 2024 changed them to 50
  and 20 ([0080](0080-coding-rule-fixes.md)), and [0117](0117-engine-fixes-after-review.md) opened 2023 dates of
  service to reads. A visit dated before 1 Jan 2024 is now judged by the CPT 2023 times
  (`codes.visit_times.CPT_2023_MINUTES`: 99306 45, 99307 10-14, 99308 15-29), and 99418 with 99306 starts at 60
  minutes (45 plus 15) instead of 65. The level read by time, the level tables and gaps, the telehealth and
  visit-type recoding and the prolonged check all take the date. The review-round doubt sample
  (`level_doubt`) still reads the CPT 2024 times; it only orders notes for sampling.
- **The E/M prompt.** The model caps the level Bodha supports, so the E/M task (`PROMPT_VERSION` 2026.12.7) now
  says that for a dateOfService before 2024-01-01 the CPT 2023 times replace the table's, and that 99418 with
  99306 starts at 60 minutes. Both lines are rendered from the codes tables. Notes read with an earlier prompt keep
  their reading until they are read again.

## Amends

- [0019](0019-ncci-edits-and-payer-rules.md): `telehealth_place` applies from 2024-01-01.
- [0054](0054-prolonged-service-99417.md): the code list is now the CMS code sets for the date of service.
  `KNOWN_CPT_CODES` remains for add-ons and listed codes.
- [0078](0078-evidence-locked-visit-levels.md): a billed code that is no CMS code for the date, or a procedure the
  reading questions without a CMS replacement, may be kept with a reason, like the visit level.
- [0080](0080-coding-rule-fixes.md): its CPT 2024 nursing facility times apply from 2024-01-01.
- [0108](0108-meat-by-element.md): the elements now decide whether a supported diagnosis that is not billed is
  added or asked about.
- [0113](0113-bulk-audit.md): a billed procedure code is checked against the code sets of its date of service, not
  the 2026 list.
- [0135](0135-gemini-reads-upload-fields.md): a code an uploaded file states is kept when it is a CMS code for the
  date of service the file reads, not only when it is in the CPT catalogue.

## Amended 2026-12-23 by [0172](0172-the-visit-facts-a-claim-carries.md)

A claim line of a J code can carry the drug's NDC, quantity and unit.
