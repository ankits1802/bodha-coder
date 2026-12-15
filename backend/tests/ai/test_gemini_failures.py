from __future__ import annotations

import logging

import httpx
import pytest
from google.genai import errors as genai_errors

from app.adapters import gemini_failures
from app.adapters.gemini_failures import is_rate_limited, is_transient_error
from app.ai.errors import ModelUnavailable
from app.core.config import Settings
from tests.ai.test_gemini_adapter import HANG, SCHEMA, answer, client_error, gemini, invalid_argument, server_error

GEMINI_LOGGER = "app.adapters.gemini"


async def test_a_call_that_times_out_is_tried_once_more_then_surfaces_as_model_unavailable() -> None:
    client, models, _ = gemini(HANG, HANG, answer("{}"), timeout_seconds=0.01)

    with pytest.raises(ModelUnavailable) as raised:
        await client.generate("review", schema=SCHEMA)
    assert str(raised.value) == "Gemini generate_content failed after retries (TimeoutError)."
    assert len(models.calls) == 2


async def test_a_timeout_leaves_the_other_transient_errors_their_retry() -> None:
    client, models, _ = gemini(HANG, server_error(503), answer("{}"), timeout_seconds=0.01)

    reply = await client.generate("review", schema=SCHEMA)

    assert reply.text == "{}"
    assert len(models.calls) == 3


async def test_two_transient_server_errors_are_both_retried() -> None:
    client, models, _ = gemini(server_error(503), server_error(502), answer("{}"))

    reply = await client.generate("review", schema=SCHEMA)

    assert reply.text == "{}"
    assert len(models.calls) == 3


def test_one_read_has_room_for_its_bundled_call_and_top_up_each_timing_out_twice() -> None:
    fields = Settings.model_fields
    call_limit, read_limit = fields["gemini_timeout_seconds"].default, fields["ai_job_timeout_seconds"].default
    tries_per_timed_out_call = 1 + gemini_failures.TIMEOUT_RETRIES
    longest_backoff = 1

    assert (call_limit, read_limit, tries_per_timed_out_call) == (180, 1200, 2)
    assert 2 * (tries_per_timed_out_call * call_limit + longest_backoff) == 722 <= read_limit


async def test_a_rejected_schema_logs_geminis_status_and_message_and_never_the_prompt(caplog) -> None:
    refusal = 'response_schema.properties["decision"].enum[0]: cannot be empty'
    client, _, _ = gemini(invalid_argument(f"* {refusal}\n"), answer("{}"))
    caplog.set_level(logging.WARNING, logger=GEMINI_LOGGER)

    await client.generate("Marisol Reyes, seen for hypertension", schema=SCHEMA)

    warnings = [record.getMessage() for record in caplog.records if record.name == GEMINI_LOGGER]
    assert warnings == [
        f"Gemini schema-constrained call failed (HTTP 400 INVALID_ARGUMENT: * {refusal}); "
        "retrying once without the schema"
    ]
    assert not any("Marisol" in record.getMessage() for record in caplog.records)


async def test_a_long_refusal_message_is_logged_up_to_a_thousand_characters(caplog) -> None:
    client, _, _ = gemini(invalid_argument("schema: " + "x" * 1500), answer("{}"))
    caplog.set_level(logging.WARNING, logger=GEMINI_LOGGER)

    await client.generate("review", schema=SCHEMA)

    [warning] = [record.getMessage() for record in caplog.records if record.name == GEMINI_LOGGER]
    assert f"INVALID_ARGUMENT: schema: {'x' * 992});" in warning
    assert "x" * 993 not in warning


def test_the_fallback_warning_starts_with_the_words_the_alarm_counts() -> None:
    assert gemini_failures.SCHEMA_FALLBACK_WARNING == "Gemini schema-constrained call failed"


@pytest.mark.parametrize(
    ("error", "transient"),
    [
        (TimeoutError(), True),
        (ConnectionError(), True),
        (httpx.ConnectError("refused"), True),
        (server_error(500), True),
        (client_error(429), True),
        (client_error(400), False),
        (client_error(401), False),
        (ValueError("bad schema"), False),
        (RuntimeError("bug"), False),
    ],
)
def test_transient_errors_are_told_apart(error: BaseException, transient: bool) -> None:
    assert is_transient_error(error) is transient


class ResourceExhausted(Exception):
    pass


@pytest.mark.parametrize(
    ("error", "limited"),
    [
        (client_error(429), True),
        (ResourceExhausted("quota"), True),
        (RuntimeError("wrapped"), False),
        (server_error(503), False),
        (client_error(400), False),
    ],
)
def test_rate_limits_are_told_apart_from_other_failures(error: BaseException, limited: bool) -> None:
    assert is_rate_limited(error) is limited


def test_a_rate_limit_inside_another_error_is_still_a_rate_limit() -> None:
    try:
        try:
            raise client_error(429)
        except genai_errors.ClientError as inner:
            raise RuntimeError("the SDK wrapped it") from inner
    except RuntimeError as outer:
        assert is_rate_limited(outer) is True
