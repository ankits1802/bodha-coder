# Technical debt

Each entry: what is below standard, why it was left, what would clear it. The hygiene check
fails if the number of entries rises.

### Coder sign-off pending: MIPS reporting codes and the evaluation gold set

The MIPS reporting codes were verified against CMS 2026 specifications on 2026-11-27; a coder's
sign-off is still recommended ([0021](decisions/0021-mips-codes-verified.md)). The 48 expected claims of
the synthetic gold set (`tools/gold_set/cases.json`) were written by construction and pass the validator,
but no certified coder has audited them, so accuracy numbers from that set are provisional
([0049](decisions/0049-synthetic-gold-set.md)). The prolonged time table (99417 and 99418 with their CPT visit codes, G2212 and G0316 to G0318 with
Medicare's; 99418 with 99306 at 65 minutes is derived, not printed by the AMA; 99417 on a Medicare Advantage
claim as a risk) awaits the same review ([0054](decisions/0054-prolonged-service-99417.md),
[0080](decisions/0080-coding-rule-fixes.md)), as do the payer rules the E/M prompt gives the model in its step 6,
the page-one payer confidences ([0059](decisions/0059-payer-known-when-the-note-is-read.md)), the stay window,
same-day, telehealth family, place of service, modifier and ICD-10-CM convention rules and the gold cases GS-61
to GS-63 ([0080](decisions/0080-coding-rule-fixes.md)), and the 2027 Medicare rules
([0081](decisions/0081-medicare-2027-changes.md)). Clear each part when a certified coder has
reviewed it and the review (who, when, changes made) is recorded in its decision.

### ESLint plugins declare an older ESLint peer

`eslint-plugin-react`, `-import` and `-jsx-a11y` (through `eslint-config-next`) still declare
ESLint 9 as their peer, so `npm ls` reports ESLint 10 as an invalid peer of them. Lint runs and reports
correctly. Checked on 2026-11-27 against the npm `latest` tags: `eslint` 10.15.0, `eslint-config-next`
16.4.6 (peer `>=9.0.0`), `eslint-plugin-react-hooks` 7.1.1 (declares `^10.0.0`), `eslint-plugin-react`
7.37.5 (up to `^9.7`), `eslint-plugin-import` 2.32.0 (up to `^9`), `eslint-plugin-jsx-a11y` 6.10.2 (up to
`^9`). Clear it when those three declare ESLint 10.

### openapi-typescript declares a TypeScript 5 peer

`openapi-typescript` 7.13.0 (npm `latest` on 2026-11-27) declares `typescript ^5.x` as its peer, and
the project is on TypeScript 6.0.3, so `frontend/package.json` overrides that peer with the project's
TypeScript. The generator uses only the printer and node factory API, and CI fails if `schema.ts`
ever comes out different ([0022](decisions/0022-typed-responses.md)). Clear it by removing the
`overrides` entry once openapi-typescript declares TypeScript 6.

### New ICD-10 codes have no HCC until the midyear mapping is vendored

The CMS-HCC V28 payment year 2027 initial mapping covers codes valid through FY2026, so FY2027 codes map to
no HCC. On 2026-12-04 CMS had published no PY2027 midyear or final mapping (the 2027 page lists only the
initial files) and no payment year 2028 software, so 2027 dates of service have no risk score. Clear it by
running `tools/vendor_hcc.py` with the midyear or final zip once CMS posts it (the PY2026 ones came in
December and March), and again with `--payment-year 2028` for the 2028 software (expected with the 2028
Advance Notice, around January 2027), then adding 2028 to `PAYMENT_YEARS`.

