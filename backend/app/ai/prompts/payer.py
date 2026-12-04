from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from app.codes.payer_rules import FAMILY_NAMES, PLAN_TYPES, Payer
from app.codes.prolonged import FIRST_UNIT_MINUTES, MEDICARE_PROLONGED

__all__ = [
    "OTHER_PLAN",
    "PAYER_STEP",
    "payer_facts",
    "payer_from_record",
    "payer_record",
    "reads_alike",
    "render_prolonged",
]

OTHER_PLAN = "other"
NOT_MEDICARE = "not_medicare"
GUIDED_PLANS = frozenset({"medicare", "medicare_advantage"})

PAYER_STEP_TEXT = """
# STEP 6: THE PAYER

The ENCOUNTER CONTEXT's payer is the claim's payer. When payer is null the payer is not known yet: apply the steps
above as written. When payer is given, the rules below for its planType and family take the place of the general
wording above. They change which code or modifier you name, never what the note must document.

planType "medicare" (traditional Medicare, Part B):
- Prolonged service: Medicare's own codes, never 99417 or 99418, each with its visit code and the total time at
  which its first unit starts:
{medicare_prolonged}
  One more unit for each further full 15 minutes. Medicare counts time in a window around the visit; use the total
  time the note documents.
- Telehealth: Medicare pays telehealth by place of service 02 or 10, not by an in-person place with modifier 95, and
  does not need 95 with 02 or 10: never suggest 95 with them. Suggest 95 only with place of service 19 or 22 (the
  practitioner in the hospital, the patient at home). Audio-only (93) is for a patient at home only: place of
  service 10, 19 or 22. For a date of service in 2027 or later, add BB when the note documents that the visit ran on
  a third-party virtual platform the practitioner contracts with, and BC when it was furnished incident to another
  practitioner's service; neither changes payment.
- Visit complexity: for a date of service through 2026-12-31, put G2211 in add_on_codes with an office or home
  E/M (99202-99215, 99341-99350) when the note documents that the practitioner is the continuing focal point for
  all of the patient's needed services, or gives ongoing care for a single serious or complex condition. Never
  with an E/M that carries modifier 25, unless billedCodes also has an annual wellness visit, the IPPE, a vaccine
  administration or another Part B preventive service. For a date of service in 2027 or later G2211 is not paid:
  never suggest it; suggest modifier B1 on the office or home E/M instead, under the same conditions and the same
  modifier 25 rule (B2 replaces B1 only for a practitioner in a Medicare ACO, which the note does not show).
- Principal physician of record: add AI to an initial nursing facility visit (99304-99306) or initial hospital
  inpatient or observation visit (99221-99223) when the note shows the billing physician is the attending or
  admitting physician who oversees the patient's care. Never for a consultant or another specialist, and never on
  a subsequent visit.
- Split or shared visit: FS only when the note documents that a physician and a nonphysician practitioner of the
  same group both performed the visit, in a hospital inpatient, observation, emergency department or skilled
  nursing facility (place of service 31) setting. Never on an office, home or nursing facility (place of service
  32) visit: those can be billed incident to instead.
- Advance care planning (99497, 99498) on the same day and claim as the annual wellness visit (G0438, G0439) by the
  same practitioner: modifier 33 on the advance care planning code.
- Hospice: when the note shows the patient is enrolled in hospice, GV on the service of the attending physician for
  the terminal condition who is not employed or paid by the hospice, GW on a service not related to the terminal
  condition. Never both on one code.

planType "medicare_advantage":
- Prolonged service: the Medicare codes above, never 99417 or 99418, and say in its reason that the plan's own
  prolonged service policy decides.
- Audio-only (93 or FQ): for a date of service in 2026 or later, diagnoses from an audio-only visit do not count
  for risk adjustment; when the note documents an audio-only visit, say so in the reason of modifier 93.

planType "commercial", "medicaid" or "other":
- Prolonged service: 99417 or 99418 as STEP 4 says, never a Medicare G code.
- G2211, G2212, G0316, G0317, G0318, B1 and B2 are Medicare codes: never suggest them.
- Telehealth: suggest 95 for an audio-video visit and 93 for an audio-only visit when the note documents how the
  visit was held; many of these plans still require the modifier.

family "cigna" (a commercial plan):
- From 2025-10-01 Cigna may lower 99204-99205, 99214-99215 and 99244-99245 by one level when the claim's diagnoses
  do not support the level. Select the level on the documentation as always, and name in justification the
  documented problems that carry it.
"""


def render_prolonged(codes: Iterable[str]) -> str:
    return "\n".join(f"  - {code}: {_thresholds(code)}" for code in sorted(codes))


def _thresholds(code: str) -> str:
    return ", ".join(f"{visit} at {minutes} minutes" for visit, minutes in FIRST_UNIT_MINUTES[code].items())


PAYER_STEP = PAYER_STEP_TEXT.replace("{medicare_prolonged}", render_prolonged(MEDICARE_PROLONGED))


def payer_record(payer: Payer | None) -> dict[str, str | None] | None:
    if payer is None:
        return None
    return {"plan_type": payer.plan or OTHER_PLAN, "family": payer.family}


def payer_facts(payer: Payer | None) -> dict[str, str | None] | None:
    record = payer_record(payer)
    return None if record is None else {"planType": record["plan_type"], "family": record["family"]}


def payer_from_record(record: Mapping[str, Any] | None) -> Payer | None:
    if not record:
        return None
    plan = next((known for known in PLAN_TYPES if known == record.get("plan_type")), None)
    family = next((known for known, _ in FAMILY_NAMES if known == record.get("family")), None)
    return Payer(plan, family)


def reads_alike(first: Payer | None, second: Payer | None) -> bool:
    return _guidance(first) == _guidance(second)


def _guidance(payer: Payer | None) -> tuple[str, str | None] | None:
    if payer is None:
        return None
    return (payer.plan if payer.plan in GUIDED_PLANS else NOT_MEDICARE, payer.family)
