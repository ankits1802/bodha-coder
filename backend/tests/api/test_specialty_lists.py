from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Practice as PracticeRow
from app.models import SpecialtyList
from app.models.quality import AuditProjectRule
from app.services.specialty_rules import review_rules
from tests.api.audit_helpers import project_id
from tests.api.membership_helpers import access_log
from tests.api.rule_helpers import ROS_QUESTION, asked, practice_drafted, rules_path
from tests.builders import practice_with_member, practice_with_provider, sign_in

LISTS = "/api/practice/specialty-lists"
INTERNAL, CARDIOLOGY = "internal-medicine", "cardiology"
VISIT_LEVEL = "internal-medicine-visit-level"
REQUEST = "Flag notes whose review of systems is not system by system."


@pytest.fixture(autouse=True)
def lists_on(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "specialty_presets", "all")


async def _list(harness, practice, key: str = INTERNAL, provider_id: str | None = None) -> dict:
    asked_for = {"provider_id": provider_id} if provider_id else {}
    answer = await harness.client.get(f"{LISTS}/{key}", headers=practice.admin, params=asked_for)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _body(shown: dict, **changes) -> dict:
    rules = [{"id": rule["id"], "kind": rule["kind"], "params": _params(rule)} for rule in shown["rules"]]
    codes = [item["code"] for item in shown["codes"]]
    scope = {"provider_id": shown["provider_id"], "revision": shown["revision"]}
    return {**scope, "codes": codes, "rules": rules, **changes}


def _params(rule: dict) -> dict:
    return {name: value for name, value in rule["params"].items() if value is not None}


async def _save(harness, practice, body: dict, key: str = INTERNAL):
    return await harness.client.put(f"{LISTS}/{key}", headers=practice.admin, json=body)


async def _restore(harness, practice, shown: dict):
    body = {"provider_id": shown["provider_id"], "revision": shown["revision"]}
    return await harness.client.post(f"{LISTS}/{INTERNAL}/restore", headers=practice.admin, json=body)


async def _audit_rules(harness, practice, project: str) -> dict[str, dict]:
    listed = await harness.client.get(rules_path(project), headers=practice.admin)
    assert listed.status_code == 200, listed.text
    return {rule["preset_rule"]: rule for rule in listed.json()["rules"]}


async def _give_specialty(harness, practice, specialty: str) -> None:
    provider = {"name": "Elena Varga", "credential": "MD", "specialty": specialty, "npi": "1234567893"}
    contact = {"place_code": "11", "email": "varga@clinic.example.com"}
    path = f"/api/providers/{practice.provider_id}"
    saved = await harness.client.put(path, headers=practice.admin, json={**provider, **contact})
    assert saved.status_code == 204, saved.text


async def test_nothing_of_a_preset_reaches_a_practice_until_it_is_on(harness, monkeypatch):
    monkeypatch.setattr(get_settings(), "specialty_presets", "another-practice")
    practice = await practice_with_provider(harness)

    project = await project_id(harness, practice)

    assert (await harness.client.get(LISTS, headers=practice.admin)).status_code == 404
    assert (await harness.client.get("/api/practice/setup", headers=practice.admin)).json()["specialty_lists"] is False
    assert await _audit_rules(harness, practice, project) == {}
    async with SessionFactory() as db:
        assert await review_rules(db, await db.get_one(PracticeRow, practice.id), practice.provider_id) is None


async def test_every_specialty_is_listed_and_a_preset_shows_its_codes_rules_and_sources(harness):
    practice = await practice_with_provider(harness)

    listed = (await harness.client.get(LISTS, headers=practice.admin)).json()
    shown = await _list(harness, practice)

    assert len(listed) == 67
    assert [item["key"] for item in listed if item["providers"]] == [INTERNAL]
    assert not any(item["edited"] for item in listed)
    assert (shown["state"], shown["revision"]) == ("preset", 0)
    assert shown["providers"] == [{"id": practice.provider_id, "name": "Elena Varga"}]
    assert {"99213", "99497"} <= {item["code"] for item in shown["codes"] if item["label"]}
    level = next(rule for rule in shown["rules"] if rule["id"] == VISIT_LEVEL)
    assert level["source"] and level["needs"] and level["params"]["question"].endswith("?")
    assert "internal-medicine-depression-screen" not in {rule["id"] for rule in shown["rules"]}


