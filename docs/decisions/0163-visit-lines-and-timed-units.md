# 0163 Every visit line is judged, and timed units follow the visit and the payer

Date: 2026-12-22

Amends [0054](0054-prolonged-service-99417.md) and [0152](0152-a-raise-and-the-prolonged-code-beside-it.md).

## Decision

- **Visit lines** (`services/visit_lines.py`). The visit judged is the first billed visit code the reading does not
  refuse. Another visit line takes the reading's own verdict. When the reading refuses the only visit while the
  verified evidence supports it, the code stays and the coder decides. A better paid replacement stays the coder's
  choice, and so does a replacement with no Medicare price.
- **Prolonged units** are counted over all lines of the code. A correction puts the units on the first line and
  removes the others.
- **One prolonged code** (`services/prolonged_families.py`). A claim holds a CPT code (99417, 99418) or a Medicare
  code (G2212, G0316 to G0318), not both. Medicare and Medicare Advantage keep the G code, commercial plans and
  Medicaid the CPT code. With no known payer the billed codes stay and the coder decides. 0054 left the payer's choice
  to the claim checks, and still does for a single code.
- **The visit the coder keeps** decides the units. When a visit change is accepted by default, the finding also stores
  the units for the billed visit (`detail.units_if_visit_kept`), and `routing.claim` uses them if the coder keeps it.
  0152 covered only changes that wait for the coder.
- **Critical care** (`codes/critical_care.py`). 99292 starts at 75 minutes in CPT and at 104 for Medicare (CY 2023
  physician fee schedule final rule), then one unit per full 30 minutes. With no known payer, either count is
  accepted, and any other is corrected to the CPT count.
- **99417 beside 99483** is judged against 99483.
- **Excludes1 pairs** (`services/diagnosis_conflicts.py`). A documented diagnosis that cannot be billed with another
  on the claim is asked about instead of added.
- **Separately billed minutes.** A raise on time names advance care planning, tobacco counselling or psychotherapy
  billed the same day, whose minutes do not count toward the visit.

## Consequences

- The prompt is unchanged. It still names 99292 from 104 minutes, so a commercial claim gets no suggestion between 75
  and 103 minutes, but a billed unit in that range is left alone.
