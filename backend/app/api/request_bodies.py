from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from app.api.bodies import Body
from app.models import COMMENT_LENGTH
from app.services.addendum_text import MAX_WORDING
from app.services.written_questions import MAX_QUOTE, MAX_WRITTEN

__all__ = [
    "AnswerBody",
    "AskAgainBody",
    "AskBody",
    "CancelRequestBody",
    "CodeRequestBody",
    "CodeVerifyBody",
    "DraftBody",
    "FixChoiceBody",
    "LevelChangeBody",
    "ProviderSigningBody",
    "QuestionBody",
    "RemindBody",
    "RemindNotesBody",
    "SignBody",
    "SignItemBody",
    "WrittenBody",
]

ID_LENGTH = 36
QUESTION_LENGTH = 1000
MAX_SIGNED = 20
MAX_REMINDED = 200
FIX_KEY_LENGTH = 400
MAX_LEFT_OUT = 100


class QuestionBody(Body):
    key: str
    text: str = Field(max_length=QUESTION_LENGTH)


class WrittenBody(Body):
    text: str = Field(max_length=QUESTION_LENGTH)
    quote: str | None = Field(default=None, max_length=MAX_QUOTE)
    fix_key: str | None = Field(default=None, min_length=1, max_length=FIX_KEY_LENGTH)


class AskBody(Body):
    questions: list[QuestionBody] = Field(default_factory=list, max_length=10)
    written: list[Annotated[str, Field(max_length=QUESTION_LENGTH)] | WrittenBody] = Field(
        default_factory=list, max_length=MAX_WRITTEN
    )
    left_out: list[Annotated[str, Field(min_length=1, max_length=FIX_KEY_LENGTH)]] = Field(
        default_factory=list, max_length=MAX_LEFT_OUT
    )
    channel: Literal["email", "sms"]
    hold: bool = True


class FixChoiceBody(Body):
    key: str = Field(min_length=1, max_length=FIX_KEY_LENGTH)
    left_out: bool


class AskAgainBody(Body):
    request_id: str = Field(min_length=1, max_length=ID_LENGTH)


class RemindBody(Body):
    extend: bool = False
    request_id: str | None = Field(default=None, min_length=1, max_length=ID_LENGTH)


class RemindNotesBody(Body):
    note_ids: list[Annotated[str, Field(min_length=1, max_length=ID_LENGTH)]] = Field(
        min_length=1, max_length=MAX_REMINDED
    )


class CancelRequestBody(Body):
    request_id: str | None = Field(default=None, min_length=1, max_length=ID_LENGTH)


class CodeRequestBody(Body):
    token: str


class CodeVerifyBody(Body):
    token: str
    code: str = Field(pattern=r"^\d{6}$")
    remember_device: bool = False


class AnswerBody(Body):
    key: str
    choice: str = Field(max_length=200)
    comment: str | None = Field(default=None, max_length=2000)


class DraftBody(Body):
    answers: list[AnswerBody] = Field(default_factory=list, max_length=10)
    wording: str | None = Field(default=None, max_length=MAX_WORDING)


class ProviderSigningBody(Body):
    signature_id: str | None = Field(default=None, max_length=ID_LENGTH)
    remember_signature: bool = False


class SignItemBody(Body):
    request_id: str = Field(min_length=1, max_length=ID_LENGTH)
    answers: list[AnswerBody] = Field(min_length=1, max_length=10)
    wording: str | None = Field(default=None, max_length=MAX_WORDING)


class SignBody(ProviderSigningBody):
    items: list[SignItemBody] = Field(min_length=1, max_length=MAX_SIGNED)
    confirmed: bool
    attestation: str | None = Field(default=None, max_length=300)


class LevelChangeBody(ProviderSigningBody):
    request_id: str = Field(min_length=1, max_length=ID_LENGTH)
    answer: Literal["accept", "addendum", "approve", "keep"]
    comment: str | None = Field(default=None, max_length=COMMENT_LENGTH)
    confirmed: bool
    attestation: str | None = Field(default=None, max_length=300)
