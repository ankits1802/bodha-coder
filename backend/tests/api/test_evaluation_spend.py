from __future__ import annotations

from dataclasses import replace

from app.ai.contracts import ModelClient, ReviewInputs, ReviewOutcome
from app.ai.errors import ModelUnavailable
from app.ai.review import PROMPT_VERSION
from app.core.db import SessionFactory
from app.services.evaluation_runs import run_evaluation
from tests.api.rule_answer_helpers import fake_prices
from tests.api.test_evaluation_runs import evaluation_case
from tests.builders import analysis_deps, marisol_report
from tests.fakes import FakeModelClient


class ReadsThroughTheClient:
    def __init__(self, failing_read: int) -> None:
        self.reads, self.failing_read = 0, failing_read

    async def __call__(self, client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
        self.reads += 1
        reply = await client.generate("evaluation read", schema={"type": "object"})
        if self.reads == self.failing_read:
            raise ModelUnavailable("model down")
        return ReviewOutcome(marisol_report(), PROMPT_VERSION, (reply,))


async def test_an_evaluation_case_records_what_every_read_cost_even_when_its_second_read_fails(harness, icd_catalog):
    practice, _ = await evaluation_case(harness, icd_catalog)
    run_id = (await harness.client.post("/api/quality/evaluations", headers=practice.admin)).json()["id"]
    deps = replace(
        analysis_deps(harness, icd_catalog, ReadsThroughTheClient(failing_read=2), prices=fake_prices()),
        client=FakeModelClient(["{}", "{}"]),
    )

    async with SessionFactory() as db:
        assert await run_evaluation(db, run_id, deps) is True

    detail = (await harness.client.get(f"/api/quality/evaluations/{run_id}", headers=practice.admin)).json()
    [case] = detail["results"]
    assert (case["error"], case["model"], case["input_tokens"], case["output_tokens"]) == (
        "model down",
        "fake-gemini",
        200,
        100,
    )
    assert case["cost_microusd"] == 2 * (100 * 1000 + 50 * 2000)
