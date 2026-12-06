import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import CheckConstraint

from app.models import Base
from app.models.service_tiers import PRACTICE_TIERS, RETIRED_TIERS, SERVICE_TIERS

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
NARROW = "service_tier IN ('coding', 'complete')"
WIDE = "service_tier IN ('coding', 'queries', 'complete')"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0043", VERSIONS / "0043_practice_tiers_only.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Bind:
    def __init__(self, left_on_retired: int) -> None:
        self.left_on_retired = left_on_retired
        self.statements: list[str] = []

    def exec_driver_sql(self, statement: str) -> None:
        self.statements.append(statement)

    def scalar(self, statement) -> int:
        self.statements.append(str(statement))
        return self.left_on_retired


class _Op:
    def __init__(self, bind: _Bind) -> None:
        self._bind = bind

    def get_bind(self) -> _Bind:
        return self._bind


def _checks(table: str) -> dict[str, str]:
    constraints = Base.metadata.tables[table].constraints
    return {item.name: str(item.sqltext) for item in constraints if isinstance(item, CheckConstraint)}


def _run(monkeypatch, step: str, left_on_retired: int = 0) -> list[str]:
    module = _migration()
    bind = _Bind(left_on_retired)
    monkeypatch.setattr(module, "op", _Op(bind))
    getattr(module, step)()
    return bind.statements


def test_0043_follows_0042_and_the_model_allows_a_practice_only_coding_or_complete():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0043", "0042")
    practices = _checks("practices")
    assert practices[module.PRACTICE_TIER_CHECK] == NARROW
    assert module.WIDE_CHECK not in practices
    assert module.PRACTICE_TIER_CHECK == "ck_practices_practice_tier_allowed"
    assert module.PRACTICE_TIERS == PRACTICE_TIERS == ("coding", "complete")
    assert module.STORED_TIERS == SERVICE_TIERS
    assert (module.RETIRED_TIER,) == RETIRED_TIERS
    assert _checks("chart_usages")["ck_chart_usages_tier_allowed"] == "tier IN ('coding', 'queries', 'complete')"


def test_the_upgrade_adds_the_narrow_check_not_valid_validates_it_and_only_then_drops_the_wide_one(monkeypatch):
    assert _run(monkeypatch, "upgrade") == [
        LOCK_TIMEOUT,
        "SELECT count(*) FROM practices WHERE service_tier = 'queries'",
        f"ALTER TABLE practices ADD CONSTRAINT ck_practices_practice_tier_allowed CHECK ({NARROW}) NOT VALID",
        "ALTER TABLE practices VALIDATE CONSTRAINT ck_practices_practice_tier_allowed",
        "ALTER TABLE practices DROP CONSTRAINT ck_practices_service_tier_allowed",
    ]


def test_the_upgrade_refuses_before_changing_anything_while_a_practice_is_on_coding_and_feedback(monkeypatch):
    with pytest.raises(RuntimeError) as refused:
        _run(monkeypatch, "upgrade", left_on_retired=2)

    message = str(refused.value)
    assert message.startswith("practices still on Coding and feedback ('queries'): 2;")
    assert message.endswith("SELECT id, name FROM practices WHERE service_tier = 'queries'")


def test_the_upgrade_changes_no_constraint_when_it_refuses(monkeypatch):
    module = _migration()
    bind = _Bind(1)
    monkeypatch.setattr(module, "op", _Op(bind))

    with pytest.raises(RuntimeError):
        module.upgrade()

    assert bind.statements == [LOCK_TIMEOUT, "SELECT count(*) FROM practices WHERE service_tier = 'queries'"]


def test_the_downgrade_puts_back_the_wide_check_the_same_way(monkeypatch):
    assert _run(monkeypatch, "downgrade") == [
        LOCK_TIMEOUT,
        f"ALTER TABLE practices ADD CONSTRAINT ck_practices_service_tier_allowed CHECK ({WIDE}) NOT VALID",
        "ALTER TABLE practices VALIDATE CONSTRAINT ck_practices_service_tier_allowed",
        "ALTER TABLE practices DROP CONSTRAINT ck_practices_practice_tier_allowed",
    ]
