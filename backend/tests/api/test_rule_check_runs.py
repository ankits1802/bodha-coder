from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select, update

from app.ai.contracts import ModelReply
from app.ai.errors import ModelRateLimited
from app.ai.rule_questions import UNREADABLE_ANSWER
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Analysis, utcnow
from app.models import Practice as PracticeRow
from app.models.rule_answers import AuditRuleCheck
from app.schedule import recover_stale_once
from app.services.claimed_jobs import JobClaim
from app.services.expenditure import spend_since
from app.services.rule_check_runs import claim_check, hand_back_check
from app.worker import READER, RateLimitPause, check_one, work_once
from tests.api.audit_helpers import file_for, project_id, upload_into
from tests.api.rule_answer_helpers import (
    CHECK_MICROUSD,
    EXAM_QUESTION,
    FAKE_MODEL,
    HELD_QUOTE,
    ROS_QUESTION,
    answered,
    check_reply,
    checking_deps,
    checks_path,
    estimate_checks,
    fake_prices,
    hit_pairs,
    project_checks,
    question_rule,
    read_into,
    start_checks_as_shown,
    stored_answers,
)
from tests.builders import BILLED, Practice, practice_with_provider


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
    progress = await harness.client.get(checks_path(project), headers=practice.admin)
    assert progress.json() == {"done": 0, "total": 0}
    estimate = await estimate_checks(harness, practice, project)
    assert estimate["notes"] == 2 and estimate["cents"] >= 1
    assert [await stored_answers(note) for note in notes] == [[], []]


async def _started(harness, practice: Practice, project: str, rule: str) -> None:
    shown = await estimate_checks(harness, practice, project)
    for _ in range(2):
        started = await harness.client.post(checks_path(project), headers=practice.admin, json=shown)
        assert started.status_code == 200, started.text
        assert started.json() == {"done": 0, "total": 2}
    assert await estimate_checks(harness, practice, project) == {"notes": 0, "cents": 0, "rule_ids": [rule]}


async def test_a_started_check_asks_each_read_note_once_and_stores_answers_and_hits(harness, icd_catalog, text_model):
    practice, project, notes, rule = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await _started(harness, practice, project, rule)
    deps = checking_deps(
        harness, icd_catalog, check_reply((rule, "flagged", HELD_QUOTE)), check_reply((rule, "met", "invented"))
    )

    assert await check_one(deps, get_settings(), pause=RateLimitPause()) is True
    middle = await harness.client.get(checks_path(project), headers=practice.admin)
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
    done = await harness.client.get(checks_path(project), headers=practice.admin)
    assert done.json() == {"done": 0, "total": 0}


async def test_every_rule_check_records_its_spend_and_counts_in_model_spend(harness, icd_catalog, text_model):
    practice, project, notes, rule = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    since = utcnow()
    await _started(harness, practice, project, rule)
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
    await start_checks_as_shown(harness, practice, project)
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
    await start_checks_as_shown(harness, practice, project)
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
    await start_checks_as_shown(harness, practice, project)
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


async def _checked_then_asked_again(harness, icd_catalog, text_model) -> tuple[Practice, str]:
    practice, project, notes, rule = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await start_checks_as_shown(harness, practice, project)
    deps = checking_deps(harness, icd_catalog, check_reply((rule, "met", "")), check_reply((rule, "met", "")))
    for _ in notes:
        await check_one(deps, get_settings(), pause=RateLimitPause())
    await question_rule(harness, practice, project, text_model, EXAM_QUESTION)
    return practice, project


async def test_checks_recorded_on_another_model_do_not_set_the_estimate_and_the_first_one_counts_thinking(
    harness, icd_catalog, text_model
):
    practice, project = await _checked_then_asked_again(harness, icd_catalog, text_model)

    estimate = await estimate_checks(harness, practice, project)

    assert (estimate["notes"], estimate["cents"]) == (2, 6)


async def test_the_estimate_prices_this_project_s_text_with_the_answer_tokens_recorded_on_the_same_model(
    harness, icd_catalog, text_model
):
    practice, project = await _checked_then_asked_again(harness, icd_catalog, text_model)
    async with SessionFactory() as db:
        await db.execute(update(AuditRuleCheck).values(model=get_settings().gemini_model, output_tokens=30_000))
        await db.commit()

    estimate = await estimate_checks(harness, practice, project)

    assert (estimate["notes"], estimate["cents"]) == (2, 37)


async def test_a_closed_audit_starts_no_check_and_a_stale_check_is_queued_again(harness, icd_catalog, text_model):
    practice, project, _, _ = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await start_checks_as_shown(harness, practice, project)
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
    refused = await start_checks_as_shown(harness, practice, project)
    assert (refused.status_code, refused.json()["error"]) == (409, "project_closed")


