import importlib.util
from pathlib import Path

import pytest

from app.models import CHART_SEND_DETAIL_LENGTH, CHART_SEND_OUTCOMES, SERVICE_TIERS
from app.services.plans import PER_CHART

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM note_returns WHERE practice_id = $1',\n"
    "    'DELETE FROM note_changes WHERE note_id IN (SELECT id FROM notes WHERE practice_id = $1)',\n"
    "END"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0030", VERSIONS / "0030_per_chart_billing.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_seat_plans_become_the_plan_paid_per_chart_and_the_vocabularies_match_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0030", "0029")
    assert (module.SEAT_PLANS, module.PER_CHART) == (("essentials", "professional"), PER_CHART)
    assert module.TIERS == SERVICE_TIERS
    assert (module.OUTCOMES, module.DETAIL_LENGTH) == (CHART_SEND_OUTCOMES, CHART_SEND_DETAIL_LENGTH)


def test_the_practice_purge_removes_the_sends_then_the_charts_before_the_notes():
    module = _migration()
    body = module.purge_with_chart_usage(PURGE_BODY)
    sends = body.index("DELETE FROM chart_usage_sends WHERE practice_id = $1")
    charts = body.index("DELETE FROM chart_usages WHERE practice_id = $1")
    assert sends < charts < body.index("DELETE FROM note_returns WHERE practice_id = $1")
    assert module.purge_without_chart_usage(body) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_chart_usage(body)
