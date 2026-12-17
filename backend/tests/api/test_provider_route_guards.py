from inspect import getclosurevars

from fastapi.dependencies.utils import get_dependant
from fastapi.routing import APIRoute, iter_route_contexts

from app.core.deps import ROLE_GUARDS, current_actor, session_actor
from app.main import app
from app.models.accounts import PROVIDER_ROLE

ORGANIZATION_ROUTES = "/api/organizations/"
PROVIDER_ROUTES = {
    ("GET", "/api/auth/me"),
    ("GET", "/api/auth/sessions"),
    ("DELETE", "/api/auth/sessions/{session_id}"),
    ("POST", "/api/auth/sessions/end-others"),
    ("GET", "/api/auth/recovery-codes"),
    ("POST", "/api/auth/recovery-codes"),
    ("GET", "/api/auth/appearance"),
    ("PUT", "/api/auth/appearance"),
    ("POST", "/api/auth/practice"),
    ("POST", "/api/auth/practices"),
    ("POST", "/api/auth/practices/{practice_id}/leave"),
    ("GET", "/api/auth/invitations"),
    ("POST", "/api/auth/invitations/{practice_id}/accept"),
    ("POST", "/api/auth/invitations/{practice_id}/decline"),
    ("GET", "/api/account/tours"),
    ("PUT", "/api/account/tours/{tour}"),
    ("GET", "/api/inbox"),
    ("GET", "/api/inbox/count"),
    ("POST", "/api/inbox/read"),
    ("GET", "/api/my-notes"),
    ("GET", "/api/my-notes/notes/{note_id}"),
    ("GET", "/api/my-notes/notes/{note_id}/document/file"),
    ("GET", "/api/my-notes/notes/{note_id}/document/words"),
    ("GET", "/api/my-notes/requests/{request_id}/document"),
    ("PUT", "/api/my-notes/requests/{request_id}/draft"),
    ("POST", "/api/my-notes/signature/drafts"),
    ("POST", "/api/my-notes/sign"),
    ("POST", "/api/my-notes/level-change"),
}


def _calls(dependant):
    yield dependant.call
    for child in dependant.dependencies:
        yield from _calls(child)


def _admits_a_provider(calls: set) -> bool:
    guards = [call for call in calls if call in ROLE_GUARDS]
    if guards:
        return all(PROVIDER_ROLE in getclosurevars(guard).nonlocals["roles"] for guard in guards)
    return session_actor in calls or current_actor in calls


def provider_routes() -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for route in iter_route_contexts(app.routes):
        if not isinstance(route.original_route, APIRoute) or route.path_format.startswith(ORGANIZATION_ROUTES):
            continue
        calls = set(_calls(get_dependant(path=route.path_format, call=route.endpoint)))
        if _admits_a_provider(calls):
            found |= {(method, route.path_format) for method in route.methods}
    return found


def test_a_provider_session_reaches_only_its_notes_its_inbox_and_its_own_account():
    assert provider_routes() == PROVIDER_ROUTES


def test_every_role_guard_names_its_roles():
    assert all("roles" in getclosurevars(guard).nonlocals for guard in ROLE_GUARDS)
