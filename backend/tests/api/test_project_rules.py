from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select

from app.ai.contracts import ModelReply
from app.core.db import SessionFactory
from app.main import app
from app.models.quality import AuditProjectRule, AuditRuleDraft, AuditRuleHit
from app.services.rule_drafts import DRAFT_FAILED
from tests.api.audit_helpers import project_id, read_audit_note
from tests.api.rule_helpers import ROS_QUESTION, answering, asked
from tests.builders import invite_member, practice_with_provider, sign_in
from tests.fakes import FakeModelClient

NURSING_99310, NURSING_99309 = "99310, I10", "99309, I10"
REQUEST = "Flag 99310 visits whose review of systems is not system by system."
DRAFTED = {"rules": [asked(ROS_QUESTION, REQUEST, ["99310"])], "unmapped": []}
CALLS = "Note how often the patient called between visits."


def _rules(project: str) -> str:
    return f"/api/audits/{project}/rules"


async def _drafted(harness, practice, project: str, model: FakeModelClient, headers=None):
    model.answers.append(json.dumps(DRAFTED))
    answer = await harness.client.post(
        f"{_rules(project)}/draft", headers=headers or practice.admin, json={"text": REQUEST}
    )
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_the_draft_proposes_a_question_scoped_to_the_billed_code_it_names_and_keeps_the_model_cost(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)

    drafted = await _drafted(harness, practice, project, text_model)

    [rule] = drafted["rules"]
    assert (rule["kind"], rule["params"]["question"], rule["params"]["codes"], rule["status"], rule["source"]) == (
        "custom",
        ROS_QUESTION,
        ["99310"],
        "proposed",
        REQUEST,
    )
    assert drafted["unmapped"] == []
    async with SessionFactory() as db:
        [draft] = (await db.scalars(select(AuditRuleDraft))).all()
    assert (draft.text, draft.input_tokens, draft.output_tokens, draft.model) == (REQUEST, 100, 50, "fake-gemini")
    assert draft.cost_microusd is None


