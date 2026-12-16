from fastapi.dependencies.utils import get_dependant
from fastapi.routing import APIRoute, iter_route_contexts

from app.api.search_bodies import TYPED_TEXT_PARAMS
from app.main import app

STAFF_ACTIVITY_SEARCH = {"/api/hq/activity"}


def _query_names(dependant):
    yield from (param.alias for param in dependant.query_params)
    for child in dependant.dependencies:
        yield from _query_names(child)


def test_no_address_carries_text_typed_to_find_a_patient():
    carried = {}
    for route in iter_route_contexts(app.routes):
        if not isinstance(route.original_route, APIRoute) or "GET" not in route.methods:
            continue
        names = set(_query_names(get_dependant(path=route.path_format, call=route.endpoint)))
        if names & set(TYPED_TEXT_PARAMS) and route.path_format not in STAFF_ACTIVITY_SEARCH:
            carried[route.path_format] = sorted(names & set(TYPED_TEXT_PARAMS))

    assert carried == {}
