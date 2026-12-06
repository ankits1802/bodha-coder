import json

from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import SigningEvent
from app.services import round_approval
from app.services.approval import ROUND_STATEMENT, SHARED_ROUND_STATEMENT
from tests.api.review_helpers import text_only_provider, texts_off
from tests.api.round_helpers import (
    GREEN,
    ORANGE,
    ROUNDS,
    approve_round,
    check_all,
    draw,
    green_notes,
    group_view,
    level_requests,
    orange_notes,
)
from tests.builders import invite_member, sign_in

CODER = "cora@lakeside.example.com"
PROVIDER_EMAIL = "varga@clinic.example.com"


async def _statements() -> set[str]:
    async with SessionFactory() as db:
        events = (await db.scalars(select(SigningEvent))).all()
    return {json.loads(event.envelope)["statement"] for event in events}


async def test_notes_a_round_cannot_approve_leave_it_at_once_so_the_round_finishes(harness, icd_catalog, monkeypatch):
    monkeypatch.setattr(round_approval, "ROUND_PAGE", 2)
    practice, ids = await orange_notes(harness, icd_catalog, 5, ask_raise_approval=True)
    round_ = await draw(harness, practice, ORANGE)
    assert (await check_all(harness, practice, round_))["round"]["status"] == "approvable"
    texts_off(monkeypatch)
    await text_only_provider(practice.provider_id)

    clicks = [await approve_round(harness, practice, round_["id"]) for _ in range(3)]

    ordered = sorted(ids)
    assert [click["skipped"] for click in clicks] == [ordered[:2], ordered[2:4], ordered[4:]]
    assert [(click["approved"], click["more"]) for click in clicks] == [([], True), ([], True), ([], False)]
    view = await group_view(harness, practice, "billed_lower")
    assert (view["round"], view["waiting"]) == (None, 0)
    assert await level_requests() == []
    refused = await harness.client.post(ROUNDS, headers=practice.admin, json=ORANGE)
    assert refused.status_code == 409


async def test_approving_a_billed_lower_round_asks_each_provider_in_one_message(harness, icd_catalog):
    practice, ids = await orange_notes(harness, icd_catalog, 5, ask_raise_approval=True)
    round_ = await draw(harness, practice, ORANGE)
    await check_all(harness, practice, round_)
    sent_before = len(harness.messenger.sent)

    approved = await approve_round(harness, practice, round_["id"])

    assert approved == {"approved": sorted(ids), "skipped": [], "more": False}
    requests = await level_requests()
    assert [(item.status, item.questions[0]["direction"]) for item in requests] == [("sent", "raise")] * 5
    assert [to for to, _ in harness.messenger.sent[sent_before:] if to == PROVIDER_EMAIL] == [PROVIDER_EMAIL]


async def test_the_round_statement_says_the_approver_checked_the_sample_only_when_they_did(harness, icd_catalog):
    practice, _ = await green_notes(harness, icd_catalog, 5)
    await invite_member(harness, practice, name="Cora Coder", email=CODER, role="coder")
    coder = await sign_in(harness.client, CODER, secret_box=practice.secrets)
    round_ = await draw(harness, practice, GREEN)
    for sample in round_["samples"]:
        path = f"{ROUNDS}/{round_['id']}/samples/{sample['note_id']}"
        checked = await harness.client.post(path, headers=coder, json={"result": "agreed"})
        assert checked.status_code == 200, checked.text

    await approve_round(harness, practice, round_["id"])

    assert await _statements() == {SHARED_ROUND_STATEMENT}
    assert ROUND_STATEMENT != SHARED_ROUND_STATEMENT