async def test_a_new_audit_checks_the_rules_of_its_providers_specialty_and_one_can_be_left_out(harness):
    practice = await practice_with_provider(harness)
    shown = await _list(harness, practice)

    project = await project_id(harness, practice)
    copies = await _audit_rules(harness, practice, project)
    level = copies[VISIT_LEVEL]
    unchecked = await harness.client.post(f"{rules_path(project)}/{level['id']}/exclude", headers=practice.admin)
    refused = await harness.client.delete(f"{rules_path(project)}/{level['id']}", headers=practice.admin)

    assert set(copies) == {rule["id"] for rule in shown["rules"]}
    assert {rule["status"] for rule in copies.values()} == {"approved"}
    assert unchecked.status_code == 200, unchecked.text
    assert refused.status_code == 409
    assert (await _audit_rules(harness, practice, project))[VISIT_LEVEL]["status"] == "excluded"


async def test_an_edited_list_changes_open_audits_and_restoring_it_brings_the_preset_back(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    shown = await _list(harness, practice)
    level = {"id": VISIT_LEVEL, "kind": "custom", "params": {"question": ROS_QUESTION, "codes": ["99213"]}}

    saved = await _save(harness, practice, _body(shown, codes=["99213", "g0439", "99213"], rules=[level]))

    assert saved.status_code == 200, saved.text
    assert (saved.json()["state"], saved.json()["revision"]) == ("edited", 1)
    assert [item["code"] for item in saved.json()["codes"]] == ["99213", "G0439"]
    [kept] = saved.json()["rules"]
    before = next(rule for rule in shown["rules"] if rule["id"] == VISIT_LEVEL)
    assert (kept["params"]["question"], kept["source"]) == (ROS_QUESTION, before["source"])
    assert {
        key: rule["params"]["question"] for key, rule in (await _audit_rules(harness, practice, project)).items()
    } == {VISIT_LEVEL: ROS_QUESTION}
    listed = (await harness.client.get(LISTS, headers=practice.admin)).json()
    assert [item["key"] for item in listed if item["edited"]] == [INTERNAL]

    restored = await _restore(harness, practice, saved.json())

    assert restored.status_code == 200, restored.text
    assert (restored.json()["state"], restored.json()["rules"]) == ("preset", shown["rules"])
    back = await _audit_rules(harness, practice, project)
    assert set(back) == {rule["id"] for rule in shown["rules"]}
    assert back[VISIT_LEVEL]["params"]["question"] == before["params"]["question"]
    async with SessionFactory() as db:
        kept_rows = await db.scalars(select(SpecialtyList.restored).order_by(SpecialtyList.revision))
        assert kept_rows.all() == [False, True]
    logged = [(entry["action"], entry["detail"]) for entry in await access_log(harness, practice.admin)]
    assert [entry for entry in logged if entry[0].startswith("specialty list ")] == [
        ("specialty list restored", INTERNAL),
        ("specialty list saved", INTERNAL),
    ]


async def test_one_providers_own_list_wins_over_the_practices(harness):
    practice = await practice_with_provider(harness)
    shared = await _save(harness, practice, _body(await _list(harness, practice), codes=["99213"], rules=[]))
    assert shared.status_code == 200, shared.text
    followed = await _list(harness, practice, provider_id=practice.provider_id)
    project = await project_id(harness, practice)
    rule = {"id": None, "kind": "custom", "params": {"question": ROS_QUESTION, "codes": []}, "source": REQUEST}

    own = await _save(harness, practice, _body(followed, codes=["99497"], rules=[rule]))

    assert (followed["state"], followed["revision"]) == ("practice", 0)
    assert own.status_code == 200, own.text
    [copy] = (await _audit_rules(harness, practice, project)).values()
    assert (copy["params"]["question"], copy["source"], copy["status"]) == (ROS_QUESTION, REQUEST, "approved")
    async with SessionFactory() as db:
        read = await review_rules(db, await db.get_one(PracticeRow, practice.id), practice.provider_id)
    assert read.listed_codes == frozenset({"99497"})
    assert [item["code"] for item in (await _list(harness, practice))["codes"]] == ["99213"]

    again = await _restore(harness, practice, own.json())

    assert (again.json()["state"], [item["code"] for item in again.json()["codes"]]) == ("practice", ["99213"])
    assert (await _audit_rules(harness, practice, project)) == {}


async def test_a_provider_given_another_specialty_takes_its_rules_into_open_audits(harness):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)

    await _give_specialty(harness, practice, "Cardiology")

    keys = set(await _audit_rules(harness, practice, project))
    assert keys == {rule["id"] for rule in (await _list(harness, practice, CARDIOLOGY))["rules"]}
    assert keys and all(key.startswith(CARDIOLOGY) for key in keys)
    async with SessionFactory() as db:
        statuses = await db.scalars(
            select(AuditProjectRule.status).where(AuditProjectRule.preset_rule.startswith(INTERNAL))
        )
        assert set(statuses.all()) == {"removed"}


