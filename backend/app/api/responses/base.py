from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal, TypeVar

from fastapi import Request
from fastapi.responses import Response
from fastapi.routing import APIRoute
from pydantic import Field
from pydantic.json_schema import SkipJsonSchema

from app.core.config import MEGABYTE
from app.core.deps import current_provider, session_actor
from app.core.errors import Unauthorized
from app.core.roles import INVITEE_ROLE, ORGANIZATION_ROLE, PRACTICE_ROLES, STAFF_ROLES
from app.core.token_claims import provider_claims, session_claims
from app.models import LANES, NOTE_STATUSES, ROLES
from app.services.payers import PLAN_TYPES

from .errors import ErrorResponse, called_in, error_responses
from .view import View

__all__ = [
    "Channel",
    "Created",
    "DocumentLink",
    "ErrorResponse",
    "ExactRoute",
    "Lane",
    "NoteStatus",
    "Omittable",
    "PlanType",
    "PracticeRole",
    "RequestStatus",
    "Role",
    "SessionRole",
    "StaffRole",
    "TextSource",
    "View",
    "attachment",
    "file_download",
    "inline_file",
    "private_attachment",
]

T = TypeVar("T")

NoteStatus = Literal[NOTE_STATUSES]
Lane = Literal[LANES]
Role = Literal[ROLES]
SessionRole = Literal[(*ROLES, ORGANIZATION_ROLE, INVITEE_ROLE)]
PracticeRole = Literal[PRACTICE_ROLES]
StaffRole = Literal[STAFF_ROLES]
Channel = Literal["email", "sms"]
TextSource = Literal["document", "addendum"]
RequestStatus = Literal["sent", "answered", "expired", "cancelled"]
PlanType = Literal[PLAN_TYPES]
PRIVATE_NO_STORE = "no-store, private"
CLAIMS_BY_GUARD = {session_actor: session_claims, current_provider: provider_claims}


def _optional_key(schema: dict[str, Any]) -> None:
    schema.pop("default", None)


Omittable = Annotated[T | SkipJsonSchema[None], Field(json_schema_extra=_optional_key)]


class ExactRoute(APIRoute):
    def __init__(self, path: str, endpoint: Callable[..., Any], **options: Any) -> None:
        responses = {**error_responses(path, endpoint, options.get("dependencies")), **(options.get("responses") or {})}
        super().__init__(path, endpoint, **{**options, "responses": responses, "response_model_exclude_unset": True})

    def get_route_handler(self) -> Callable[[Request], Awaitable[Response]]:
        handle = super().get_route_handler()
        guards = called_in(self.dependant)
        claims = next((read for guard, read in CLAIMS_BY_GUARD.items() if guard in guards), None)
        if claims is None or (self.max_body_size or 0) <= MEGABYTE:
            return handle

        async def signed_in_first(request: Request) -> Response:
            try:
                claims(request.headers.get("authorization"))
            except Unauthorized:
                await _drop_body(request)
                raise
            return await handle(request)

        return signed_in_first


async def _drop_body(request: Request) -> None:
    async for _ in request.stream():
        pass


class Created(View):
    id: str


class DocumentLink(View):
    url: str


def file_download(media_type: str) -> dict[str, Any]:
    content = {media_type: {"schema": {"type": "string", "format": "binary"}}}
    return {"response_class": Response, "responses": {200: {"description": "A file", "content": content}}}


def attachment(content: bytes, media_type: str, file_name: str) -> Response:
    disposition = f'attachment; filename="{file_name}"'
    return Response(content, media_type=media_type, headers={"Content-Disposition": disposition})


def inline_file(content: bytes, media_type: str, file_name: str) -> Response:
    return _private_file(content, media_type, f'inline; filename="{file_name}"')


def private_attachment(content: bytes, media_type: str, file_name: str) -> Response:
    return _private_file(content, media_type, f'attachment; filename="{file_name}"')


def _private_file(content: bytes, media_type: str, disposition: str) -> Response:
    headers = {"Content-Disposition": disposition, "Cache-Control": PRIVATE_NO_STORE}
    return Response(content, media_type=media_type, headers=headers)
