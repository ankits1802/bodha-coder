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
