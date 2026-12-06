import importlib.util
from pathlib import Path

from sqlalchemy import CheckConstraint

from app.models import Base
from app.models.service_tiers import RETIRED_TIERS, SERVICE_TIERS, TIER_RATES_CENTS
from app.services.service_tiers import TIER_CHANGED

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
TIER_CHECK = "ck_practices_service_tier_allowed"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0040", VERSIONS / "0040_two_plans.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Rows:
    def __init__(self, rows: list[tuple[str, int | None]]) -> None:
        self._rows = rows

    def all(self) -> list[tuple[str, int | None]]:
        return self._rows


class _Bind:
    def __init__(self, moved: list[tuple[str, int | None]]) -> None:
        self.moved = moved
        self.statements: list[tuple[str, dict | None]] = []

    def exec_driver_sql(self, statement: str) -> None:
        self.statements.append((statement, None))

    def execute(self, statement, values: dict | None = None) -> _Rows:
        self.statements.append((str(statement), values))
        return _Rows(self.moved)


class _RowsOnly:
    def __init__(self, bind: _Bind) -> None:
        self._bind = bind

    def get_bind(self) -> _Bind:
        return self._bind


def test_0040_follows_0039_and_leaves_the_practices_tier_check_allowing_every_stored_tier():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0040", "0039")
    assert (module.RETIRED_TIER,) == RETIRED_TIERS
    practices = Base.metadata.tables["practices"]
    checks = {
        constraint.name: str(constraint.sqltext)
        for constraint in practices.constraints
        if isinstance(constraint, CheckConstraint)
    }
    assert checks[TIER_CHECK] == "service_tier IN ('coding', 'queries', 'complete')"
    assert SERVICE_TIERS == ("coding", "queries", "complete")


def test_0040_only_moves_rows_and_never_changes_the_practices_table(monkeypatch):
    module = _migration()
    bind = _Bind([("practice-1", None), ("practice-2", 40)])
    monkeypatch.setattr(module, "op", _RowsOnly(bind))

    module.upgrade()

    recorded = {"actor": "Bodha", "action": TIER_CHANGED}
    assert bind.statements == [
        ("SET LOCAL lock_timeout = '30s'", None),
        (str(module.MOVE), None),
        (str(module.RECORD), {**recorded, "practice_id": "practice-1", "detail": "complete, 50 cents per chart"}),
        (str(module.RECORD), {**recorded, "practice_id": "practice-2", "detail": "complete, 40 cents per chart"}),
    ]
    assert str(module.MOVE).startswith("UPDATE practices SET service_tier = 'complete' WHERE service_tier = 'queries'")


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
