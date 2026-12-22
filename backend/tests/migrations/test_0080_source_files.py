import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa

from app.models import source_files as models

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
TABLES = (models.SourceFile, models.SourceRead, models.SourceSplit, models.SourcePart, models.SourceNote)
PURGE = (
    "BEGIN\n    'DELETE FROM file_reads WHERE practice_id = $1',\n    'DELETE FROM notes WHERE practice_id = $1',\nEND"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0080", VERSIONS / "0080_source_files.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Bind:
    def __init__(self, *, rows: int = 0) -> None:
        self.rows, self.definition, self.statements = rows, PURGE, []

    def exec_driver_sql(self, statement: str) -> None:
        self.statements.append(statement)
        if statement.startswith("BEGIN"):
            self.definition = statement

    def scalar(self, statement, parameters=None):
        query = str(statement)
        if "pg_get_functiondef" in query:
            return self.definition
        return 1 if "pg_roles" in query else self.rows


class _Op:
    def __init__(self, bind: _Bind) -> None:
        self.bind, self.tables, self.indexes = bind, {}, {}

    def get_bind(self) -> _Bind:
        return self.bind

    def f(self, name: str) -> str:
        return name

    def create_table(self, name: str, *items) -> None:
        self.tables[name] = items

    def create_index(self, name: str, table: str, columns: list[str], **options) -> None:
        self.indexes[name] = (table, tuple(columns), bool(options.get("unique")))

    def drop_table(self, name: str) -> None:
        del self.tables[name]


def _upgraded(monkeypatch, **options):
    module, bind = _migration(), _Bind(**options)
    fake = _Op(bind)
    monkeypatch.setattr(module, "op", fake)
    module.upgrade()
    return module, fake


def _columns(items) -> dict[str, tuple]:
    found = [item for item in items if isinstance(item, sa.Column)]
    return {item.name: (type(item.type).__name__, getattr(item.type, "length", None), item.nullable) for item in found}


def test_the_tables_and_indexes_are_the_models(monkeypatch):
    module, fake = _upgraded(monkeypatch)

    assert (module.revision, module.down_revision) == ("0080", "0079")
    assert set(fake.tables) == {model.__tablename__ for model in TABLES}
    for model in TABLES:
        assert _columns(fake.tables[model.__tablename__]) == _columns(list(model.__table__.columns))
    expected = {
        index.name: (model.__tablename__, tuple(column.name for column in index.columns), index.unique)
        for model in TABLES
        for index in model.__table__.indexes
    }
    assert fake.indexes == expected


def test_the_checks_of_the_migration_are_the_checks_of_the_models(monkeypatch):
    _, fake = _upgraded(monkeypatch)

    def checks(items) -> dict[str, str]:
        return {str(item.name): str(item.sqltext) for item in items if isinstance(item, sa.CheckConstraint)}

    for model in TABLES:
        assert checks(fake.tables[model.__tablename__]) == checks(model.__table__.constraints)


def test_a_split_its_parts_and_its_notes_are_append_only_and_only_the_state_and_error_of_a_file_change(monkeypatch):
    _, fake = _upgraded(monkeypatch)
    statements = fake.bind.statements

    for table in ("source_splits", "source_parts", "source_notes"):
        assert any(f"bodha_append_only BEFORE UPDATE OR DELETE ON {table} " in found for found in statements)
        assert not any(found.startswith("GRANT UPDATE") and f" ON {table} " in found for found in statements)
    assert "GRANT UPDATE (state, error) ON source_files TO bodha_runtime" in statements


def test_a_purge_removes_the_links_to_notes_before_the_notes(monkeypatch):
    module, fake = _upgraded(monkeypatch)
    order = ["source_notes", "source_parts", "source_splits", "source_reads", "source_files", "file_reads", "notes"]
    places = [fake.bind.definition.index(f"'DELETE FROM {table} WHERE") for table in order]

    assert places == sorted(places)
    assert module.purge_without_sources(fake.bind.definition) == PURGE
    with pytest.raises(RuntimeError):
        module.purge_with_sources(fake.bind.definition)


def test_a_downgrade_refuses_while_files_are_stored_and_undoes_an_empty_upgrade(monkeypatch):
    module, fake = _upgraded(monkeypatch, rows=1)
    with pytest.raises(RuntimeError, match="0080 is not downgraded"):
        module.downgrade()
    fake.bind.rows = 0
    module.downgrade()
    assert (fake.tables, fake.bind.definition) == ({}, PURGE)
