import importlib.util
from pathlib import Path

from app.models import Base
from app.models.service_tiers import PRACTICE_TIERS, RETIRED_TIERS, SERVICE_TIERS, TIER_RATES_CENTS
from app.services.service_tiers import TIER_CHANGED

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0040", VERSIONS / "0040_two_plans.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0040_follows_0037_and_leaves_practices_only_the_tiers_the_models_allow():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0040", "0037")
    assert (module.TIERS_BEFORE, module.TIERS_AFTER) == (SERVICE_TIERS, PRACTICE_TIERS)
    assert (module.RETIRED_TIER,) == RETIRED_TIERS
    assert module.allowed(module.TIERS_AFTER) == "service_tier IN ('coding', 'complete')"
    practices = Base.metadata.tables["practices"]
    checks = {constraint.name: str(constraint.sqltext) for constraint in practices.constraints if constraint.name}
    assert checks[module.TIER_CHECK] == module.allowed(module.TIERS_AFTER)


def test_a_moved_practice_is_recorded_as_hq_would_record_a_tier_change_at_its_rate():
    module = _migration()
    assert module.MOVED_TO == "complete"
    assert TIER_RATES_CENTS["complete"] == module.MOVED_TO_RATE_CENTS
    assert (module.TIER_CHANGED, module.SYSTEM_ACTOR) == (TIER_CHANGED, "Bodha")
    assert module.moved_detail(None) == "complete, 50 cents per chart"
    assert module.moved_detail(40) == "complete, 40 cents per chart"
    assert module.TIER_CHANGE == [{"field": "service_tier", "before": "queries", "after": "complete"}]


def test_the_downgrade_refuses_only_once_a_practice_was_moved():
    module = _migration()
    assert "actor_id IS NULL" in module.MOVED_RECORDS
    assert module.MOVED_RECORDS.endswith(
        """changes @> '[{"field": "service_tier", "before": "queries", "after": "complete"}]'::jsonb"""
    )
