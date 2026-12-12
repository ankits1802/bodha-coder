from __future__ import annotations

import re
from http import HTTPStatus

from google.genai import errors as genai_errors

from app.ai.errors import ModelTooLong

__all__ = ["ANSWER_TOO_LONG", "INPUT_TOO_LONG", "OUTPUT_CUT", "input_too_long"]

OVER_LIMIT = "exceeds the maximum number of tokens"
TOKEN_COUNTS = re.compile(r"token count \(?(\d+)\)? exceeds the maximum number of tokens allowed \(?(\d+)\)?", re.I)
OUTPUT_CUT = "MAX_TOKENS"
INPUT_TOO_LONG = "Too long to read: more than the model takes in one reading"
ANSWER_TOO_LONG = "Too long to read: the answer reached the model's output limit"


def input_too_long(error: Exception) -> ModelTooLong | None:
    if not isinstance(error, genai_errors.APIError) or error.code != HTTPStatus.BAD_REQUEST:
        return None
    message = error.message or ""
    if OVER_LIMIT not in message.lower():
        return None
    found = TOKEN_COUNTS.search(message)
    text = f"Too long to read: {int(found[1]):,} tokens, limit {int(found[2]):,}" if found else INPUT_TOO_LONG
    return ModelTooLong(text, status=error.code)
