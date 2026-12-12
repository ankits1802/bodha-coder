import importlib.util
from contextlib import contextmanager
from pathlib import Path

import pytest

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0047_bulk_audit_indexes.py"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0047", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Recorder:
    def __init__(self, *, invalid: tuple[str, ...] = (), projects: int = 0) -> None:
        self.steps: list[str] = []
        self.invalid = invalid
        self.projects = projects

    def exec_driver_sql(self, statement: str) -> None:
        self.steps.append(statement)

    def scalar(self, statement, params=None):
        if params is None:
            return self.projects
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


def _index(name: str):
    return next(item for item in Base.metadata.tables["notes"].indexes if item.name == name)


def test_0047_follows_0046_and_its_indexes_are_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0047", "0046")
    scope = _index(module.SCOPE_FILE_INDEX)
    assert tuple(column.name for column in scope.columns) == ("practice_id", "project_id", "file_sha256")
    assert scope.unique and scope.dialect_options["postgresql"]["nulls_not_distinct"] is True
    assert str(scope.dialect_options["postgresql"]["where"]) == "status <> 'voided'"
    regular = _index(module.REGULAR_INDEX)
    assert tuple(column.name for column in regular.columns) == ("practice_id", "status", "lane", "due_at")
    assert str(regular.dialect_options["postgresql"]["where"]) == "project_id IS NULL"
    project = _index(module.PROJECT_INDEX)
    assert tuple(column.name for column in project.columns) == ("project_id", "service_date")
    assert str(project.dialect_options["postgresql"]["where"]) == "project_id IS NOT NULL"
    assert module.PRACTICE_FILE_INDEX not in {item.name for item in Base.metadata.tables["notes"].indexes}


def test_the_upgrade_validates_the_key_and_builds_every_index_on_its_own_without_blocking_writes(monkeypatch):
    steps = _run(monkeypatch, "upgrade", _Recorder())

    assert steps[:2] == ["SET LOCAL lock_timeout = '30s'", _migration().CREATE_GUARD]
    assert steps[2:5] == [
        f"CREATE OR REPLACE TRIGGER bodha_audit_note_refused BEFORE INSERT ON {table} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_refuse_audit_note()"
        for table in ("addendum_requests", "approved_claims", "claim_export_items")
    ]
    assert steps[5:] == [
        "autocommit on",
        "ALTER TABLE notes VALIDATE CONSTRAINT fk_notes_project_id_audit_projects",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_notes_project ON notes (project_id, service_date) "
        "WHERE project_id IS NOT NULL",
        "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_notes_regular_work ON notes (practice_id, status, lane, due_at) "
        "WHERE project_id IS NULL",
        "CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS uq_notes_scope_file ON notes "
        "(practice_id, project_id, file_sha256) NULLS NOT DISTINCT WHERE status <> 'voided'",
        "DROP INDEX CONCURRENTLY IF EXISTS uq_notes_practice_file",
        "autocommit off",
    ]


def test_a_run_again_after_a_failed_build_drops_the_invalid_index_before_building_it(monkeypatch):
    steps = _run(monkeypatch, "upgrade", _Recorder(invalid=("uq_notes_scope_file",)))

    dropped = steps.index("DROP INDEX CONCURRENTLY IF EXISTS uq_notes_scope_file")
    built = next(index for index, step in enumerate(steps) if step.startswith("CREATE UNIQUE INDEX"))
    assert dropped == built - 1
    assert built < steps.index("DROP INDEX CONCURRENTLY IF EXISTS uq_notes_practice_file")
    assert sum(step.startswith("DROP INDEX CONCURRENTLY IF EXISTS ix_") for step in steps) == 0


def test_the_downgrade_puts_the_practice_wide_file_index_back_before_dropping_the_new_ones(monkeypatch):
    steps = _run(monkeypatch, "downgrade", _Recorder())

    assert steps[:6] == [
        "autocommit on",
        "CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS uq_notes_practice_file ON notes (practice_id, file_sha256) "
        "WHERE status <> 'voided'",
        "DROP INDEX CONCURRENTLY IF EXISTS uq_notes_scope_file",
        "DROP INDEX CONCURRENTLY IF EXISTS ix_notes_regular_work",
        "DROP INDEX CONCURRENTLY IF EXISTS ix_notes_project",
        "autocommit off",
    ]
    assert steps[-1] == "DROP FUNCTION IF EXISTS bodha_refuse_audit_note()"


def test_the_downgrade_is_refused_while_a_project_exists(monkeypatch):
    with pytest.raises(RuntimeError, match="0047 is not downgraded"):
        _run(monkeypatch, "downgrade", _Recorder(projects=1))