async def test_a_list_refuses_a_stale_save_an_ended_code_an_unknown_rule_and_another_kind(harness):
    practice = await practice_with_provider(harness)
    shown = await _list(harness, practice)
    question = {"question": ROS_QUESTION, "codes": []}
    unknown = [{"id": "cardiology-visit-same-day", "kind": "custom", "params": question}]
    other_kind = [{"id": VISIT_LEVEL, "kind": "required_element_absent", "params": {"element": "signature"}}]

    refusals = [
        await _save(harness, practice, _body(shown, revision=3)),
        await _save(harness, practice, _body(shown, codes=["99201"])),
        await _save(harness, practice, _body(shown, rules=unknown)),
        await _save(harness, practice, _body(shown, rules=other_kind)),
        await _save(harness, practice, _body(shown), key="astrology"),
        await _save(harness, practice, _body(shown), key=CARDIOLOGY),
    ]

    assert [refused.status_code for refused in refusals] == [409, 422, 409, 422, 404, 409]
    assert refusals[1].json()["message"] == "not current codes: 99201"
    async with SessionFactory() as db:
        assert (await db.scalars(select(SpecialtyList))).all() == []


async def test_a_typed_rule_comes_back_as_a_question_to_save_and_never_as_a_practice_rule(harness, text_model):
    practice = await practice_with_provider(harness)
    text_model.answers.append(json.dumps({"rules": [asked(ROS_QUESTION, REQUEST)], "unmapped": []}))

    drafted = await harness.client.post(f"{LISTS}/draft", headers=practice.admin, json={"text": REQUEST})
    listed = await practice_drafted(harness, practice, text_model, REQUEST, rules=[asked(ROS_QUESTION, REQUEST)])

    assert drafted.status_code == 200, drafted.text
    [rule] = drafted.json()["rules"]
    assert (rule["kind"], rule["params"]["question"], rule["source"]) == ("custom", ROS_QUESTION, REQUEST)
    assert [item["params"]["question"] for item in listed["rules"]] == [ROS_QUESTION]


async def test_only_an_admin_opens_the_lists(harness):
    practice = await practice_with_member(harness, name="Casey Coder", email="casey@lakeside.example.com", role="coder")
    coder = await sign_in(harness.client, "casey@lakeside.example.com", secret_box=practice.secrets)

    assert (await harness.client.get(LISTS, headers=coder)).status_code == 403
    assert (await harness.client.get(f"{LISTS}/{INTERNAL}", headers=coder)).status_code == 403
