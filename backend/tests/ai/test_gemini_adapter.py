from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import ValidationError

from app.adapters import gemini_failures
from app.adapters.gemini import INLINE_PDF_LIMIT_BYTES, GeminiClient
from app.adapters.gemini_generation import CallLimits
from app.ai.errors import (
    ModelNotConfigured,
    ModelRateLimited,
    ModelRefused,
    ModelRequestRejected,
    ModelTooLong,
    ModelUnavailable,
)
from app.core.config import Settings

SCHEMA = {"type": "object", "properties": {"code": {"type": "string"}}}
UPLOADED_NAME = "files/scan-1"
UPLOADED_URI = "https://generativelanguage.googleapis.com/v1beta/files/scan-1"
HANG = "hang"
GEMINI_LOGGER = "app.adapters.gemini"
SCHEMA_REFUSAL = 'response_schema.properties["decision"].enum[0]: cannot be empty'


def settings(*, api_key: str | None = "test-key", timeout_seconds: float = 5) -> Settings:
    return Settings.model_construct(
        gemini_api_key=api_key, gemini_model="gemini-test", gemini_timeout_seconds=timeout_seconds
    )


def answer(text: str, *, finish: types.FinishReason = types.FinishReason.STOP) -> types.GenerateContentResponse:
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(content=types.Content(role="model", parts=[types.Part(text=text)]), finish_reason=finish)
        ],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=1200, candidates_token_count=300, thoughts_token_count=40
        ),
        model_version="gemini-test-001",
    )


def client_error(code: int) -> genai_errors.ClientError:
    return genai_errors.ClientError(code, {"error": {"code": code, "message": "rejected", "status": "REJECTED"}})


def server_error(code: int) -> genai_errors.ServerError:
    return genai_errors.ServerError(code, {"error": {"code": code, "message": "unavailable", "status": "UNAVAILABLE"}})


@dataclass
class FakeModels:
    outcomes: list[Any]
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
        self.calls.append({"model": model, "contents": contents, "config": config})
        outcome = self.outcomes.pop(0)
        if outcome == HANG:
            await asyncio.sleep(10)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


@dataclass
class FakeFiles:
    uploads: int = 0
    deleted: list[str] = field(default_factory=list)

    async def upload(self, *, file: Any, config: Any) -> types.File:
        self.uploads += 1
        return types.File(name=UPLOADED_NAME, uri=UPLOADED_URI, mime_type=config.mime_type, state="ACTIVE")

    async def delete(self, *, name: str) -> None:
        self.deleted.append(name)


def gemini(*outcomes: Any, timeout_seconds: float = 5) -> tuple[GeminiClient, FakeModels, FakeFiles]:
    models, files = FakeModels(list(outcomes)), FakeFiles()
    fake = SimpleNamespace(aio=SimpleNamespace(models=models, files=files))
    client = GeminiClient(settings(timeout_seconds=timeout_seconds), client=fake, retry_delay_seconds=0)
    return client, models, files


async def test_a_reply_carries_the_text_model_and_usage() -> None:
    client, models, _ = gemini(answer('{"code": "99214"}'))

    reply = await client.generate("review", schema=SCHEMA, system="json only")

    assert (reply.text, reply.model) == ('{"code": "99214"}', "gemini-test-001")
    assert (reply.input_tokens, reply.output_tokens) == (1200, 340)
    config = models.calls[0]["config"]
    assert config.response_mime_type == "application/json"
    assert config.response_schema == SCHEMA
    assert config.system_instruction == "json only"
    assert models.calls[0]["model"] == "gemini-test"


async def test_a_transient_server_error_is_retried() -> None:
    client, models, _ = gemini(server_error(503), answer("{}"))

    reply = await client.generate("review", schema=SCHEMA)

    assert reply.text == "{}"
    assert len(models.calls) == 2


async def test_rate_limits_that_persist_surface_as_a_retryable_rate_limit() -> None:
    client, models, _ = gemini(client_error(429), client_error(429), client_error(429))

    with pytest.raises(ModelRateLimited) as raised:
        await client.generate("review", schema=SCHEMA)
    assert isinstance(raised.value, ModelUnavailable)
    assert raised.value.status == 429
    assert len(models.calls) == 3


