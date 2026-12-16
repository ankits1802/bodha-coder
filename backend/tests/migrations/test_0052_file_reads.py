import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa

from app.models.file_reads import FileRead

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
FUNCTION_HEAD = "CREATE OR REPLACE FUNCTION"
PURGE = (
    "CREATE OR REPLACE FUNCTION public.bodha_purge_practice(practice text, days integer)\n"
    "BEGIN\n"
    "    'DELETE FROM audit_coder_levels WHERE practice_id = $1',\n"
    "    'DELETE FROM notes WHERE practice_id = $1',\n"
    "    'DELETE FROM audit_projects WHERE practice_id = $1',\n"
    "END"
)
PURGED_WITH_READS = (
    "CREATE OR REPLACE FUNCTION public.bodha_purge_practice(practice text, days integer)\n"
    "BEGIN\n"
    "    'DELETE FROM audit_coder_levels WHERE practice_id = $1',\n"
    "    'DELETE FROM file_reads WHERE practice_id = $1',\n"
    "    'DELETE FROM notes WHERE practice_id = $1',\n"
    "    'DELETE FROM audit_projects WHERE practice_id = $1',\n"
    "END"
)
COLUMNS = (
    "id",
    "created_at",
    "practice_id",
    "file_sha256",
    "request_sha256",
    "prompt_version",
    "model",
    "input_tokens",
    "output_tokens",
    "cost_microusd",
    "price_snapshot",
    "answer",
)
INDEXES = {
    "ix_file_reads_request": ("practice_id", "request_sha256"),
    "ix_file_reads_file": ("practice_id", "file_sha256", "created_at"),
    "ix_file_reads_created": ("created_at",),
}
PROTECTION = [
    (
        "sql",
        "CREATE TRIGGER bodha_append_only BEFORE UPDATE OR DELETE ON file_reads "
        "FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()",
    ),
    (
        "sql",
        "CREATE TRIGGER bodha_stamp BEFORE INSERT ON file_reads "
        "FOR EACH ROW EXECUTE FUNCTION bodha_stamp('created_at')",
    ),
    ("sql", "CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON file_reads EXECUTE FUNCTION bodha_reject_change()"),
]
CREATED = [
    ("sql", LOCK_TIMEOUT),
    ("create_table", "file_reads", *COLUMNS),
    *[("create_index", name, "file_reads", *columns) for name, columns in INDEXES.items()],
    *PROTECTION,
]
GRANTED = ("sql", "GRANT SELECT, INSERT ON file_reads TO bodha_runtime")
DROPPED = [
    ("sql", LOCK_TIMEOUT),
    ("sql", PURGE),
    ("sql", "DROP TRIGGER bodha_append_only ON file_reads"),
    ("sql", "DROP TRIGGER bodha_stamp ON file_reads"),
    ("sql", "DROP TRIGGER bodha_no_truncate ON file_reads"),
    ("drop_table", "file_reads"),
]


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0052", VERSIONS / "0052_file_reads.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Bind:
    def __init__(self, *, rows: int = 0, role: bool = True) -> None:
        self.rows, self.role, self.definition = rows, role, PURGE
        self.changes: list[tuple[str, ...]] = []

    def exec_driver_sql(self, statement: str) -> None:
        self.changes.append(("sql", statement))
        if statement.startswith(FUNCTION_HEAD):
            self.definition = statement

    def scalar(self, statement, parameters=None):
        query = str(statement)
        if "pg_get_functiondef" in query:
            return self.definition
        if "pg_roles" in query:
            return 1 if self.role else None
        return self.rows


class _Op:
    def __init__(self, bind: _Bind) -> None:
        self.bind = bind

    def get_bind(self) -> _Bind:
        return self.bind

    def f(self, name: str) -> str:
        return name

    def create_table(self, name: str, *items) -> None:
        columns = tuple(item.name for item in items if isinstance(item, sa.Column))
        self.bind.changes.append(("create_table", name, *columns))

    def create_index(self, name: str, table: str, columns: list[str]) -> None:
        self.bind.changes.append(("create_index", name, table, *columns))

    def drop_table(self, name: str) -> None:
        self.bind.changes.append(("drop_table", name))


def _run(monkeypatch, step: str, bind: _Bind) -> list[tuple[str, ...]]:
    module = _migration()
    monkeypatch.setattr(module, "op", _Op(bind))
    bind.changes.clear()
    getattr(module, step)()
    return list(bind.changes)


def test_0052_follows_0051_and_its_table_and_indexes_are_the_model():
    module = _migration()
    table = FileRead.__table__
    assert (module.revision, module.down_revision) == ("0052", "0051")
    assert set(table.columns.keys()) == set(COLUMNS)
    assert {index.name: tuple(column.name for column in index.columns) for index in table.indexes} == INDEXES
    lengths = (table.c.file_sha256, table.c.request_sha256, table.c.prompt_version, table.c.model)
    assert [column.type.length for column in lengths] == [
        module.DIGEST_LENGTH,
        module.DIGEST_LENGTH,
        module.VERSION_LENGTH,
        module.MODEL_LENGTH,
    ]
    assert table.c.answer.nullable is True


def test_the_upgrade_creates_an_append_only_table_grants_the_runtime_role_and_purges_it_with_the_practice(
    monkeypatch,
):
    bind = _Bind()

    assert _run(monkeypatch, "upgrade", bind) == [*CREATED, GRANTED, ("sql", PURGED_WITH_READS)]
    assert bind.definition == PURGED_WITH_READS


def test_without_the_runtime_role_nothing_is_granted(monkeypatch):
    assert _run(monkeypatch, "upgrade", _Bind(role=False)) == [*CREATED, ("sql", PURGED_WITH_READS)]


def test_the_purge_deletes_file_reads_before_notes_and_the_step_is_added_and_taken_out_once():
    module = _migration()
    upgraded = module.purge_with_file_reads(PURGE)
    assert upgraded == PURGED_WITH_READS
    assert upgraded.index("DELETE FROM file_reads") < upgraded.index("DELETE FROM notes")
    assert module.purge_without_file_reads(upgraded) == PURGE
    with pytest.raises(RuntimeError):
        module.purge_with_file_reads(upgraded)
    with pytest.raises(RuntimeError):
        module.purge_without_file_reads(PURGE)


def test_the_downgrade_refuses_while_files_have_been_read_before_it_changes_anything(monkeypatch):
    module = _migration()
    bind = _Bind(rows=2)
    monkeypatch.setattr(module, "op", _Op(bind))

    with pytest.raises(RuntimeError) as refused:
        module.downgrade()

    assert (
        str(refused.value) == module.DOWNGRADE_REFUSED == "files have been read into file_reads; 0052 is not downgraded"
    )
    assert bind.changes == []
    assert module.KEPT_DATA == "SELECT count(*) FROM file_reads"


def test_on_an_empty_table_the_downgrade_undoes_the_upgrade_and_a_second_upgrade_applies_again(monkeypatch):
    bind = _Bind()
    first = _run(monkeypatch, "upgrade", bind)

    assert _run(monkeypatch, "downgrade", bind) == DROPPED
    assert bind.definition == PURGE
    assert _run(monkeypatch, "upgrade", bind) == first
    assert bind.definition == PURGED_WITH_READS
