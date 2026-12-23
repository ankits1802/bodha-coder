# 0172 The visit facts a claim carries

Date: 2026-12-23

## Context

A claim file held the patient, the coverage and the lines. Payers also ask where a visit away from the office happened,
when an inpatient was admitted, who referred the patient, the laboratory's CLIA number and the NDC of a billed drug. A
biller had to add these in the clearinghouse's portal. The owner approved the screens of 22 December.

## Decision

- **Facilities.** A practice lists the places it visits under Setup, Facilities: name, place of service, address and
  NPI, with the practice's CLIA number. They live in `practice.setup`, like payers. A facility without an NPI is sent by
  its name and address.
- **What a claim needs** comes from its place of service and codes (`codes/claim_fields.py`). A service facility is
  needed for places 13, 14, 19, 21 to 24, 31 to 34, 51 to 56, 61 and 62; an admission date for 21 and 51; a CLIA number
  when a line carries modifier QW; an NDC for each J code when the payer files as Medicaid. A claim lacking one says so and is not
  sent.
- **What is offered but not demanded.** The CLIA number shows for every laboratory code, the NDC for every J code, and the
  referring provider for every claim. A referring provider is kept whole, with last name, first name and NPI, because a
  name is never split ([0051](0051-clearinghouse-837p.md)).
- **What is filled in.** The facility of an earlier claim of the patient, or the only listed one of that place of
  service, and the practice's CLIA number. An admission date, a referral or an NDC is never copied from another claim.
- **NDC.** Eleven digits, or the three hyphened parts, which are filled with zeros to 5-4-2.
- **The checker** reads every new segment back and refuses a file whose segments are out of the guide's order.

## Consequences

- An approved visit in a facility that is not yet sent shows Service facility as missing until one is chosen.
- A home visit carries no service address of its own yet.
- A changed facility applies to claims built after the change. A file already sent keeps what it said.
- A Q code or C code that names a drug is not asked for its NDC.

Amended 2026-12-23 by [0180](0180-money-and-claims-that-settle-once.md): drug details are kept per code and modifiers,
and a service facility needs a nine-digit ZIP code.