async def test_an_approved_question_flags_the_read_notes_answered_yes_within_its_codes_and_filters_the_notes(
    harness, icd_catalog, text_model, monkeypatch
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    answers = answering(monkeypatch)
    high = await read_audit_note(harness, practice, icd_catalog, project, 1, billed=NURSING_99310)
    await read_audit_note(harness, practice, icd_catalog, project, 2, billed=NURSING_99309)
    [rule] = (await _drafted(harness, practice, project, text_model))["rules"]
    answers.every[rule["id"]] = "flagged"

    approved = await harness.client.post(f"{_rules(project)}/{rule['id']}/approve", headers=practice.admin)
    flagged = await harness.client.get(
        f"/api/audits/{project}/notes", headers=practice.admin, params={"rule": rule["id"]}
    )

    assert approved.status_code == 200, approved.text
    assert (approved.json()["approved"], approved.json()["rules"][0]["hits"]) == (1, 1)
    assert [item["id"] for item in flagged.json()["items"]] == [high]
    later = await read_audit_note(harness, practice, icd_catalog, project, 3, billed=NURSING_99310)
    async with SessionFactory() as db:
        hits = set((await db.scalars(select(AuditRuleHit.note_id))).all())
    assert hits == {high, later}


async def test_editing_returns_a_rule_to_proposed_and_removing_clears_its_hits(
    harness, icd_catalog, text_model, monkeypatch
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    answers = answering(monkeypatch)
    await read_audit_note(harness, practice, icd_catalog, project, 1, billed=NURSING_99310)
    [rule] = (await _drafted(harness, practice, project, text_model))["rules"]
    answers.every[rule["id"]] = "flagged"
    await harness.client.post(f"{_rules(project)}/{rule['id']}/approve", headers=practice.admin)

    edited = await harness.client.put(
        f"{_rules(project)}/{rule['id']}", headers=practice.admin, json={"question": ROS_QUESTION, "codes": ["99309"]}
    )
    refused = await harness.client.put(
        f"{_rules(project)}/{rule['id']}", headers=practice.admin, json={"question": ROS_QUESTION, "codes": ["I10"]}
    )
    without_question = await harness.client.put(
        f"{_rules(project)}/{rule['id']}", headers=practice.admin, json={"codes": ["99309"]}
    )
    removed = await harness.client.delete(f"{_rules(project)}/{rule['id']}", headers=practice.admin)

    assert edited.status_code == 200, edited.text
    assert (edited.json()["rules"][0]["status"], edited.json()["rules"][0]["params"]["codes"]) == (
        "proposed",
        ["99309"],
    )
    assert (edited.json()["rules"][0]["hits"], refused.status_code, without_question.status_code) == (0, 422, 422)
    assert (removed.status_code, removed.json()["rules"]) == (200, [])
    again = await harness.client.post(f"{_rules(project)}/{rule['id']}/approve", headers=practice.admin)
    assert again.status_code == 409


async def test_a_coder_drafts_and_approves_rules_and_other_roles_and_practices_are_refused(harness, text_model):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, name="Casey Coder", email="coder@lakeside.example.com", role="coder")
    await invite_member(harness, practice, name="Bea Biller", email="biller@lakeside.example.com", role="biller")
    coder = await sign_in(harness.client, "coder@lakeside.example.com", secret_box=practice.secrets)
    biller = await sign_in(harness.client, "biller@lakeside.example.com", secret_box=practice.secrets)
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")
    project = await project_id(harness, practice)

    [rule] = (await _drafted(harness, practice, project, text_model, headers=coder))["rules"]
    approved = await harness.client.post(f"{_rules(project)}/{rule['id']}/approve", headers=coder)

    assert approved.status_code == 200
    assert (await harness.client.get(_rules(project), headers=biller)).status_code == 403
    assert (await harness.client.get(_rules(project), headers=harbor.admin)).status_code == 404
    stranger = await harness.client.post(f"{_rules(project)}/{rule['id']}/approve", headers=harbor.admin)
    assert stranger.status_code == 404


async def test_words_needing_records_outside_the_note_are_named_and_a_rule_bodha_refuses_is_named_incomplete(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    outside = {"rules": [], "unmapped": [{"source": CALLS, "reason": "outside_records"}]}
    thin = "Flag 99310 visits with a thin exam."
    refused = {"rules": [asked("Is the exam thin?", thin, ["I10"])], "unmapped": []}
    text_model.answers.extend([json.dumps(outside), json.dumps(refused)])

    named = await harness.client.post(f"{_rules(project)}/draft", headers=practice.admin, json={"text": CALLS})
    incomplete = await harness.client.post(f"{_rules(project)}/draft", headers=practice.admin, json={"text": thin})

    assert (named.status_code, incomplete.status_code) == (200, 200), incomplete.text
    assert named.json() == {"rules": [], "unmapped": [{"text": CALLS, "reason": "outside_records"}]}
    assert incomplete.json() == {"rules": [], "unmapped": [{"text": thin, "reason": "incomplete"}]}


async def test_a_model_answer_bodha_cannot_read_answers_unavailable_and_keeps_nothing(harness, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    text_model.answers.append("not json at all")

    answer = await harness.client.post(f"{_rules(project)}/draft", headers=practice.admin, json={"text": REQUEST})

    assert answer.status_code == 503
    async with SessionFactory() as db:
        assert (await db.scalars(select(AuditRuleDraft))).all() == []


async def test_a_free_text_answer_after_the_format_was_refused_says_try_again_instead_of_clearing_the_request(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)

    class RefusedFormat(FakeModelClient):
        async def generate(self, prompt, *, schema, pdf=None, system=None):
            await super().generate(prompt, schema=schema, pdf=pdf, system=system)
            return ModelReply(
                text="Here are the checks I would run.",
                model="fake-gemini",
                input_tokens=1,
                output_tokens=1,
                schema_applied=False,
            )

    app.state.text_model = RefusedFormat(["unused"])
    answer = await harness.client.post(f"{_rules(project)}/draft", headers=practice.admin, json={"text": REQUEST})

    assert (answer.status_code, answer.json()["message"]) == (
        503,
        "Bodha could not turn this into rules just now; try again",
    )
    async with SessionFactory() as db:
        assert (await db.scalars(select(AuditRuleDraft))).all() == []


@dataclass
class Overtaken(FakeModelClient):
    overtake: Callable[[], Awaitable[Any]] | None = None

    async def generate(self, prompt, *, schema, pdf=None, system=None) -> ModelReply:
        overtake, self.overtake = self.overtake, None
        if overtake is not None:
            await overtake()
        return await super().generate(prompt, schema=schema, pdf=pdf, system=system)


async def _stored() -> tuple[list[AuditRuleDraft], list[AuditProjectRule]]:
    async with SessionFactory() as db:
        drafts = (await db.scalars(select(AuditRuleDraft).order_by(AuditRuleDraft.created_at))).all()
        rules = (await db.scalars(select(AuditProjectRule))).all()
    return list(drafts), list(rules)


async def test_a_model_that_does_not_answer_in_time_says_try_again_and_keeps_nothing(harness, text_model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    text_model.answers.append(TimeoutError())

    answer = await harness.client.post(f"{_rules(project)}/draft", headers=practice.admin, json={"text": REQUEST})

    assert (answer.status_code, answer.json()["message"]) == (503, DRAFT_FAILED)
    assert await _stored() == ([], [])


async def test_sending_the_same_request_again_soon_after_returns_the_rules_it_proposed_without_asking_again(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    first = await _drafted(harness, practice, project, text_model)

    again = await harness.client.post(f"{_rules(project)}/draft", headers=practice.admin, json={"text": REQUEST})

    assert again.status_code == 200, again.text
    assert again.json() == first
    assert len(text_model.calls) == 1
    drafts, rules = await _stored()
    assert (len(drafts), len(rules)) == (1, 1)


async def test_sending_the_same_request_again_after_removing_its_rule_asks_again_instead_of_answering_nothing(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    [first] = (await _drafted(harness, practice, project, text_model))["rules"]
    await harness.client.delete(f"{_rules(project)}/{first['id']}", headers=practice.admin)

    again = await _drafted(harness, practice, project, text_model)

    assert len(text_model.calls) == 2
    assert [rule["status"] for rule in again["rules"]] == ["proposed"]
    assert again["rules"][0]["id"] != first["id"]


async def test_a_send_answered_after_the_same_request_was_saved_proposes_nothing_new_and_still_keeps_its_cost(
    harness, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    sent = {"text": REQUEST}
    overtaking = []

    async def send_again() -> None:
        overtaking.append(await harness.client.post(f"{_rules(project)}/draft", headers=practice.admin, json=sent))

    app.state.text_model = Overtaken([json.dumps(DRAFTED), json.dumps(DRAFTED)], overtake=send_again)
    late = await harness.client.post(f"{_rules(project)}/draft", headers=practice.admin, json=sent)

    [early] = overtaking
    assert (early.status_code, late.status_code) == (200, 200)
    assert late.json() == early.json()
    drafts, rules = await _stored()
    assert len(rules) == 1
    assert [(draft.input_tokens, draft.answer.get("repeat_of")) for draft in drafts] == [
        (100, None),
        (100, drafts[0].id),
    ]
