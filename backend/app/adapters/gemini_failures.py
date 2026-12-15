from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable
from http import HTTPStatus

from google.genai import errors as genai_errors
from pydantic import ValidationError

__all__ = [
    "REFUSAL_TEXT_CHARS",
    "SCHEMA_FALLBACK_WARNING",
    "SERVER_ERROR",
    "TIMEOUT_RETRIES",
    "TOO_MANY_REQUESTS",
    "blames_schema",
    "http_status",
    "is_rate_limited",
    "is_timeout",
    "is_transient_error",
    "refusal_text",
    "retry_operation",
]

logger = logging.getLogger(__name__)

TIMEOUT_RETRIES = 1
REFUSAL_TEXT_CHARS = 1000
SERVER_ERROR = 500
TOO_MANY_REQUESTS = 429
QUOTA_STATUS = "RESOURCE_EXHAUSTED"
SCHEMA_WORD = "schema"
SCHEMA_FALLBACK_WARNING = "Gemini schema-constrained call failed"

_RETRYABLE_STATUS = frozenset({408, 409, 425, TOO_MANY_REQUESTS})
_RATE_LIMIT_NAMES = frozenset({"RateLimitError", "TooManyRequests", "ResourceExhausted"})
_RETRYABLE_NAMES = frozenset(
    {
        "APIConnectionError",
        "APITimeoutError",
        "RateLimitError",
        "InternalServerError",
        "OverloadedError",
        "ServiceUnavailable",
        "ServerError",
        "TooManyRequests",
        "ResourceExhausted",
        "DeadlineExceeded",
        "Unavailable",
        "TransportError",
    }
)
_TERMINAL_NAMES = frozenset(
    {
        "ValidationError",
        "BadRequestError",
        "AuthenticationError",
        "PermissionDeniedError",
        "NotFoundError",
        "UnprocessableEntityError",
        "InvalidArgument",
        "PermissionDenied",
        "NotFound",
        "Unauthenticated",
    }
)
_NOTHING_SEEN: frozenset[int] = frozenset()


async def retry_operation[T](
    operation: Callable[[], Awaitable[T]],
    *,
    name: str,
    max_retries: int,
    delay: float,
    should_retry: Callable[[BaseException], bool] | None = None,
) -> T:
    retryable = should_retry or is_transient_error
    attempt = timeouts = 0
    while True:
        try:
            return await operation()
        except Exception as error:
            timeouts += is_timeout(error)
            if attempt >= max_retries or timeouts > TIMEOUT_RETRIES or not retryable(error):
                raise
            logger.warning(
                "model call %s attempt %d of %d failed (%s); retrying",
                name,
                attempt + 1,
                max_retries + 1,
                type(error).__name__,
            )
        await asyncio.sleep(_backoff_delay(delay, attempt))
        attempt += 1


def is_timeout(error: BaseException) -> bool:
    return isinstance(error, TimeoutError)


def is_transient_error(error: BaseException) -> bool:
    return is_rate_limited(error) or _classify(error, _NOTHING_SEEN) is True


def is_rate_limited(error: BaseException) -> bool:
    return _rate_limited(error, _NOTHING_SEEN)


def http_status(error: BaseException) -> int | None:
    for holder in (error, getattr(error, "response", None)):
        if holder is None:
            continue
        for attribute in ("status_code", "status", "code"):
            value = getattr(holder, attribute, None)
            if isinstance(value, int) and 100 <= value < 600:
                return value
    return None


def refusal_text(error: BaseException) -> str:
    cause = error.__cause__ or error
    if isinstance(cause, genai_errors.APIError):
        message = " ".join(str(cause.message or "").split())[:REFUSAL_TEXT_CHARS]
        return f"HTTP {cause.code} {cause.status}: {message}"
    if isinstance(cause, ValidationError):
        return f"{type(cause).__name__} of {cause.title}: {_invalid_fields(cause)}"[:REFUSAL_TEXT_CHARS]
    return f"{type(cause).__name__}, HTTP {http_status(error)}"


def blames_schema(error: BaseException) -> bool:
    cause = error.__cause__
    if not isinstance(cause, genai_errors.APIError) or cause.code != HTTPStatus.BAD_REQUEST:
        return False
    return SCHEMA_WORD in str(cause.message or "").lower()


def _invalid_fields(error: ValidationError) -> str:
    found = error.errors(include_url=False, include_context=False, include_input=False)
    return "; ".join(f"{'.'.join(str(part) for part in item['loc'])} ({item['type']})" for item in found)


def _rate_limited(error: BaseException, seen: frozenset[int]) -> bool:
    if id(error) in seen:
        return False
    if http_status(error) == TOO_MANY_REQUESTS or getattr(error, "status", None) == QUOTA_STATUS:
        return True
    if {kind.__name__ for kind in type(error).__mro__} & _RATE_LIMIT_NAMES:
        return True
    seen = seen | {id(error)}
    return any(_rate_limited(nested, seen) for nested in (error.__cause__, error.__context__) if nested is not None)


def _classify(error: BaseException, seen: frozenset[int]) -> bool | None:
    if id(error) in seen:
        return None
    seen = seen | {id(error)}
    declared = getattr(error, "retryable", None)
    if isinstance(declared, bool):
        return declared
    status = http_status(error)
    if status is not None:
        return status in _RETRYABLE_STATUS or status >= SERVER_ERROR
    names = {kind.__name__ for kind in type(error).__mro__}
    if names & _TERMINAL_NAMES:
        return False
    if names & _RETRYABLE_NAMES or isinstance(error, (TimeoutError, ConnectionError)):
        return True
    for nested in (error.__cause__, error.__context__):
        verdict = None if nested is None else _classify(nested, seen)
        if verdict is not None:
            return verdict
    return False if isinstance(error, ValueError) else None


def _backoff_delay(delay: float, attempt: int) -> float:
    return delay * (2**attempt) * (0.5 + random.random() / 2)
