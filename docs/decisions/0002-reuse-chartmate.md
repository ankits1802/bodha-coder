# 0002 Reuse ChartMate's code sets and review flows

Context: ChartMate already holds checked ICD-10-CM data, the CMS MIPS catalog and the CDI, audit,
E/M and MIPS prompts. Taken from the ChartMate commit `b9935cef`.

Choice: vendor, unchanged, `icd10cm_2026/2027.tsv.gz` with their manifests, `catalog_pfs.py`,
`cms_mips_2026.py` and `mips_catalog.py`; adapt only the imports of `mips_reporting_codes.py`
and the pure parts of `mips_scope.py` (scope source `practice`, no facility level); port the
prompts and schemas of `scan_cdi_gaps`, `generate_audit_checklist`, `suggest_cpt_em_codes` and
`identify_mips_quality_measures` behind Bodha's `ModelClient`, as one bundled call per note with
a top-up call for sections that fail validation.

Dropped: ChartMate's practice-specific plan wording, the "always true" audit lines, note-editing
remediation, the replay hooks, the split-into-separate-calls rescue on timeout, and the retry of
unrecognised errors (it hid bugs as outages).

Fixed while porting:

- new-patient office time bands, and the deleted code 99318
- prescription drug management is Moderate risk; two or more stable chronic illnesses are a
  Moderate problem; an acute illness with systemic symptoms is Moderate, not High
- stable COPD is J44.9, not J44.0
- audit standards judge what the note shows instead of always passing; a short review of systems
  or exam no longer fails a note
- CDI queries carry no pre-written answer text, so they cannot lead the provider

Follows: when ChartMate updates a vendored file, copy it again rather than editing Bodha's copy.

