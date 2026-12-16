from __future__ import annotations

from tests.api.remittance_helpers import era, post_era, upload_dated_note
from tests.builders import practice_with_provider

DENIAL = """GS*HP*ACMEHEALTH*BODHATEST*20261124*1200*1*X*005010X221A1~
ST*835*0001~
BPR*H*0*C*NON************20261124~
TRN*1*EFT0001*1512345678~
DTM*405*20261123~
N1*PR*ACME HEALTH PLAN*XV*ACME01~
N1*PE*LAKESIDE*XX*1234567893~
LX*1~
CLP*{denied}*4*150*0*0*CI*PCN0003~
NM1*QC*1*LINDQVIST*ANNA****MI*MEM0003~
SVC*HC:99214*150*0**1~
DTM*472*20261122~
CAS*CO*50*150~
SE*13*0001~
GE*1*1~
IEA*1*000000001~
"""
REVERSAL_AND_CORRECTION = """GS*HP*ACMEHEALTH*BODHATEST*20261208*1200*2*X*005010X221A1~
ST*835*0002~
BPR*I*95*C*ACH*CCP*01*999999992*DA*123456*1512345678**01*999988880*DA*98765*20261208~
TRN*1*EFT0002*1512345678~
DTM*405*20261207~
N1*PR*ACME HEALTH PLAN*XV*ACME01~
N1*PE*LAKESIDE*XX*1234567893~
LX*1~
CLP*{denied}*22*-150*0*0*CI*PCN0003~
NM1*QC*1*LINDQVIST*ANNA****MI*MEM0003~
SVC*HC:99214*-150*0**1~
DTM*472*20261122~
CAS*CO*50*-150~
CLP*{denied}*1*150*95*0*CI*PCN0005~
NM1*QC*1*LINDQVIST*ANNA****MI*MEM0003~
SVC*HC:99214*150*95**1~
DTM*472*20261122~
CAS*CO*45*55~
SE*18*0002~
GE*1*2~
IEA*1*000000001~
"""
OTHER_PAYER = ("N1*PR*ACME HEALTH PLAN*XV*ACME01~", "N1*PR*BETA HEALTH*XV*BETA01~")


async def _denied_then(harness, correction: str):
    practice = await practice_with_provider(harness)
    note_id = await upload_dated_note(
        harness, practice, file_name="2026-11-22 - LINDQVIST ANNA - Visit.pdf", day="2026-11-22", billed="99214"
    )
    first = await post_era(harness, practice.admin, era(denied=note_id, body=DENIAL), "denial.835")
    assert first.status_code == 200, first.text
    second = await post_era(harness, practice.admin, era(denied=note_id, body=correction), "correction.835")
    assert second.status_code == 200, second.text
    return practice, first.json()["ids"][0], second.json()["ids"][0]


async def _lines(harness, practice, remittance_id) -> list[dict]:
    response = await harness.client.get(f"/api/remittances/{remittance_id}", headers=practice.admin)
    assert response.status_code == 200, response.text
    return response.json()["lines"]


async def _next_appeal_by(harness, practice, remittance_id) -> str | None:
    listing = (await harness.client.get("/api/remittances", headers=practice.admin)).json()
    return next(item["next_appeal_by"] for item in listing["items"] if item["id"] == remittance_id)


async def test_a_reversal_is_other_and_the_denial_it_reverses_has_no_appeal_date(harness):
    practice, denial_id, correction_id = await _denied_then(harness, REVERSAL_AND_CORRECTION)

    corrected = await _lines(harness, practice, correction_id)
    assert sorted((line["billed_amount"], line["status"], line["appeal_by"]) for line in corrected) == [
        (-15000, "matched", None),
        (15000, "paid_as_billed", None),
    ]
    [denied] = await _lines(harness, practice, denial_id)
    assert (denied["status"], denied["appeal_by"]) == ("denied", None)
    assert await _next_appeal_by(harness, practice, denial_id) is None
    draft = await harness.client.get(f"/api/remittances/lines/{denied['id']}/appeal", headers=practice.admin)
    assert draft.status_code == 409
    assert draft.json()["message"] == "the payer reversed this claim in a later remittance"


async def test_a_reversal_from_another_payer_leaves_the_denial_and_its_appeal_date(harness):
    practice, denial_id, _ = await _denied_then(harness, REVERSAL_AND_CORRECTION.replace(*OTHER_PAYER))

    [denied] = await _lines(harness, practice, denial_id)
    assert (denied["status"], denied["appeal_by"]) == ("denied", "2027-05-23")
    assert await _next_appeal_by(harness, practice, denial_id) == "2027-05-23"
    draft = await harness.client.get(f"/api/remittances/lines/{denied['id']}/appeal", headers=practice.admin)
    assert draft.status_code == 200, draft.text
