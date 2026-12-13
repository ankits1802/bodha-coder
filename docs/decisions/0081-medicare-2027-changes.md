# 0081 Medicare changes from 2027-01-01

Date: 2026-12-04

Context: the CY 2027 Medicare Physician Fee Schedule final rule changes how several services are billed and paid
for dates of service from 2027-01-01. Bodha's data and rules stopped at 2026: fees for 2026 only, NCCI edits through
2026-12-31, G2211 known but modifier B1 only half handled, no B2, BB or BC. Every change is date-gated so a 2026
date of service keeps 2026 behaviour.

## Sources

- CY 2027 PFS final rule, 91 FR 70992 to 72020, published 2026-11-09, FR Doc 2026-22743, effective 2027-01-01
  ([text](https://www.govinfo.gov/content/pkg/FR-2026-11-09/html/2026-22743.htm)); CMS fact sheet of 2026-11-04
  ([page](https://www.cms.gov/newsroom/fact-sheets/calendar-year-cy-2027-medicare-physician-fee-schedule-final-rule)).
- CMS PFS Relative Value File RVU27A, "Physician Fee Schedule - January 2027 release"
  ([page](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu27a),
  [zip](https://www.cms.gov/files/zip/rvu27a-updated-11-24-2026.zip), `PPRRVU2027_Jan.csv` "RELEASED 11/10/2026"),
  retrieved 2026-12-04.
- CMS Medicare NCCI 2027 Q1 practitioner tables, posted 2026-12-01, effective 2027-01-01: PTP v330r0
  (`medicare-ncci-q1-2027-practitioner-ptp-edits-ccipra-v330r0-f1.zip` to `-f4.zip`), the practitioner MUE table
  (`medicare-ncci-q1-2027-practitioner-services-mue-table.zip`) and the add-on code edits
  (`medicare-ncci-q1-add-code-edits-120126.zip`), retrieved 2026-12-04.
- CMS telehealth FAQ updated 2026-10-08, Q17 and Q18 (BB and BC)
  ([PDF](https://www.cms.gov/files/document/telehealth-faq-updated-10-09-2026.pdf)).

## What changes and what Bodha does

| Change (final rule) | Bodha |
|---|---|
| G2211 is replaced by modifier B1 ("visit complexity inherent to ... office/outpatient or home or residence evaluation and management", 16% of the E/M's RVUs; p. 71098, 71655) or B2 (the same for a practitioner in a Medicare ACO, the Shared Savings Program, LEAD or ACO PC Flex, 32%; p. 71102, 71103), only on office and home or residence visits (p. 71103). G2211 is no longer payable. The modifier 25 limit stays: not with 25 unless the same-day service is an AWV, vaccine administration or another Part B preventive service (p. 71104) | B1 and B2 join `VISIT_MODIFIERS`, limited to the office and home families and to dates from 2027-01-01 (`MODIFIERS_FROM`). `complexity_with_25` reads B1 or B2 from 2027 and G2211 before; `g2211_replaced` (existing) flags G2211 from 2027. The prompt suggests B1 from 2027 under the G2211 conditions; B2 is named but not suggested, because the note does not show ACO participation. From 2027 `FeeSchedule.line` adds 16% (B1) or 32% (B2) of the visit's RVUs to an office or home visit that carries the modifier ("set to 16 percent of the total RVUs for the E/M service", p. 71655) |
| Modifiers BB (a telehealth service through a third-party virtual platform the practitioner contracts with) and BC (telehealth furnished incident to) are required from 2027-01-01 and have no payment effect (p. 71024; CAA 2026 §6209(g)) | BB and BC join both modifier sets from 2027-01-01. The Medicare prompt suggests them when the note documents the platform or incident-to; no claim rule, because a claim cannot show the platform contract |
| An office or outpatient visit (99202-99215) on the same day as a 0-day global service by the same practitioner or the same specialty in the group: every service but the highest-valued is paid 20% less (p. 71121; finalized at 20%, not the proposed 50%; 10 and 90-day globals dropped). The rule's list prints 99025 for 99205 | The RVU artefacts now carry global days. From 2027 `FeeSchedule.estimate` pays the office visit and 000 global lines, all but the highest of them, at 80% when the claim has both (`same_day_reduction`); other lines (a test, an injection or vaccine administration without a global period) are paid in full: the proposal reduced "all other surgical procedure(s) or E/M visit(s)" (p. 71118) and the final rule only lowered the cut, and the Medicare rule `same_day_procedure_reduction` (risk) names the lines. The same-specialty half is not checked: one claim is one practitioner |
| The facility practice expense of the nursing facility codes (99304-99310, 99315, 99316) is set equal to the non-facility one (p. 71020) | Data only: RVU27A carries equal values (99304 0.83 and 0.83, 99310 1.79 and 1.79), so POS 31 and 32 estimate alike in 2027 |
| Conversion factors 32.6286 (not qualifying APM participants) and 32.9548 (qualifying) (p. 71653) | `pfs_rvu_2027`, conversion factor 32.6286 (the non-QPP column of the combined PPRRVU file, as for 2026), 32.9548 recorded. From 2027 CMS publishes one combined file instead of QPP and non-QPP files |
| No change for the nursing facility E/M codes, POS 02 and 10 or modifier 95 | Nothing |

## Data vendored

- `pfs_rvu_2027` (17,427 codes, 7,905 payable) and `pfs_rvu_2026` rebuilt by the new `tools/vendor_pfs_rvu.py`,
  which reproduces the 2026 artefact byte for byte before global days were added and now adds the `global_days`
  column to both; `CALENDAR_YEARS` is 2026 and 2027.
- NCCI 2027 Q1 by `tools/fetch_ncci.py`, which now builds the file names CMS uses from 2027 Q1
  (`q1-2027` instead of `2026q4`). The tables serve 2025-10-01 to 2027-03-31. The four PTP files hold 675,047,
  674,880, 675,176 and 616,753 edits; the CMS page lists 675,048 and 675,035 for files 1 and 3 (its file 3 count is
  the 2026 Q4 one), and the tool counts the rows of each file. The MUE tables of 2025 Q4 to 2026 Q4 are byte for byte
  those already vendored. The 2027 add-on table also lists 99418's and G0317's primaries, matching
  [0080](0080-coding-rule-fixes.md).
- HCC: dates of service in 2027 belong to payment year 2028, whose model and mapping CMS has not published (the
  2028 page answers 404 on 2026-12-04; PY 2027 software came out with the Advance Notice in January), so 2027 dates
  have no risk score and the summary says the model is not available, as before. When CMS posts it, run
  `tools/vendor_hcc.py --payment-year 2028 ...` and add 2028 to `PAYMENT_YEARS`.

## Not confirmed, not built

- Nothing in the final rule changes the telehealth codes or places for nursing facility visits.
- The "efficiency adjustment" (2.5% off work RVUs, repeated every three years) is already in the RVUs; it is not a
  claim rule.
- `catalog_pfs.py`, the code list behind `is_known_cpt`, is still the 2026 list: a code new in 2027 shows "Not in the
  CMS fee schedule" until that list is vendored again from ChartMate or rebuilt from RVU27A.

## Follows

- Amends [0014](0014-units-and-medicare-national-estimates.md) (one release per calendar year, now two) and
  [0019](0019-ncci-edits-and-payer-rules.md) (served dates; BB and BC are no longer "not handled").

Amended by [0113](0113-bulk-audit.md) (2026-12-13): `pfs_rvu_2025` is vendored so 2025 claims in a bulk audit are
priced, and `CALENDAR_YEARS` is 2025, 2026 and 2027 (an undated `pays_more` still compares on 2026, `UNDATED_YEAR`).
Source: CMS PFS Relative Value File RVU25D, "PFS Relative Value Files for Oct 2025 MPFS"
([page](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu25d-0),
[zip](https://www.cms.gov/files/zip/rvu25d-updated-09/11/2025.zip), 3,618,578 bytes, SHA-256
`ebe658d447353094aaf2068530045079b6875f76451defd163fe701b0c2adf79`), file `PPRRVU2025_Oct.csv` "RELEASED 09/11/2025"
(SHA-256 `8af460f38bf982b79b07269fbc8b7256a8ef3bd3aa025a9c5cb71c1e52523c56`), retrieved 2026-12-13: 16,851 codes,
7,356 payable, one conversion factor 32.3465 for every clinician (2025 has no qualifying APM factor). Artefact SHA-256
`e16719a42bc33aa19d7fa8e869d52dbbcb738cce73976e342c064ca57b1cd4ae`. `tools/vendor_pfs_rvu.py` takes
`--qualifying-factor` only for a year that has one and `--page` when the release page has another address; rebuilt
with its arguments of 2026-11-27, the 2026 manifest is unchanged. NCCI tables still start on 2025-10-01: a 2025 visit
before that gets no NCCI edits, as `NcciTables.covers` already answers, and HCC payment year 2026 is not vendored.

Amended again by [0113](0113-bulk-audit.md) (2026-12-13, dates of service from 1 Oct 2022): `pfs_rvu_2023` and
`pfs_rvu_2024` are vendored so 2023 and 2024 claims in a bulk audit are priced; `CALENDAR_YEARS` is 2023 to 2027.

- 2023: RVU23D, the October 2023 release ([page](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu23d),
  [rvu23d.zip](https://www.cms.gov/files/zip/rvu23d.zip), 3,751,820 bytes, SHA-256
  `8599ac299914cca501f3bbbcb4a33af34e5c8be8ccf99eaf1203bfee7cc7edb6`), file `PPRRVU23_OCT.csv` "RELEASED 08/01/2023"
  (SHA-256 `6558dc4fa634f462f996db05a7e6af5cbe365e93e508b8e24d1cbfb1f610dcbd`): 16,006 codes, 7,267 payable, one
  conversion factor 33.8872 all year (RVU23A, the January release, carries the same factor and the same 7,267 payable
  codes). Artefact SHA-256 `3783481093d9cc1486d8cce003f6ad6337eefcb355a0e38961112ce98df3b9c4`.
- 2024: RVU24D, the October 2024 release ([page](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu24d),
  [rvu24d.zip](https://www.cms.gov/files/zip/rvu24d.zip), 4,026,158 bytes, SHA-256
  `6c807ee09ac424b707ac2eed130ae17b91c112e6bc1e971109d120534de17fff`), file `PPRRVU24_OCT.csv` "RELEASED 08/09/2024"
  (SHA-256 `8ff8133723cdaa4d6d2b1680ff97286ffa7ab38dcd54b9108fc6020e633ef20b`): 16,502 codes, 7,322 payable,
  conversion factor 33.2875 from 2024-03-09 (the Consolidated Appropriations Act, 2024). Before that day CMS paid with
  RVU24A, "rates effective January 1, 2024, through March 8, 2024"
  ([page](https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files/rvu24a),
  [rvu24a-updated-04/01/2024.zip](https://www.cms.gov/files/zip/rvu24a-updated-04/01/2024.zip), 3,863,555 bytes,
  SHA-256 `0d25be13406d04c85501204755e5c48599a8900cf41a82899a956020e0a64e68`, `PPRRVU24_JAN.csv` SHA-256
  `034f3aa88a63e6f7ca3859c09b3945dce139171a6fc5a710300fc7b815e9b65b`), conversion factor 32.7442. RVU24D prices each
  of RVU24A's 7,320 payable codes with the same values (its other changes: 20 statuses of codes payable in neither, 180
  codes added later, 2 of them payable, G9037 and G9038, and 1 code dropped that was payable in neither), so the
  manifest keeps one artefact (SHA-256 `ee0f374b4c5390df440e7bf713974a9aededcccbd125edbd2aee667ee3bd19b1`) and names
  RVU24A's factor as `earlierConversionFactor` with `servesThrough` 2024-03-08; `FeeSchedule.on` prices a date up to
  then with it and reports release RVU24A. RVU24AR (posted 2024-04-01) is the same values with the new factor and is
  not used.

`tools/vendor_pfs_rvu.py` now reads two-digit year file names (`PPRRVU23_OCT.csv`), skips the DOS end-of-file row
(`\x1a`) of the 2023 and 2024 files, and takes `--factor-from` with `--earlier-release`, `--earlier-title` and
`--earlier-url`, refusing when the earlier release prices any payable code otherwise. Rebuilt with their recorded
arguments, the 2025 and 2026 manifests are unchanged. All retrieved 2026-12-13.