Amended by [0113](0113-bulk-audit.md) (2026-12-13): the ICD-10-CM FY 2025 release (dates of service 2024-10-01 to
2025-09-30) is vendored from CMS, not ChartMate, so a two-year bulk audit can be read. Source: the CMS
[ICD-10 page](https://www.cms.gov/medicare/coding-billing/icd-10-codes),
[2025-code-descriptions-tabular-order.zip](https://www.cms.gov/files/zip/2025-code-descriptions-tabular-order.zip)
(2,317,827 bytes, SHA-256 `4f6c65f0034736d2b02fa9eb1128aab564fa673dd4d99363f8b2167af3994816`), file
`icd10cm_order_2025.txt` (SHA-256 `88ec3c01a58a2d4ee14b670550197b437a2cfbb7a1097fad0848e0e2690f9b13`; the April 2025
update's copy is byte for byte the same, so one release serves the whole fiscal year), retrieved 2026-12-13. It holds
97,584 codes, 74,260 billable, as the CMS addenda report counts (23,324 headers and 74,260 codes). `tools/vendor_icd.py`
writes `icd10cm_2025.tsv.gz` (SHA-256 `f01021da83f585813b89978b537be80435b4190020dca99f2cf645f8d50b5583`) in the
format of the 2026 file: every order-file row, the dotted and undotted code, the billable flag from the order file,
the short and long descriptions, the nearest listed ancestor and the depth. Run on the CDC 2026 order file, the tool
gives the 2026 artefact's content byte for byte (the gzip header differs). Its manifest adds the source page, the
order file's SHA-256, the dates it serves and the content's SHA-256 to the keys of the 2026 manifest. The FY 2025
conventions (`icd10cm_conventions_2025`: 437 manifestation codes, 5,255 Excludes1 rows) come from the CMS
[2025-code-tables-tabular-and-index.zip](https://www.cms.gov/files/zip/2025-code-tables-tabular-and-index.zip)
(`icd10cm_tabular_2025.xml`, SHA-256 `51281afa4fe518eb2a817de07dfff326ec84a6876851b7250a74e33ed2e0c057`) through
`tools/vendor_icd_conventions.py`, because the conventions load every release the catalog loads.

Amended again by [0113](0113-bulk-audit.md) (2026-12-13, dates of service from 1 Oct 2022): FY 2023 and FY 2024 are
vendored through the same tools, also outside ChartMate. FY 2023 is two releases, because the April 1, 2023 update
added 50 codes (42 of them billable, among them Z59.10 to Z59.19 and Z91.141) and made 7 billable codes headers
(Z59.1, Z91.14, Z91.15, Y07.01 to Y07.04):

- `icd10cm_2023`, dates of service 2022-10-01 to 2023-03-31: CDC NCHS
  [icd10-Order-CodeFiles2023.zip](https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2023/icd10-Order-CodeFiles2023.zip)
  (2,404,202 bytes, SHA-256 `a7bfd4511dc154bff96fe0ced5fcd633bd26f997ccd6ae386f5c24595e1789b5`), file
  `icd10cm-order-2023.txt` (SHA-256 `7db4a5e31b599b0bcf0a332d4553e30135ee87355dad443bdadbccfa99a73229`): 96,745 codes,
  73,639 billable. Artefact SHA-256 `7106b98a7485fb287d987244065d9fa44009100f0ca9518af7c2f908e49f19a5`. The CMS page
  posts only the April version of FY 2023 (next item).
- `icd10cm_2023-04`, 2023-04-01 to 2023-09-30: CMS
  [2023-code-descriptions-tabular-order-updated-01/11/2023.zip](https://www.cms.gov/files/zip/2023-code-descriptions-tabular-order-updated-01/11/2023.zip)
  (2,387,419 bytes, SHA-256 `cc7158228f6de01aa08650cc3afe446973a879dd78d44f1fec7150d45cfe1e06`), file
  `icd10cm_order_2023.txt` (SHA-256 `bbf03fe0c6af713f66d9e73d9f0af193c12736989459161c7217960993dd2bad`, the same bytes
  as the CDC April 1, 2023 order file): 96,795 codes, 73,674 billable. Artefact SHA-256
  `31941ebcb945a71becca60484646202639656e696fb15993cba2e9278e585124`.
- `icd10cm_2024`, 2023-10-01 to 2024-09-30: CMS
  [2024-code-descriptions-tabular-order-updated-02/01/2024.zip](https://www.cms.gov/files/zip/2024-code-descriptions-tabular-order-updated-02/01/2024.zip)
  (2,459,697 bytes, SHA-256 `4b30a68a011edb4aaa5ad3747971ef26f3be09eb925821d78b0d4584be977e3e`), file
  `icd10cm_order_2024.txt` (SHA-256 `d116081f3da8784e78173008449d23e383ecb8143f03c2e0a2d57223aeaa1a06`): 97,296 codes,
  74,044 billable. Artefact SHA-256 `a14b37164cf12207a5e0c722cc609e232ea1ebb1617ae03245f1279d7d2cffb2`. The CDC
  October 2023 and April 2024 order files are the same bytes (the April 2024 update corrected typographical errors
  and added no codes), so one release serves the fiscal year.

The conventions: `icd10cm_conventions_2023` (424 manifestation codes, 5,256 Excludes1 rows) from CDC
[icd10cm-Tabular-Index-2023.zip](https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/2023/icd10cm-Tabular-Index-2023.zip)
(SHA-256 `1055e88500773e4929eade254d1ec005d86b6b2737fce87fe504a9dc16793967`, `icd10cm-tabular-2023.xml`
`ef862d47d79c69b19d4228855b9a79299e8e004edc14190167b1e66daa8c5825`); `icd10cm_conventions_2023-04` (424, 5,257: the
new Z62.814 excludes T74.A2) from CMS
[2023-code-tables-tabular-and-index-updated-01/11/2023.zip](https://www.cms.gov/files/zip/2023-code-tables-tabular-and-index-updated-01/11/2023.zip)
(SHA-256 `ea2c13d265ef837e1bd58c8ce552901de6a9f4eeebf8c13a8b4774d43336d6fd`, `icd10cm_tabular_2023.xml`
`dedada4f064bb793103be0ebc0e853d44e30fe3f37dc17c117b38a46c152349e`, the same bytes as the CDC April 1, 2023 tabular);
`icd10cm_conventions_2024` (437, 5,256) from CMS
[2024-code-tables-tabular-and-index-updated-02/01/2024.zip](https://www.cms.gov/files/zip/2024-code-tables-tabular-and-index-updated-02/01/2024.zip)
(SHA-256 `ce8d31737ef33e8b2de31810dfda7eb755d4180dee47c5db9139f69a0094f62a`, `icd10cm_tabular_2024.xml`
`8f7be1134b6fb15888e0dd39734500eccd6f22981bf0558c5ca8b8b594ec25a6`, the April 2024 tabular). All retrieved
2026-12-13; `tools/vendor_icd.py` rebuilds the 2025 manifest byte for byte after the change that lets it name a
mid-year release.