@pytest.mark.parametrize(("jitter", "waits"), [(0.0, [0.5, 1.0]), (1.0, [1.0, 2.0])])
async def test_a_rate_limit_is_tried_again_after_waits_that_double_with_jitter(monkeypatch, jitter, waits) -> None:
    slept: list[float] = []

    async def no_wait(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(gemini_failures.asyncio, "sleep", no_wait)
    monkeypatch.setattr(gemini_failures.random, "random", lambda: jitter)
    models, files = FakeModels([client_error(429), client_error(429), answer("{}")]), FakeFiles()
    fake = SimpleNamespace(aio=SimpleNamespace(models=models, files=files))
    client = GeminiClient(settings(), client=fake, retry_delay_seconds=1.0)

    assert (await client.generate("review", schema=SCHEMA)).text == "{}"
    assert slept == waits


@pytest.mark.parametrize("code", [429, 403, 400])
async def test_a_quota_answer_is_a_rate_limit_whatever_its_status_code(code) -> None:
    exhausted = genai_errors.ClientError(
        code, {"error": {"code": code, "message": "Quota exceeded.", "status": "RESOURCE_EXHAUSTED"}}
    )
    client, models, _ = gemini(exhausted, exhausted, exhausted)

    with pytest.raises(ModelRateLimited):
        await client.generate("review", schema=SCHEMA)
    assert len(models.calls) == 3


async def test_a_rejected_schema_gets_one_unconstrained_retry() -> None:
    client, models, _ = gemini(invalid_argument(f"* {SCHEMA_REFUSAL}"), answer("{}"))

    await client.generate("review", schema=SCHEMA)

    assert len(models.calls) == 2
    assert models.calls[0]["config"].response_schema == SCHEMA
    assert models.calls[1]["config"].response_schema is None
    assert models.calls[1]["config"].response_mime_type == "application/json"


async def test_a_400_that_does_not_name_the_schema_is_never_sent_again_without_it() -> None:
    client, models, _ = gemini(invalid_argument("Request contains an invalid argument."), answer("{}"))

    with pytest.raises(ModelRequestRejected, match=r"HTTP 400"):
        await client.generate("review", schema=SCHEMA)
    assert len(models.calls) == 1


async def test_a_server_error_after_its_retries_keeps_the_schema_and_surfaces_as_unavailable() -> None:
    client, models, _ = gemini(server_error(500), server_error(500), server_error(500), answer("{}"))

    with pytest.raises(ModelUnavailable) as raised:
        await client.generate("review", schema=SCHEMA)
    assert raised.value.status == 500
    assert len(models.calls) == 3
    assert all(call["config"].response_schema == SCHEMA for call in models.calls)


def sdk_refusal() -> ValidationError:
    try:
        types.Schema.model_validate(
            {"type": "OBJECT", "properties": {"decision": {"type": "STRING", "enum": [{"said": "Marisol Reyes"}]}}}
        )
    except ValidationError as error:
        return error
    raise AssertionError("the SDK accepted an enum value that is not a string")


async def test_a_request_the_sdk_refuses_before_sending_is_a_loud_error_and_never_sent_without_the_schema(
    caplog,
) -> None:
    client, models, _ = gemini(sdk_refusal(), answer("{}"))
    caplog.set_level(logging.WARNING, logger=GEMINI_LOGGER)

    with pytest.raises(ModelRequestRejected) as raised:
        await client.generate("Marisol Reyes, seen for hypertension", schema=SCHEMA)

    assert str(raised.value) == "Gemini generate_content was refused before it was sent (ValidationError)."
    assert (raised.value.__cause__, raised.value.__suppress_context__) == (None, True)
    assert len(models.calls) == 1
    logged = [(record.levelname, record.getMessage()) for record in caplog.records if record.name == GEMINI_LOGGER]
    assert logged == [
        (
            "ERROR",
            "Gemini generate_content was refused by the SDK before it was sent "
            "(ValidationError of Schema: properties.decision.enum.0 (string_type))",
        )
    ]
    assert not any("Marisol" in record.getMessage() for record in caplog.records)


def invalid_argument(message: str) -> genai_errors.ClientError:
    return genai_errors.ClientError(400, {"error": {"code": 400, "message": message, "status": "INVALID_ARGUMENT"}})


async def test_input_over_the_token_limit_is_too_long_with_its_count_and_is_not_sent_again() -> None:
    message = "The input token count (1234567) exceeds the maximum number of tokens allowed (1048576)."
    client, models, _ = gemini(invalid_argument(message), answer("{}"))

    with pytest.raises(ModelTooLong) as raised:
        await client.generate("review", schema=SCHEMA)

    assert str(raised.value) == "Too long to read: 1,234,567 tokens, limit 1,048,576"
    assert isinstance(raised.value, ModelRequestRejected)
    assert len(models.calls) == 1


async def test_an_over_limit_answer_without_counts_is_still_too_long() -> None:
    client, _, _ = gemini(invalid_argument("Request exceeds the maximum number of tokens for this model."))

    with pytest.raises(ModelTooLong, match=r"^Too long to read: more than the model takes in one reading$"):
        await client.generate("review", schema=SCHEMA)


async def test_an_answer_cut_at_the_output_limit_is_too_long() -> None:
    client, _, _ = gemini(answer('{"code": "992', finish=types.FinishReason.MAX_TOKENS))

    with pytest.raises(ModelTooLong, match=r"^Too long to read: the answer reached the model's output limit$"):
        await client.generate("review", schema=SCHEMA)


async def test_an_authentication_failure_is_not_retried() -> None:
    client, models, _ = gemini(client_error(401))

    with pytest.raises(ModelRequestRejected):
        await client.generate("review", schema=SCHEMA)
    assert len(models.calls) == 1


async def test_a_safety_stop_is_a_refusal() -> None:
    client, _, _ = gemini(answer("", finish=types.FinishReason.SAFETY))

    with pytest.raises(ModelRefused):
        await client.generate("review", schema=SCHEMA)


async def test_e_a_small_pdf_is_sent_inline_before_the_prompt() -> None:
    pdf = b"%PDF-1.4 small scan"
    client, models, files = gemini(answer("{}"))

    await client.generate("review", schema=SCHEMA, pdf=pdf)

    document, prompt = models.calls[0]["contents"]
    assert (document.inline_data.data, document.inline_data.mime_type) == (pdf, "application/pdf")
    assert prompt == "review"
    assert files.uploads == 0


async def test_e_a_large_pdf_goes_through_the_files_api_and_is_deleted() -> None:
    pdf = b"%PDF" + b"0" * INLINE_PDF_LIMIT_BYTES
    client, models, files = gemini(answer("{}"))

    await client.generate("review", schema=SCHEMA, pdf=pdf)

    document = models.calls[0]["contents"][0]
    assert (document.file_data.file_uri, document.file_data.mime_type) == (UPLOADED_URI, "application/pdf")
    assert files.uploads == 1
    assert files.deleted == [UPLOADED_NAME]


async def test_e_an_upload_is_deleted_even_when_the_call_fails() -> None:
    pdf = b"%PDF" + b"0" * INLINE_PDF_LIMIT_BYTES
    client, _, files = gemini(client_error(403))

    with pytest.raises(ModelRequestRejected):
        await client.generate("review", schema=SCHEMA, pdf=pdf)
    assert files.deleted == [UPLOADED_NAME]


def test_a_missing_api_key_is_a_configuration_error() -> None:
    with pytest.raises(ModelNotConfigured):
        GeminiClient(settings(api_key=None))


async def test_spent_credits_are_named_and_not_retried() -> None:
    client, models, _ = gemini(client_error(402))

    with pytest.raises(ModelRequestRejected, match="no credits left"):
        await client.generate("review", schema=SCHEMA)
    assert len(models.calls) == 1


async def test_an_image_check_sends_the_picture_before_the_prompt_and_reads_the_reply() -> None:
    client, models, _ = gemini(answer('{"is_signature": true}'))

    reply = await client.inspect_image("is this a signature", schema=SCHEMA, image=b"\x89PNG", mime_type="image/png")

    assert (reply.text, reply.model) == ('{"is_signature": true}', "gemini-test-001")
    contents = models.calls[0]["contents"]
    assert contents[1] == "is this a signature"
    assert models.calls[0]["config"].response_schema == SCHEMA


async def test_every_call_runs_at_temperature_zero_with_a_fixed_seed_thinking_budget_and_output_cap() -> None:
    refused = invalid_argument(f"* {SCHEMA_REFUSAL}")
    client, models, _ = gemini(answer('{"code": "99214"}'), refused, answer('{"code": "99214"}'))

    reply = await client.generate("review", schema=SCHEMA)
    fallback = await client.generate("review", schema=SCHEMA)

    for call in models.calls:
        config = call["config"]
        assert (config.temperature, config.seed, config.max_output_tokens) == (0.0, 20261213, 65_536)
        assert config.thinking_config.thinking_budget == 8_192
    assert (reply.temperature, reply.seed, reply.thinking_budget, reply.max_output_tokens) == (
        0.0,
        20261213,
        8_192,
        65_536,
    )
    assert (reply.schema_applied, fallback.schema_applied) == (True, False)


async def test_an_answer_cut_at_the_output_limit_carries_the_tokens_it_spent() -> None:
    client, _, _ = gemini(answer('{"code": "992', finish=types.FinishReason.MAX_TOKENS))

    with pytest.raises(ModelTooLong) as raised:
        await client.generate("review", schema=SCHEMA)

    [spent] = raised.value.spent
    assert (spent.model, spent.input_tokens, spent.output_tokens, spent.text) == ("gemini-test-001", 1200, 340, "")


def limited(*outcomes: Any, timeout_seconds: float = 5) -> tuple[GeminiClient, FakeModels]:
    models = FakeModels(list(outcomes))
    fake = SimpleNamespace(aio=SimpleNamespace(models=models, files=FakeFiles()))
    limits = CallLimits(timeout_seconds=timeout_seconds, thinking_budget=512)
    return GeminiClient(settings(), client=fake, retry_delay_seconds=0, limits=limits), models


@pytest.mark.parametrize(
    ("failure", "raised"),
    [(client_error(400), ModelRequestRejected), (server_error(500), ModelUnavailable), (HANG, ModelUnavailable)],
)
async def test_a_call_inside_a_request_is_made_once_and_never_again_without_its_answer_format(failure, raised) -> None:
    client, models = limited(failure, answer("{}"), timeout_seconds=0.05)

    with pytest.raises(raised):
        await client.generate("draft", schema=SCHEMA)
    assert len(models.calls) == 1


async def test_a_call_inside_a_request_thinks_on_its_own_budget_and_records_it() -> None:
    client, models = limited(answer('{"code": "99214"}'))

    reply = await client.generate("draft", schema=SCHEMA)

    assert models.calls[0]["config"].thinking_config.thinking_budget == 512
    assert (reply.thinking_budget, reply.schema_applied) == (512, True)