async def test_a_reader_process_that_may_be_stopped_never_takes_a_rule_check(harness, icd_catalog, text_model):
    practice, project, _, rule = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await start_checks_as_shown(harness, practice, project)
    deps = checking_deps(harness, icd_catalog, check_reply((rule, "met", "")))
    reader = get_settings().model_copy(update={"worker_role": READER})

    assert await work_once(deps, reader, RateLimitPause()) is False

    assert deps.client.calls == []
    assert {check.status for check in await project_checks(project)} == {"queued"}
    assert await work_once(deps, get_settings(), RateLimitPause()) is True
    assert len(deps.client.calls) == 1


async def test_a_check_handed_back_keeps_the_spend_of_its_calls_and_never_hands_back_a_later_claim(
    harness, icd_catalog, text_model
):
    practice, project, _, _ = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await start_checks_as_shown(harness, practice, project)
    async with SessionFactory() as db:
        claimed = await claim_check(db)
    spent = (ModelReply(text="{}", model=FAKE_MODEL, input_tokens=100, output_tokens=50),)
    earlier = claimed.started_at - timedelta(seconds=1)
    async with SessionFactory() as db:
        await hand_back_check(db, JobClaim(claimed.id, claimed.attempts, earlier), spent=spent, prices=fake_prices())
    [untouched] = [check for check in await project_checks(project) if check.id == claimed.id]
    assert (untouched.status, untouched.attempts, untouched.input_tokens) == ("running", 1, None)

    async with SessionFactory() as db:
        await hand_back_check(
            db, JobClaim(claimed.id, claimed.attempts, claimed.started_at), spent=spent, prices=fake_prices()
        )

    [handed] = [check for check in await project_checks(project) if check.id == claimed.id]
    assert (handed.status, handed.attempts, handed.started_at) == ("queued", 0, None)
    spend = (handed.input_tokens, handed.output_tokens, handed.cost_microusd, handed.model)
    assert spend == (100, 50, CHECK_MICROUSD, FAKE_MODEL)


async def test_a_check_whose_answer_cannot_be_read_twice_fails_for_good_with_both_calls_paid(
    harness, icd_catalog, text_model
):
    practice, project, _, _ = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await start_checks_as_shown(harness, practice, project)
    deps = checking_deps(harness, icd_catalog, "not json", "not json")

    assert await check_one(deps, get_settings(), pause=RateLimitPause()) is True

    [ended] = [check for check in await project_checks(project) if check.attempts]
    assert (ended.status, ended.attempts, ended.error) == ("failed", 1, UNREADABLE_ANSWER)
    assert (ended.input_tokens, ended.output_tokens, ended.cost_microusd) == (200, 100, 2 * CHECK_MICROUSD)
    assert len(deps.client.calls) == 2


async def _checks_started(harness, icd_catalog, text_model, practice: Practice) -> str:
    project = await project_id(harness, practice)
    for index in (1, 2):
        await read_into(harness, practice, icd_catalog, project, index, report=answered())
    rule = await question_rule(harness, practice, project, text_model, ROS_QUESTION)
    await _started(harness, practice, project, rule)
    return project


async def test_a_practice_that_starts_checks_later_is_served_before_the_first_practice_s_queue_is_done(
    harness, icd_catalog, text_model
):
    lakeside = await practice_with_provider(harness)
    first = await _checks_started(harness, icd_catalog, text_model, lakeside)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    second = await _checks_started(harness, icd_catalog, text_model, hillside)

    async with SessionFactory() as db:
        running = await claim_check(db)
    async with SessionFactory() as db:
        following = await claim_check(db)

    assert running is not None and following is not None
    assert (running.project_id, following.project_id) == (first, second)


async def test_a_closed_practice_s_queued_checks_never_reach_the_model(harness, icd_catalog, text_model):
    practice, project, _, rule = await _two_read_notes_then_a_question(harness, icd_catalog, text_model)
    await _started(harness, practice, project, rule)
    async with SessionFactory() as db:
        closed = {"status": "closed", "closed_at": utcnow()}
        await db.execute(update(PracticeRow).where(PracticeRow.id == practice.id).values(**closed))
        await db.commit()
    deps = checking_deps(harness, icd_catalog, check_reply((rule, "met", "")), check_reply((rule, "met", "")))

    assert await check_one(deps, get_settings(), pause=RateLimitPause()) is False
    assert deps.client.calls == []
    assert [check.status for check in await project_checks(project)] == ["queued", "queued"]
