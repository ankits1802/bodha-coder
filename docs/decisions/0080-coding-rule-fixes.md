# 0080 Coding rule fixes: telehealth families, prolonged time, stays, same-day visits, places and conventions

Date: 2026-12-04

Context: an audit of the coding rules found false denials, missing rules and a few rules that disagreed with
CMS. A nursing facility resident seen by video was recoded as an office visit; prolonged time was checked only
for 99205 and 99215, 99418 was refused and G0317 was accepted without a time check; every second initial
nursing facility visit was a denial without a time window; same-day rules were missing; the day's high-level
share mixed families against one 60% line; modifiers AI, 33, GV and GW were missing or unchecked; split or
shared and incident-to followed the wrong settings; places of service 14, 19, 33, 54, 55 and 56 were refused;
TCM, the HCC institutional segment and the ICD-10-CM conventions were not checked. The Medicare changes that
start in 2027 are in [0081](0081-medicare-2027-changes.md).

## Sources

- CMS MLN006764, *Evaluation and Management Services*, May 2026
  ([PDF](https://www.cms.gov/files/document/mln006764-evaluation-management-services.pdf)): prolonged services
  (pages 15 to 17, tables 3 and 4), split or shared visits (pages 18 and 19), nursing facility services
  (page 15), G2211 with modifier 25 (page 5).
- Medicare Claims Processing Manual, chapter 12, Rev. 13753 of 2026-05-07
  ([PDF](https://www.cms.gov/Regulations-and-Guidance/Guidance/Manuals/Downloads/clm104c12.pdf)): §30.6.5, §30.6.7,
  §30.6.9.1, §30.6.9.2.D, §30.6.11.D, §30.6.13 (A, B, D, H), §30.6.14, §30.6.15.3; chapter 11 §40.1.3, §40.2 and
  §50 (hospice, [PDF](https://www.cms.gov/regulations-and-guidance/guidance/manuals/downloads/clm104c11.pdf));
  chapter 18 §140.8 (ACP with the AWV).
- CMS MLN901705, *Telehealth & Remote Monitoring*, December 2025
  ([PDF](https://www.cms.gov/files/document/mln901705-telehealth-remote-monitoring.pdf)), professional billing
  (pages 9 and 10); CMS telehealth FAQ updated 2026-10-08
  ([PDF](https://www.cms.gov/files/document/telehealth-faq-updated-10-09-2026.pdf)), Q8 and Q9; the CY 2026 Medicare
  Telehealth Services List ([zip](https://www.cms.gov/files/zip/list-telehealth-services-calendar-year-2026.zip));
  CY 2024 PFS final rule, 88 FR 78876.
- CMS MLN909289, *Advance Care Planning*, March 2026
  ([PDF](https://www.cms.gov/files/document/mln909289-advance-care-planning.pdf)), page 4; CMS Transitional Care
  Management Services page, modified 2026-10-29
  ([page](https://www.cms.gov/medicare/payment/fee-schedules/physician-fee-schedule/care-management/transitional-care-management-services)).
- AMA, *CPT Evaluation and Management (E/M) Code and Guideline Changes*, 2023
  ([PDF](https://www.ama-assn.org/system/files/2023-e-m-descriptors-guidelines.pdf)), pages 24 to 41; AMA CPT 2025
  errata ([PDF](https://www.ama-assn.org/system/files/2025-cpt-corrections-errata.pdf)), page 4; the CMS short
  descriptors of the CY 2027 RVU file (RVU27A, below), which carry the CPT times ("1st nf care high mdm 50",
  "Sbsq nf care low mdm 20", "Home/res vst new mod mdm 60").
- CY 2023 PFS final rule (87 FR 69586 to 69611, [text](https://www.govinfo.gov/content/pkg/FR-2022-11-18/html/2022-23873.htm))
  and its correction (88 FR 15919, [text](https://www.govinfo.gov/content/pkg/FR-2023-03-15/html/2023-04961.htm)).
- CR 13705, Transmittal R13199OTN of 2025-04-29 ([PDF](https://www.cms.gov/files/document/r13199otn.pdf)), the code
  list of G2211's modifier 25 exception, pages 6 and 12.
- 42 CFR 483.30(c) (physician visits in a SNF or NF: every 30 days for the first 90 days, then every 60 days, timely
  when no later than 10 days after it was due).
- CMS CY 2027 Rate Announcement and Advance Notice ([PDF](https://www.cms.gov/files/document/2027-advance-notice.pdf),
  page 49: long-term institutionalized enrollees, 90 days, identified from MDS assessments); the PY 2027 initial
  CMS-HCC V28 software ([zip](https://www.cms.gov/files/zip/py-2027-initial-model-software.zip)).
- ICD-10-CM Official Guidelines FY 2026 ([PDF](https://www.cms.gov/files/document/fy-2026-icd-10-cm-coding-guidelines.pdf)),
  I.A.12.a (Excludes1, with the exception for unrelated conditions) and I.A.13 (etiology and manifestation); CDC
  ICD-10-CM tabular XML FY 2026
  ([zip](https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2026/icd10cm-table%20and%20index-2026.zip))
  and FY 2027 ([zip](https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2027/icd10cm-table-and-index-2027.zip)).
- CMS place of service code set, modified 2026-02-17
  ([page](https://www.cms.gov/medicare/coding-billing/place-of-service-codes/code-sets)).

## Choices

### Telehealth keeps the family of the patient's setting

POS 02 or 10 still reads as the `telehealth` setting, but the family is the one the patient's setting takes in
person. 99304-99310 and 99315-99316 are on the CY 2026 telehealth list ("Maintain"; MLN901705 page 9: every listed
service is permanent), and MLN901705 has a professional telehealth claim use "the appropriate CPT or HCPCS code"
with POS 02 or 10. CMS has no sentence saying "bill the nursing facility code for a resident"; it follows from the
list and from POS 10's definition (a home is "a location other than a hospital or other facility"), so a resident
is POS 02.

- Prompt (STEP 1): telehealth uses the family of the setting the patient is in; a billed nursing facility,
  inpatient or home code keeps its family; otherwise the office families.
- Deterministic (`codes/telehealth.setting_family_code`, `services/telehealth_visits.telehealth_visit`): at POS 02
  or 10, when the billed E/M is in a nursing facility, inpatient or home family and the model answered an office
  code, the answer is recoded in the billed family at the same MDM level (or by the documented time when the level
  rests on time, falling back to the MDM level when the time is below the family's lowest code, so the answer never
  stays an office code) before the visit finding is built, and the reasoning says why. Any other answer is left alone, so
  a real change of family (a home code for a patient at home) still shows. `build_findings` and `suggested_claim`
  take the note's `Encounter` (place and date of service); every caller passes it.

### Prolonged time for every family

`codes/prolonged.py` holds one table (`FIRST_UNIT_MINUTES`), one unit per further full 15 minutes, only with a level
chosen by documented total time:

| Add-on | Visit code and first unit (minutes) | Source |
|---|---|---|
| 99417 | 99205 75, 99215 55, 99245 70, 99345 90, 99350 75, 99483 75 | CPT 2023 (pages 28, 36, 41); 99483 has no CPT time, the AMA 2025 errata says the typical time plus 15, and CMS gives 60 minutes as typical |
| 99418 | 99223 90, 99233 65, 99236 100, 99255 95, 99306 65, 99310 60 | CPT 2023 (pages 24 to 34); 99236 at 100 is CPT's own figure (CMS repeats it at 87 FR 69596); 99306 is 50 + 15, see below |
| G2212 | 99205 89, 99215 69, 99483 100 | MLN006764 tables 3 and 4 |
| G0316 | 99223 90, 99233 65, 99236 110 | MLN006764 table 4 (the 88 FR 15919 correction replaced the 105, 80 and 125 of the original rule; the AAFP table still prints those) |
| G0317 | 99306 95, 99310 85 | MLN006764 table 4 |
| G0318 | 99345 140, 99350 110 | MLN006764 table 4 (141 and 112 were the proposed figures) |

- 99418 is status I in the PFS ("Medicare uses another code"), like 99417, and joins `OUTSIDE_FEE_SCHEDULE`, so a
  billed 99418 is accepted for commercial and other payers. `prolonged_medicare` now flags 99417 or 99418 on a
  Medicare (denial) or Medicare Advantage (risk) claim; `prolonged_without_visit` reads the visit codes from the
  table, so 99417 with 99350 is no longer a false denial. A suggested G0316, G0317 or G0318 goes through the same
  time check as G2212 (`prolonged_problem`).
- Medicare counts G0316 to G0318 time in a window around the visit (99236: to 3 days after; 99306 and 99310: 1 day
  before to 3 days after; 99345, 99350 and 99483: 3 days before to 7 days after). Bodha sees one note and uses the
  total time that note documents; time documented in another note is not added.
- No prolonged code goes with ED visits, critical care, discharge codes or (for Medicare) consultations; the table
  has none for them.
- The prompt's prolonged lines are rendered from the table (STEP 4 for CPT, STEP 6 for Medicare).

### 99306 is 50 minutes; 99308 is 20

CPT 2023 printed 99306 at 45 minutes and 99308 at 15. CPT 2024 changed them to 50 and 20 (AAPC quotes the descriptor,
"50 minutes must be met or exceeded"; the CMS short descriptors in RVU27A read "1st nf care high mdm 50" and "Sbsq
nf care low mdm 20"). `codes/em.py` already had 50 and 20 and stays; gold case GS-39's rationale, which said 45, now
says 50. 99344 stays at 60 (CPT 2023 page 35, "Home/res vst new mod mdm 60"). With 99306 at 50, 99418's first unit
is 65 minutes; AMA's rule is 15 minutes past the primary code's time, and no AMA table printing 65 was found.

### Readmission and a repeated initial visit

MCPM §30.6.13: an initial visit is one where the patient "has not received any professional services from the
physician or other NPP of the same specialty ... during the stay", and "a readmission to a SNF or NF shall have the
same payment policy requirements as an initial admission". `codes/nursing_stays.repeated_initial_visit` keeps the
earlier rule (an earlier initial visit by the same specialty at a nursing facility place) and ends the stay when:

- a nursing facility discharge (99315, 99316) falls from the earlier initial visit to this one (as before);
- a hospital inpatient or observation visit (99221-99239) falls after the earlier initial visit, on or before this
  one: the resident went to hospital and was readmitted; a hospital discharge on the day of the first admission is
  the stay before it;
- more than `STAY_VISIT_GAP_DAYS` (70) passed since the last facility visit Bodha holds: 42 CFR 483.30(c) wants a
  physician visit at least every 60 days, timely up to 10 days late, so a longer gap means the stay ended or the
  practice no longer follows the resident.

The flag is now `risk`, not `denial`: Bodha cannot see a hospital stay billed by another group. It carries the
subsequent code to bill instead (`suggested`), ported from ChartMate's `nf_initial_visit.py`: 99304 to 99308 (99307
when the MDM is straightforward), 99305 to 99309, 99306 to 99310; the MDM is the current read's. The claim checks
show it as "Bill 99309 unless readmitted". It is a suggestion with its reason, never a silent change of the claim.
The rule now also covers POS 54 and 56, where the nursing facility codes apply (MCPM §30.6.13), and a nursing
facility code billed by telehealth (POS 02 or 10, see above) opens, continues and repeats a stay like an in-person
one; the same-day admission rule counts it too. The MDM is read from the current visit finding
(`detail.mdm_level`, the verified count of [0078](0078-evidence-locked-visit-levels.md)), not from the model's answer,
which no longer carries a level.

### Same-day visits

`codes/same_day.py`, read from the same patient's other notes on the date (`claim_checks.stay_history` from the date
of service, or the whole history when the claim has an initial facility visit):

- `admission_same_day` (denial): an initial nursing facility visit and another E/M by the same practitioner on one
  date. MCPM §30.6.13: "A given practitioner cannot bill an initial NF visit and another E/M visit (such as an O/O
  visit or ED visit) on the same date of service, for the same patient" (also §30.6.7.C, §30.6.11.D, MLN006764 page
  15). A hospital discharge (99238, 99239) and the nursing facility admission on one date are both paid
  (§30.6.9.2.D).
- `visit_same_day` (risk): two E/M visits on one date by the same practitioner, or by two practitioners of one
  named specialty in the practice. MCPM §30.6.5: "only one evaluation and management service may be reported unless
  the evaluation and management services are for unrelated problems"; §30.6.13.B for nursing facility visits ("a
  'per day' service"). Unrelated problems are the exception Bodha cannot judge, hence risk. A practitioner of
  another specialty, or with no specialty recorded, is not counted; critical care is left out because it can be
  billed beside another visit.
- The flags carry the other note's code (`others`). The provider day shows the same rules for one provider's day
  (`repeat_visits`, flags `admission_same_day` and `visit_same_day`).

### High-level share per family

The day flag compared all families' two highest levels with 60%. National CY 2025 shares of the two highest levels
differ by family: nursing facility subsequent 99309 and 99310 59.0%, initial 99305 and 99306 86.5%, office established
99214 and 99215 61.5% (computed from the vendored CMS file). `services/day_rules.level_families` compares each
benchmarked family separately with the CMS share of its two highest levels for the provider's specialty, or for all
specialties when the specialty does not map, and flags the family when its share is more than
`HIGH_LEVEL_MARGIN` (15 points, the level mix's `POINTS_LIMIT` of [0018](0018-defensibility-features.md)) above it
with at least five visits in the family. The day response replaces `high_level_visits` and `high_level_share` with
`level_families`.

### Modifiers

- AI only on 99221-99223 and 99304-99306 (`MODIFIER_CODES`); the Medicare prompt suggests it when the note shows
  the billing physician is the attending or admitting physician who oversees the care (MCPM §30.6.9.1.F and G,
  §30.6.13.A). Gold cases GS-31, GS-32, GS-33 and GS-39 keep no modifier: none of those notes says who the
  principal physician is, and AI is for the principal physician only, so Bodha suggesting it would be a guess. A new
  case, GS-63, documents the attending physician and expects AI.
- FS only on the hospital, emergency, critical care and nursing facility families, and the Medicare rule
  `split_shared_place` (denial) flags FS on a home code anywhere, on an office code outside a hospital outpatient
  department (POS 19 or 22) and on a nursing facility code outside POS 31. MLN006764 table 5 lists "Other
  Outpatient" among the split or shared families and excludes "office visits" (POS 11), where incident-to is
  available; a hospital outpatient visit billed 99202-99215 with FS is paid. MLN006764 pages 18 and 19: SNF visits may be split or shared; "NF visits don't meet the definition of split
  or shared services because 'incident to' payment is available in the NF setting"; MCPM §30.6.13.H. Sources
  conflicted with the earlier rule, which treated POS 31 and 32 alike; CMS MLN006764 is followed.
- `nursing_incident_to` (reminder) now applies at POS 31 only: incident-to is prohibited in a facility setting (the
  SNF) and available in the NF.
- 33 only on 99497 and 99498. Medicare rule `acp_without_33` (risk): advance care planning on a claim with G0438 or
  G0439 without 33, because the deductible and coinsurance are waived only with 33 on the same claim as the AWV
  (MLN909289 page 4, MCPM ch. 18 §140.8).
- GV and GW on any code. Medicare rule `hospice_modifiers_together` (denial): both on one line, which says the
  service is and is not for the terminal condition (MCPM ch. 11 §40.1.3, §50). Bodha cannot see hospice enrollment,
  so a missing GV or GW is left to the prompt and the coder.
- Modifier 95 is payer-aware. For Medicare a professional telehealth claim uses POS 02 or 10 and needs no 95
  (MLN901705 page 10, the telehealth FAQ Q8); 95 stays for a practitioner in the hospital with the patient at home
  (88 FR 78876). The Medicare prompt never suggests 95 with POS 02 or 10. For commercial, Medicaid and other plans
  the prompt suggests 95 or 93 as before. The gold validator accepts at most one of 95 and 93 on a Medicare telehealth
  visit and wants exactly one elsewhere; GS-27 (Medicare, POS 10) no longer expects 95.
- G2211's modifier 25 exception adds G0008, G0009 and G0010 (vaccine administration): MLN006764 page 5 names
  "vaccine administration" generally and R13199OTN lists the three codes; R13015OTN, the list used before, did not.

### Places of service

`codes/places.py` adds 14 (group home), 33 (custodial care facility) and 55 (residential substance abuse treatment
facility) as home or residence, 19 (off-campus outpatient hospital) as office, and 54 (ICF/IID) and 56 (psychiatric
residential treatment center) as nursing facility, so HQ can add them. MCPM §30.6.13 and §30.6.14: the nursing
facility codes are "limited to the specific 2-digit POS 31 (SNF), 32 (Nursing Facility), 54 ... and 56"; the home or
residence codes apply in POS 12, 13, 14, 33 and 55 and "should not be used" for SNF or NF patients.
`claim_rules.family_place` (denial, any payer) flags a nursing facility code outside 31, 32, 54 and 56 and a home code outside
12, 13, 14, 33 and 55; telehealth places 02 and 10 are allowed for both. No migration adds the new places; HQ adds
them in Places of service.

### Transitional care management

`codes/claim_rules.py`: `tcm_visit_billed` (risk) for 99495 or 99496 with an E/M on the same claim ("Don't report
the TCM face-to-face visit separately") and `tcm_place` (risk) for TCM at a hospital, emergency or nursing facility
place (the patient must be back in the community: home, domiciliary, rest home or assisted living). The code review
prompt checks the documentation: discharge date and setting (a SNF or NF discharge qualifies), contact within 2
business days, the face-to-face visit within 14 days with at least moderate MDM (99495) or 7 days with high MDM
(99496). CCM and APCM recognition was not added: it needs the month's time and consent, which one note does not
show.

### HCC institutional segment, estimated

The V28 relative factors file has an `INSTITUTIONAL` column for long-term institutionalized enrollees, which CMS
identifies from MDS assessments (90 days or more). Bodha cannot see MDS data, so a note at POS 32 (a nursing facility
stay without Part A SNF benefits, typically long-term care) is scored in the institutional segment and labelled
"Institutional, estimated from the nursing facility place of service"; POS 31 (a Part A SNF stay) stays community.
The institutional disabled interactions (DISABL with cancer, neurological, heart failure, chronic lung and ulcer
groups) apply under age 65. `tools/vendor_hcc.py` rebuilds the HCC artefacts from the CMS zip (the ICD mapping byte
for byte as before) with the institutional column and those interactions; the manifest is schema version 2 and the
loader refuses an older one. The PY 2027 midyear or final mapping with FY 2027 codes is still not published (checked
2026-12-04; the debt entry stays).

### ICD-10-CM conventions

`tools/vendor_icd_conventions.py` reduces each CDC tabular XML to manifestation codes and Excludes1 notes
(`codes/data/icd10cm_conventions_<release>.tsv.gz`, checksummed manifest):

- Manifestation: a code whose title, or an ancestor code's title, reads "in ... classified elsewhere" (437 codes).
  Guideline I.A.13: those codes "are never permitted to be used as first listed". Manifestation codes without that
  title are not detected; the tabular XML does not flag them.
- Excludes1: each note of a code, section or chapter with the codes it names in parentheses, as undotted prefixes or
  prefix ranges; a parenthesis with words besides codes ("with fifth character 1") is left out.
- Claim checks: `manifestation_first` (denial) when the claim's first diagnosis is a manifestation code;
  `excludes1_pair` (risk) for each pair, because I.A.12.a allows both "when the two conditions are unrelated".
- Default pointers: a procedure line without chosen pointers points to the first four diagnoses with a manifestation
  code never first (`icd_conventions.first_listed_order`). The claim's diagnosis order is the coder's; the flag says
  when its first diagnosis is a manifestation.

## Gold set

Cases GS-61 (a resident seen by video at POS 02, billed 99310, expected 99309 without 95), GS-62 (99310 by time with
G0317 at 92 minutes, billed 99309) and GS-63 (an initial SNF visit on readmission, by the attending physician, expected
99305-AI) are appended; GS-51 to GS-60 come from another branch, and until both are merged the validator reports the
case ids out of order. The validator takes the prolonged code from `prolonged_code_for`, keeps the billed family for
a telehealth case and checks 95 by payer. A same-day case was not added: the rule needs a second note, which one gold
case cannot carry, and a second E/M line on one claim is not something Bodha's claim can remove.

## Follows

- `PROMPT_VERSION` 2026.12.1.
- API: `PayerFlag` gains `suggested` and `others` and the new rules; the provider day has `level_families` and
  `repeat_visits` instead of `high_level_visits` and `high_level_share`, and two new flags.
- Amends [0018](0018-defensibility-features.md) (the high-level share), [0019](0019-ncci-edits-and-payer-rules.md)
  (incident-to, initial visits, the new rules), [0054](0054-prolonged-service-99417.md) (the prolonged table) and
  [0059](0059-payer-known-when-the-note-is-read.md) (the payer step).
- Not done: CCM and APCM; manifestation codes without "classified elsewhere" in the title; Excludes1 notes qualified
  in words; reading the hospice enrollment or the MDS long-term status.

## Amended 2026-12-09: two notes of one visit are held

`visit_same_day` and `admission_same_day` stay lines to read in the provider day and the note's Same day row. Two
read notes of one patient by the same provider on one date of service are now also held from approval until one is
voided or the pair is confirmed as separate visits ([0109](0109-same-visit-duplicates.md)); the patient match of
the day, of stay history and of that hold is one function, `remittance_matching.same_patient`.

Amended by [0178](0178-a-visit-level-choice-holds-until-the-note-is-read-again.md): a telehealth visit read by time takes the higher of its time and decision-making codes in the setting's family.
