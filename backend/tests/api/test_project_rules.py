from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.ai.contracts import ModelReply
from app.core.db import SessionFactory
from app.main import app
from app.models.quality import AuditRuleDraft, AuditRuleHit
from tests.api.audit_helpers import project_id, read_audit_note
from tests.builders import invite_member, practice_with_provider, sign_in
from tests.fakes import FakeModelClient

NURSING_99310, NURSING_99309 = "99310, I10", "99309, I10"
REQUEST = "Flag 99310 visits. Note how long each call lasted."
DRAFTED = {
    "rules": [{"part": 0, "kind": "billed_code_in", "codes": ["99310"]}],
    "unmapped": [{"part": 1, "reason": "not_recorded"}],
}


@pytest.fixture
def model():
    fake = FakeModelClient([])
    before = getattr(app.state, "text_model", None)
    app.state.text_model = fake
    yield fake
    app.state.text_model = before


def _rules(project: str) -> str:
    return f"/api/audits/{project}/rules"


async def _drafted(harness, practice, project: str, model: FakeModelClient, headers=None):
    model.answers.append(json.dumps(DRAFTED))
    answer = await harness.client.post(
        f"{_rules(project)}/draft", headers=headers or practice.admin, json={"text": REQUEST}
    )
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_the_draft_proposes_catalogue_rules_names_what_it_cannot_check_and_keeps_the_model_cost(harness, model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)

    drafted = await _drafted(harness, practice, project, model)

    [rule] = drafted["rules"]
    assert (rule["kind"], rule["params"]["codes"], rule["status"], rule["source"]) == (
        "billed_code_in",
        ["99310"],
        "proposed",
        "Flag 99310 visits.",
    )
    assert drafted["unmapped"] == [{"text": "Note how long each call lasted.", "reason": "not_recorded"}]
    async with SessionFactory() as db:
        [draft] = (await db.scalars(select(AuditRuleDraft))).all()
    assert (draft.text, draft.input_tokens, draft.output_tokens, draft.model) == (REQUEST, 100, 50, "fake-gemini")
    assert draft.cost_microusd is None


async def test_an_approved_rule_flags_the_read_notes_it_holds_for_and_filters_the_notes(harness, icd_catalog, model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    high = await read_audit_note(harness, practice, icd_catalog, project, 1, billed=NURSING_99310)
    await read_audit_note(harness, practice, icd_catalog, project, 2, billed=NURSING_99309)
    [rule] = (await _drafted(harness, practice, project, model))["rules"]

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


async def test_editing_returns_a_rule_to_proposed_and_removing_clears_its_hits(harness, icd_catalog, model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    await read_audit_note(harness, practice, icd_catalog, project, 1, billed=NURSING_99310)
    [rule] = (await _drafted(harness, practice, project, model))["rules"]
    await harness.client.post(f"{_rules(project)}/{rule['id']}/approve", headers=practice.admin)

    edited = await harness.client.put(
        f"{_rules(project)}/{rule['id']}", headers=practice.admin, json={"codes": ["99309"]}
    )
    refused = await harness.client.put(
        f"{_rules(project)}/{rule['id']}", headers=practice.admin, json={"codes": ["I10"]}
    )
    removed = await harness.client.delete(f"{_rules(project)}/{rule['id']}", headers=practice.admin)

    assert edited.status_code == 200, edited.text
    assert (edited.json()["rules"][0]["status"], edited.json()["rules"][0]["params"]["codes"]) == (
        "proposed",
        ["99309"],
    )
    assert (edited.json()["rules"][0]["hits"], refused.status_code) == (0, 422)
    assert (removed.status_code, removed.json()["rules"]) == (200, [])
    again = await harness.client.post(f"{_rules(project)}/{rule['id']}/approve", headers=practice.admin)
    assert again.status_code == 409


async def test_a_coder_drafts_and_approves_rules_and_other_roles_and_practices_are_refused(harness, model):
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, name="Casey Coder", email="coder@lakeside.example.com", role="coder")
    await invite_member(harness, practice, name="Bea Biller", email="biller@lakeside.example.com", role="biller")
    coder = await sign_in(harness.client, "coder@lakeside.example.com", secret_box=practice.secrets)
    biller = await sign_in(harness.client, "biller@lakeside.example.com", secret_box=practice.secrets)
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")
    project = await project_id(harness, practice)

    [rule] = (await _drafted(harness, practice, project, model, headers=coder))["rules"]
    approved = await harness.client.post(f"{_rules(project)}/{rule['id']}/approve", headers=coder)

    assert approved.status_code == 200
    assert (await harness.client.get(_rules(project), headers=biller)).status_code == 403
    assert (await harness.client.get(_rules(project), headers=harbor.admin)).status_code == 404
    stranger = await harness.client.post(f"{_rules(project)}/{rule['id']}/approve", headers=harbor.admin)
    assert stranger.status_code == 404


async def test_a_part_the_answer_skips_or_whose_rule_bodha_refuses_is_named_as_having_no_check(harness, model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    request = "Flag notes with a thin exam. Flag 99310 visits. Note how long each call lasted."
    answer = {"rules": [{"part": 0, "kind": "exam_systems_below"}], "unmapped": [{"part": 2, "reason": "not_recorded"}]}
    model.answers.append(json.dumps(answer))

    drafted = await harness.client.post(f"{_rules(project)}/draft", headers=practice.admin, json={"text": request})

    assert drafted.status_code == 200, drafted.text
    assert drafted.json()["rules"] == []
    assert drafted.json()["unmapped"] == [
        {"text": "Flag notes with a thin exam.", "reason": "no_check"},
        {"text": "Flag 99310 visits.", "reason": "no_check"},
        {"text": "Note how long each call lasted.", "reason": "not_recorded"},
    ]


async def test_a_model_answer_bodha_cannot_read_answers_unavailable_and_keeps_nothing(harness, model):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    model.answers.append("not json at all")

    answer = await harness.client.post(f"{_rules(project)}/draft", headers=practice.admin, json={"text": REQUEST})

    assert answer.status_code == 503
    async with SessionFactory() as db:
        assert (await db.scalars(select(AuditRuleDraft))).all() == []


async def test_a_free_text_answer_after_the_format_was_refused_says_try_again_instead_of_clearing_the_request(
    harness, model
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
