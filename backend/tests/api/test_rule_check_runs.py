from __future__ import annotations

import math
from datetime import timedelta

from sqlalchemy import select, update

from app.ai.errors import ModelRateLimited
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Analysis, utcnow
from app.models.rule_answers import AuditRuleCheck
from app.schedule import recover_stale_once
from app.services.expenditure import spend_since
from app.worker import READER, RateLimitPause, check_one, work_once
from tests.api.audit_helpers import file_for, project_id, upload_into
from tests.api.rule_answer_helpers import (
    CHECK_MICROUSD,
    EXAM_QUESTION,
    HELD_QUOTE,
    ROS_QUESTION,
    answered,
    check_reply,
    checking_deps,
    hit_pairs,
    project_checks,
    question_rule,
    read_into,
    stored_answers,
)
from tests.builders import BILLED, Practice, practice_with_provider


def _checks(project: str) -> str:
    return f"/api/audits/{project}/rules/checks"


async def _two_read_notes_then_a_question(harness, icd_catalog, text_model) -> tuple[Practice, str, list[str], str]:
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    notes = [
        (await read_into(harness, practice, icd_catalog, project, index, report=answered()))[0] for index in (1, 2)
    ]
    rule = await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    return practice, project, sorted(notes), rule


async def test_an_approved_question_checks_no_read_note_until_the_check_is_started(harness, icd_catalog, text_model):
    practice, project, notes, _ = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    deps = checking_deps(harness, icd_catalog)

    assert await check_one(deps, get_settings(), pause=RateLimitPause()) is False
    assert deps.client.calls == []
    assert await project_checks(project) == []
    progress = await harness.client.get(_checks(project), headers=practice.admin)
    assert progress.json() == {"done": 0, "total": 0}
    estimate = await harness.client.post(f"{_checks(project)}/estimate", headers=practice.admin)
    assert estimate.status_code == 200, estimate.text
    assert estimate.json()["notes"] == 2 and estimate.json()["cents"] >= 1
    assert [await stored_answers(note) for note in notes] == [[], []]


async def _started(harness, practice: Practice, project: str) -> None:
    for _ in range(2):
        started = await harness.client.post(_checks(project), headers=practice.admin)
        assert started.status_code == 200, started.text
        assert started.json() == {"done": 0, "total": 2}
    estimate = await harness.client.post(f"{_checks(project)}/estimate", headers=practice.admin)
    assert estimate.json() == {"notes": 0, "cents": 0}


async def test_a_started_check_asks_each_read_note_once_and_stores_answers_and_hits(harness, icd_catalog, text_model):
    practice, project, notes, rule = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await _started(harness, practice, project)
    deps = checking_deps(
        harness, icd_catalog, check_reply((rule, "flagged", HELD_QUOTE)), check_reply((rule, "met", "invented"))
    )

    assert await check_one(deps, get_settings(), pause=RateLimitPause()) is True
    middle = await harness.client.get(_checks(project), headers=practice.admin)
    assert middle.json() == {"done": 1, "total": 2}
    assert await check_one(deps, get_settings(), pause=RateLimitPause()) is True
    assert await check_one(deps, get_settings(), pause=RateLimitPause()) is False

    assert [call.requested_parts() for call in deps.client.calls] == [{"ruleChecks"}, {"ruleChecks"}]
    assert ROS_QUESTION in deps.client.calls[0].prompt and HELD_QUOTE in deps.client.calls[0].prompt
    answers = {note: await stored_answers(note) for note in notes}
    assert sorted(answers.values()) == [
        [(rule, "flagged", HELD_QUOTE, False, True)],
        [(rule, "met", None, False, True)],
    ]
    flagged = next(note for note, rows in answers.items() if rows[0][1] == "flagged")
    assert await hit_pairs(project) == {(rule, flagged)}
    done = await harness.client.get(_checks(project), headers=practice.admin)
    assert done.json() == {"done": 0, "total": 0}


async def test_every_rule_check_records_its_spend_and_counts_in_model_spend(harness, icd_catalog, text_model):
    practice, project, notes, rule = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    since = utcnow()
    await _started(harness, practice, project)
    deps = checking_deps(harness, icd_catalog, check_reply((rule, "met", "")), check_reply((rule, "met", "")))
    for _ in notes:
        assert await check_one(deps, get_settings(), pause=RateLimitPause()) is True

    checks = await project_checks(project)
    assert [(check.status, check.attempts, check.model) for check in checks] == [("answered", 1, "fake-gemini")] * 2
    assert [(check.input_tokens, check.output_tokens, check.cost_microusd) for check in checks] == [
        (100, 50, CHECK_MICROUSD)
    ] * 2
    assert all(check.prompt_version and len(check.prompt_sha256 or "") == 64 for check in checks)
    async with SessionFactory() as db:
        spent = await spend_since(db, since)
    assert (spent["analyses"], spent["notes"], spent["input_tokens"], spent["output_tokens"]) == (0, 2, 200, 100)
    assert spent["cost_usd"] == 2 * CHECK_MICROUSD / 1_000_000


