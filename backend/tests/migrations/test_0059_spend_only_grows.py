import importlib.util
import re
from pathlib import Path

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0059_spend_only_grows.py"
HARDENING = VERSIONS / "0015_audit_hardening.sql"
ANALYSES_WRITE_ONCE = re.compile(
    r"CREATE TRIGGER bodha_write_once BEFORE UPDATE ON analyses FOR EACH ROW "
    r"EXECUTE FUNCTION bodha_write_once\(([^)]*)\)"
)
SPEND = ("input_tokens", "output_tokens", "cost_microusd", "price_snapshot")
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
GUARD_TRIGGER = (
    "CREATE TRIGGER bodha_spend_only_grows BEFORE UPDATE ON analyses FOR EACH ROW "
    "EXECUTE FUNCTION bodha_spend_only_grows()"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0059", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Recorder:
    def __init__(self) -> None:
        self.steps: list[str] = []

    def exec_driver_sql(self, statement: str) -> None:
        self.steps.append(statement)


class _Op:
    def __init__(self, recorder: _Recorder) -> None:
        self._recorder = recorder

    def get_bind(self) -> _Recorder:
        return self._recorder


def _run(monkeypatch, step: str) -> list[str]:
    module = _migration()
    recorder = _Recorder()
    monkeypatch.setattr(module, "op", _Op(recorder))
    getattr(module, step)()
    return recorder.steps


def _written_once_by_0015() -> tuple[str, ...]:
    [listed] = ANALYSES_WRITE_ONCE.findall(HARDENING.read_text(encoding="utf-8"))
    return tuple(item.strip().strip("'") for item in listed.split(","))


def test_0059_follows_0058_and_its_columns_are_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0059", "0058")
    assert set(module.EARLIER_WRITTEN_ONCE) <= set(Base.metadata.tables[module.ANALYSES].columns.keys())
    assert (*module.SPEND_COUNTS, module.PRICES) == SPEND


def test_the_spend_leaves_the_written_once_columns_of_0015_and_the_model_stays():
    module, earlier = _migration(), _written_once_by_0015()
    kept = tuple(column for column in earlier if column not in SPEND)
    assert (earlier, kept) == (module.EARLIER_WRITTEN_ONCE, module.WRITTEN_ONCE)
    assert len(kept) == len(earlier) - 4
    assert "model" in kept


def test_the_guard_lets_each_count_only_grow_and_the_prices_only_gain_models():
    guard = _migration().spend_guard()
    for column in ("input_tokens", "output_tokens", "cost_microusd"):
        assert f"OLD.{column} IS NULL OR coalesce(NEW.{column} >= OLD.{column}, false)" in guard
        assert f"'bodha: %.{column} only grows'" in guard
    assert "coalesce(NEW.price_snapshot @> OLD.price_snapshot, false)" in guard
    assert "coalesce(OLD.price_snapshot, 'null'::jsonb) = 'null'::jsonb" in guard
    assert guard.count("USING ERRCODE = 'insufficient_privilege'") == 4
    assert "IF bodha_maintenance(TG_RELID) THEN\n    RETURN NEW;" in guard


def test_the_upgrade_guards_the_spend_and_the_downgrade_restores_the_triggers_of_0015(monkeypatch):
    module = _migration()
    upgrade = _run(monkeypatch, "upgrade")
    assert upgrade == [LOCK_TIMEOUT, module.spend_guard(), GUARD_TRIGGER, module.write_once(module.WRITTEN_ONCE)]
    assert all(f"'{column}'" not in upgrade[-1] for column in SPEND)
    downgrade = _run(monkeypatch, "downgrade")
    restored = module.write_once(_written_once_by_0015())
    assert downgrade == [
        LOCK_TIMEOUT,
        restored,
        "DROP TRIGGER bodha_spend_only_grows ON analyses",
        "DROP FUNCTION bodha_spend_only_grows()",
    ]
