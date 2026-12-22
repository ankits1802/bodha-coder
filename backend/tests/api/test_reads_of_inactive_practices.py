from __future__ import annotations

import pytest
from sqlalchemy import select, update

from app import worker
from app.ai.contracts import ModelReply
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.models import Analysis, Practice, utcnow
from app.services.analysis import claim_next
from app.services.job_control import queue_counts
from tests.api.rule_answer_helpers import FAKE_MODEL, fake_prices
from tests.builders import analysis_deps, marisol_report, practice_with_provider, sign_in, upload_note
from tests.fakes import ScriptedReviewer


async def _set_status(practice_id: str, status: str) -> None:
    async with SessionFactory() as db:
        await db.execute(
            update(Practice)
            .where(Practice.id == practice_id)
            .values(status=status, closed_at=utcnow() if status == "closed" else None)
        )
        await db.commit()


@pytest.mark.parametrize("status", ["blocked", "ended", "closed"])
async def test_a_queued_read_waits_while_its_practice_is_not_active_and_never_holds_up_another(harness, status):
    stopped = await practice_with_provider(harness)
    assert (await upload_note(harness, stopped)).status_code == 200
    harbor = await practice_with_provider(harness, name="Harbor", admin_email="admin@harbor.example.com")
    assert (await upload_note(harness, harbor)).status_code == 200
    await _set_status(stopped.id, status)

    async with SessionFactory() as db:
        assert await queue_counts(db) == (1, 0)
        assert await claim_next(db) is not None
        assert await claim_next(db) is None
        assert await queue_counts(db) == (0, 1)

    if status != "closed":
        await _set_status(stopped.id, "active")
        async with SessionFactory() as db:
            assert await claim_next(db) is not None


class ReviewerDuring(ScriptedReviewer):
    def __init__(self, meanwhile) -> None:
        reply = ModelReply(text="{}", model=FAKE_MODEL, input_tokens=100, output_tokens=50)
        super().__init__(marisol_report(), replies=(reply,))
        self.meanwhile = meanwhile

    async def __call__(self, client, inputs):
        outcome = await super().__call__(client, inputs)
        await self.meanwhile()
        return outcome


async def test_a_read_running_when_its_practice_closes_is_not_kept_but_its_spend_is(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice)).status_code == 200
    hq = await sign_in(harness.client, "hq-admin@lakeside.example.com", secret_box=practice.secrets)
    path = f"/api/hq/practices/{practice.id}"

    async def close() -> None:
        assert (await harness.client.patch(path, headers=hq, json={"status": "ended"})).status_code == 204
        closed = await harness.client.post(f"{path}/close", headers=hq, json={"confirm_name": "Lakeside"})
        assert closed.status_code == 204, closed.text

    deps = analysis_deps(harness, icd_catalog, ReviewerDuring(close), prices=fake_prices())
    assert await worker.process_one(deps, get_settings()) is True

    async with SessionFactory() as db:
        analysis = await db.scalar(select(Analysis))
    assert (analysis.status, analysis.report) == ("superseded", None)
    assert (analysis.input_tokens, analysis.output_tokens) == (100, 50)
    assert analysis.cost_microusd == 100 * 1000 + 50 * 2000
