import importlib
import importlib.util
import pkgutil
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Index, PrimaryKeyConstraint, Table, UniqueConstraint

import app.models
from app.models import Base
from app.models.foreign_key_indexes import FOREIGN_KEY_INDEXES

MIGRATION = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "0061_foreign_key_indexes.py"
POSTGRES_NAME_LIMIT = 63
COMPOSITE_INDEX = (
    "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_practice_memberships_provider_id_practice_id "
    "ON practice_memberships (provider_id, practice_id)"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0061", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _every_table() -> list[Table]:
    for found in pkgutil.iter_modules(app.models.__path__):
        importlib.import_module(f"app.models.{found.name}")
    return list(Base.metadata.tables.values())


def _key_check_can_use(index: Index, key: tuple[str, ...]) -> bool:
    condition = index.dialect_options["postgresql"].get("where")
    return condition is None or str(condition) in {f"{column} IS NOT NULL" for column in key}


def _leading_columns(table: Table, key: tuple[str, ...], ignored: frozenset[str]) -> list[list[str]]:
    kept = [table.primary_key, *(item for item in table.constraints if isinstance(item, UniqueConstraint))]
    usable = [index for index in table.indexes if index.name not in ignored and _key_check_can_use(index, key)]
    return [[column.name for column in item.columns] for item in kept] + [
        [getattr(expression, "name", "") for expression in index.expressions] for index in usable
    ]


def _keys_without_index(ignored: frozenset[str] = frozenset()) -> set[tuple[str, tuple[str, ...]]]:
    missing = set()
    for table in _every_table():
        for key in table.foreign_key_constraints:
            columns = tuple(column.name for column in key.columns)
            leads = _leading_columns(table, columns, ignored)
            if not any(set(lead[: len(columns)]) == set(columns) for lead in leads):
                missing.add((table.name, columns))
    return missing


def _declared(index: Index) -> tuple[str, tuple[str, ...]]:
    return index.table.name, tuple(column.name for column in index.columns)


class _Recorder:
    def __init__(self, *, invalid: frozenset[str] = frozenset()) -> None:
        self.steps: list[str] = []
        self.invalid = invalid

    def exec_driver_sql(self, statement: str) -> None:
        self.steps.append(statement)

    def scalar(self, statement, params):
        return params["name"] in self.invalid

    @contextmanager
    def autocommit_block(self):
        self.steps.append("autocommit on")
        yield
        self.steps.append("autocommit off")


class _Op:
    def __init__(self, recorder: _Recorder) -> None:
        self._recorder = recorder

    def get_bind(self) -> _Recorder:
        return self._recorder

    def get_context(self) -> _Recorder:
        return self._recorder


def _run(monkeypatch, step: str, recorder: _Recorder) -> list[str]:
    module = _migration()
    monkeypatch.setattr(module, "op", _Op(recorder))
    getattr(module, step)()
    return recorder.steps


def _expected_creates() -> list[str]:
    return [
        f"CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_{table}_{'_'.join(columns)} ON {table} ({', '.join(columns)})"
        for table, columns in _migration().KEYED_COLUMNS
    ]


def test_0061_is_numbered_0061():
    assert _migration().revision == "0061"


def test_every_foreign_key_has_an_index_its_check_can_use_led_by_its_columns():
    assert _keys_without_index() == set()


def test_the_model_indexes_are_exactly_the_foreign_keys_no_other_index_serves():
    alone = _keys_without_index(frozenset(index.name for index in FOREIGN_KEY_INDEXES))
    assert alone == {_declared(index) for index in FOREIGN_KEY_INDEXES}
    assert len(alone) == len(FOREIGN_KEY_INDEXES)


def test_0061_builds_the_indexes_the_models_declare():
    module = _migration()
    built = [(module.index_name(table, columns), table, columns) for table, columns in module.KEYED_COLUMNS]
    assert sorted(built) == sorted((index.name, *_declared(index)) for index in FOREIGN_KEY_INDEXES)
    assert len(set(built)) == len(built)


def test_each_index_is_plain_and_named_for_its_table_and_columns_within_the_postgres_limit():
    for index in FOREIGN_KEY_INDEXES:
        table, columns = _declared(index)
        assert index.name == f"ix_{table}_{'_'.join(columns)}"
        assert len(index.name) <= POSTGRES_NAME_LIMIT
        assert not index.unique
        assert index.dialect_options["postgresql"].get("where") is None


def test_no_other_table_index_or_key_has_the_name_of_an_index_0061_builds():
    names = Counter()
    for table in _every_table():
        keyed = [item for item in table.constraints if isinstance(item, PrimaryKeyConstraint | UniqueConstraint)]
        names.update([table.name, *(index.name for index in table.indexes), *(item.name for item in keyed)])
    assert {index.name: names[index.name] for index in FOREIGN_KEY_INDEXES} == {
        index.name: 1 for index in FOREIGN_KEY_INDEXES
    }


def test_the_upgrade_builds_every_index_outside_a_transaction_without_blocking_writes(monkeypatch):
    steps = _run(monkeypatch, "upgrade", _Recorder())
    assert steps == ["autocommit on", *_expected_creates(), "autocommit off"]
    assert COMPOSITE_INDEX in steps


def test_a_run_again_after_a_failed_build_drops_only_the_invalid_index_before_building_it(monkeypatch):
    steps = _run(monkeypatch, "upgrade", _Recorder(invalid=frozenset({"ix_notes_voided_by"})))
    rebuilt = steps.index("CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_notes_voided_by ON notes (voided_by)")
    assert steps[rebuilt - 1] == "DROP INDEX CONCURRENTLY IF EXISTS ix_notes_voided_by"
    assert [step for step in steps if step.startswith("DROP")] == [steps[rebuilt - 1]]
    assert [step for step in steps if step.startswith("CREATE")] == _expected_creates()


def test_the_downgrade_drops_every_index_outside_a_transaction_without_blocking_writes(monkeypatch):
    dropped = [
        f"DROP INDEX CONCURRENTLY IF EXISTS ix_{table}_{'_'.join(columns)}"
        for table, columns in reversed(_migration().KEYED_COLUMNS)
    ]
    assert _run(monkeypatch, "downgrade", _Recorder()) == ["autocommit on", *dropped, "autocommit off"]