async def test_a_read_waiting_in_the_queue_goes_before_any_rule_check(harness, icd_catalog, text_model):
    practice, project, notes, rule = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await harness.client.post(_checks(project), headers=practice.admin)
    uploaded = await upload_into(harness, practice, project, {file_for(3): BILLED})
    assert uploaded.status_code == 200, uploaded.text
    deps = checking_deps(harness, icd_catalog, check_reply((rule, "met", "")), check_reply((rule, "met", "")))

    assert await work_once(deps, get_settings(), RateLimitPause()) is True

    assert deps.client.calls == []
    assert {check.status for check in await project_checks(project)} == {"queued"}
    async with SessionFactory() as db:
        statuses = await db.scalars(select(Analysis.status))
        assert "queued" not in set(statuses.all())
    assert await work_once(deps, get_settings(), RateLimitPause()) is True
    assert len(deps.client.calls) == 1


async def test_a_check_that_meets_the_quota_waits_and_pauses_the_reads(harness, icd_catalog, text_model):
    practice, project, _, _ = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await harness.client.post(_checks(project), headers=practice.admin)
    deps = checking_deps(harness, icd_catalog, ModelRateLimited("quota", status=429))
    pause = RateLimitPause()

    assert await check_one(deps, get_settings(), pause=pause) is True

    assert pause.strikes == 1 and pause.remaining() > 0
    waiting = [check for check in await project_checks(project) if check.error]
    assert [(check.status, check.attempts, check.refusals) for check in waiting] == [("queued", 0, 1)]
    assert waiting[0].requested_at > utcnow()


async def test_a_check_refused_for_quota_keeps_its_attempts_and_fails_once_the_refusals_run_out(
    harness, icd_catalog, text_model
):
    practice, project, _, _ = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await harness.client.post(_checks(project), headers=practice.admin)
    refused = [ModelRateLimited("quota", status=429), ModelRateLimited("quota", status=429)]
    deps = checking_deps(harness, icd_catalog, *refused)
    settings = get_settings().model_copy(update={"ai_quota_refusals": 2})

    assert await check_one(deps, settings, pause=RateLimitPause()) is True
    [postponed] = [check for check in await project_checks(project) if check.error]
    assert (postponed.status, postponed.attempts, postponed.refusals) == ("queued", 0, 1)
    async with SessionFactory() as db:
        due = update(AuditRuleCheck).where(AuditRuleCheck.id == postponed.id)
        await db.execute(due.values(requested_at=utcnow() - timedelta(days=1)))
        await db.commit()

    assert await check_one(deps, settings, pause=RateLimitPause()) is True

    [ended] = [check for check in await project_checks(project) if check.id == postponed.id]
    assert (ended.status, ended.attempts, ended.refusals) == ("failed", 1, 1)
    assert len(deps.client.calls) == 2


async def test_the_estimate_follows_the_recorded_spend_of_answered_checks(harness, icd_catalog, text_model):
    practice, project, notes, rule = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await harness.client.post(_checks(project), headers=practice.admin)
    deps = checking_deps(harness, icd_catalog, check_reply((rule, "met", "")), check_reply((rule, "met", "")))
    for _ in notes:
        await check_one(deps, get_settings(), pause=RateLimitPause())
    await question_rule(harness, practice, project, text_model, EXAM_QUESTION)

    estimate = await harness.client.post(f"{_checks(project)}/estimate", headers=practice.admin)

    assert estimate.json() == {"notes": 2, "cents": math.ceil(2 * CHECK_MICROUSD * 100 / 1_000_000)}


async def test_a_closed_audit_starts_no_check_and_a_stale_check_is_queued_again(harness, icd_catalog, text_model):
    practice, project, _, _ = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await harness.client.post(_checks(project), headers=practice.admin)
    async with SessionFactory() as db:
        await db.execute(
            update(AuditRuleCheck)
            .where(AuditRuleCheck.project_id == project)
            .values(status="running", attempts=1, started_at=utcnow() - timedelta(days=1))
        )
        await db.commit()

    assert await recover_stale_once(get_settings()) == 2
    assert {check.status for check in await project_checks(project)} == {"queued"}
    closed = await harness.client.post(f"/api/audits/{project}/close", headers=practice.admin)
    assert closed.status_code == 200, closed.text
    refused = await harness.client.post(_checks(project), headers=practice.admin)
    assert refused.status_code == 409


async def test_a_reader_process_that_may_be_stopped_never_takes_a_rule_check(harness, icd_catalog, text_model):
    practice, project, _, rule = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await harness.client.post(_checks(project), headers=practice.admin)
    deps = checking_deps(harness, icd_catalog, check_reply((rule, "met", "")))
    reader = get_settings().model_copy(update={"worker_role": READER})

    assert await work_once(deps, reader, RateLimitPause()) is False

    assert deps.client.calls == []
    assert {check.status for check in await project_checks(project)} == {"queued"}
    assert await work_once(deps, get_settings(), RateLimitPause()) is True
    assert len(deps.client.calls) == 1
