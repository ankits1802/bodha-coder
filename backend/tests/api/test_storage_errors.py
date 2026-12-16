from __future__ import annotations

import io
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

from botocore.exceptions import ClientError, EndpointConnectionError
from sqlalchemy import select, update

from app.adapters.object_store import S3ObjectStore
from app.ai.contracts import ModelClient, ReviewInputs, ReviewOutcome
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.core.model_prices import ModelPrice, PriceBook
from app.models import Analysis, AnalysisFailure, Note, utcnow
from app.services.analysis import AnalysisDeps
from app.services.job_control import STORAGE_REASON, UNEXPECTED_REASON
from app.worker import process_one
from tests.builders import analysis_deps, marisol_report, practice_with_provider, upload_note
from tests.fakes import FakeModelClient

MODEL = "fake-gemini"
PRICES = PriceBook({MODEL: ModelPrice(input=Decimal("0.50"), output=Decimal("3.00"))})
ONE_READ = (100, 50, 200)
TWO_READS = (200, 100, 400)
ENDPOINT = "https://s3.us-east-1.amazonaws.com"
MISSING = f"{UNEXPECTED_REASON} (ClientError)."


def s3_error(code: str, status: int, operation: str) -> ClientError:
    return ClientError(
        {"Error": {"Code": code, "Message": code}, "ResponseMetadata": {"HTTPStatusCode": status}}, operation
    )


@dataclass
class FlakyS3:
    objects: dict[str, bytes]
    failing: dict[str, Exception] = field(default_factory=dict)

    def get_object(self, **params: Any) -> dict[str, Any]:
        self._answer("get_object")
        if params["Key"] not in self.objects:
            raise s3_error("NoSuchKey", 404, "GetObject")
        return {"Body": io.BytesIO(self.objects[params["Key"]])}

    def put_object(self, **params: Any) -> dict[str, Any]:
        self._answer("put_object")
        self.objects[params["Key"]] = params["Body"]
        return {}

    def _answer(self, operation: str) -> None:
        if operation in self.failing:
            raise self.failing[operation]


class PaidReviewer:
    async def __call__(self, client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
        reply = await client.generate("review", schema=None)
        return ReviewOutcome(report=marisol_report(), prompt_version="test", replies=(reply,))


def _deps(harness, icd_catalog, s3: FlakyS3) -> AnalysisDeps:
    store = S3ObjectStore(get_settings().model_copy(update={"s3_bucket": "bodha-test"}), client=s3)
    deps = analysis_deps(harness, icd_catalog, PaidReviewer(), prices=PRICES)
    return replace(deps, client=FakeModelClient(["{}", "{}"]), store=store)


async def _queued(harness) -> str:
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice)).status_code == 200
    async with SessionFactory() as db:
        return await db.scalar(select(Note.id))


async def _analysis(note_id: str) -> Analysis:
    async with SessionFactory() as db:
        return await db.scalar(select(Analysis).where(Analysis.note_id == note_id))


async def _due_now(note_id: str) -> None:
    async with SessionFactory() as db:
        await db.execute(update(Analysis).where(Analysis.note_id == note_id).values(requested_at=utcnow()))
        await db.commit()


async def _failures(analysis_id: str) -> list[tuple[str, bool]]:
    async with SessionFactory() as db:
        query = select(AnalysisFailure).where(AnalysisFailure.analysis_id == analysis_id)
        rows = await db.scalars(query.order_by(AnalysisFailure.created_at))
        return [(row.error, row.retried) for row in rows]


def _spend(analysis: Analysis) -> tuple[int | None, int | None, int | None]:
    return analysis.input_tokens, analysis.output_tokens, analysis.cost_microusd


async def test_a_read_whose_document_the_store_does_not_answer_for_is_tried_again_and_read_once_it_answers(
    harness, icd_catalog
):
    note_id = await _queued(harness)
    s3 = FlakyS3(harness.store.objects, {"get_object": EndpointConnectionError(endpoint_url=ENDPOINT)})
    deps = _deps(harness, icd_catalog, s3)

    assert await process_one(deps, get_settings()) is True

    first = await _analysis(note_id)
    assert (first.status, first.error) == ("queued", STORAGE_REASON)
    assert await _failures(first.id) == [(STORAGE_REASON, True)]

    s3.failing.clear()
    await _due_now(note_id)
    assert await process_one(deps, get_settings()) is True

    read = await _analysis(note_id)
    assert (read.status, _spend(read)) == ("succeeded", ONE_READ)


async def test_a_paid_read_whose_answer_the_store_does_not_take_is_tried_again_and_its_spend_is_counted_once(
    harness, icd_catalog
):
    note_id = await _queued(harness)
    s3 = FlakyS3(harness.store.objects, {"put_object": s3_error("SlowDown", 503, "PutObject")})
    deps = _deps(harness, icd_catalog, s3)

    assert await process_one(deps, get_settings()) is True

    first = await _analysis(note_id)
    assert (first.status, first.error, _spend(first)) == ("queued", STORAGE_REASON, ONE_READ)

    s3.failing.clear()
    await _due_now(note_id)
    assert await process_one(deps, get_settings()) is True

    read = await _analysis(note_id)
    assert (read.status, _spend(read)) == ("succeeded", TWO_READS)
    assert await _failures(read.id) == [(STORAGE_REASON, True)]


async def test_a_read_whose_document_is_missing_from_the_store_fails_for_good(harness, icd_catalog):
    note_id = await _queued(harness)

    assert await process_one(_deps(harness, icd_catalog, FlakyS3({})), get_settings()) is True

    failed = await _analysis(note_id)
    assert (failed.status, failed.error) == ("failed", MISSING)
    assert await _failures(failed.id) == [(MISSING, False)]
