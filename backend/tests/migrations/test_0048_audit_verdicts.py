import importlib.util
from contextlib import contextmanager
from pathlib import Path

import pytest

from app.models import Base
from app.models.ehr import DOCUMENT_REASONS
from app.models.quality import AUDIT_VERDICT_REASONS
from app.models.tables import NOTE_STATUSES

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0048_audit_verdicts.py"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM review_round_notes WHERE practice_id = $1',\n"
    "    'DELETE FROM review_rounds WHERE practice_id = $1',\n"
    "    'DELETE FROM analyses WHERE note_id IN (SELECT id FROM notes WHERE practice_id = $1)',\n"
    "    'DELETE FROM notes WHERE practice_id = $1',\n"
    "    'DELETE FROM audit_projects WHERE practice_id = $1',\n"
    "END"
)
VERDICT_COLUMNS = {
    "id",
    "created_at",
    "practice_id",
    "project_id",
    "note_id",
    "analysis_id",
    "visit_code",
    "codes",
    "decisions",
    "reason",
    "round_id",
    "decided_by",
    "decider_name",
    "decider_role",
}


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0048", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Recorder:
    def __init__(
        self, *, invalid: tuple[str, ...] = (), kept: int = 0, purge: str = PURGE_BODY, applied: bool = False
    ) -> None:
        self.steps: list[str] = []
        self.invalid = invalid
        self.kept = kept
        self.purge = purge
        self.applied = applied

    def exec_driver_sql(self, statement: str) -> None:
        self.steps.append(statement)

    def scalar(self, statement, params=None):
        if params is None:
            return self.applied if "to_regclass" in str(statement) else self.kept
        name = params["name"]
        if name == "bodha_purge_practice(text, integer)":
            return self.purge
        if name == "bodha_runtime":
            return 1
        return name in self.invalid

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

    def f(self, name: str) -> str:
        return name

    def create_table(self, name: str, *elements) -> None:
        self._recorder.steps.append(f"create table {name}")

    def create_index(self, name: str, table: str, columns: list[str]) -> None:
        self._recorder.steps.append(f"create index {name} on {table} {tuple(columns)}")

    def drop_table(self, name: str) -> None:
        self._recorder.steps.append(f"drop table {name}")


def _run(monkeypatch, step: str, recorder: _Recorder) -> list[str]:
    module = _migration()
    monkeypatch.setattr(module, "op", _Op(recorder))
    getattr(module, step)()
    return recorder.steps


def test_0048_follows_0047_and_its_tables_and_lists_are_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0048", "0047")
    assert set(Base.metadata.tables[module.VERDICTS].columns.keys()) == VERDICT_COLUMNS
    assert module.VERDICT_REASONS == AUDIT_VERDICT_REASONS
    assert module.NOTE_STATUSES == NOTE_STATUSES
    assert (*module.OLD_NOTE_STATUSES, "audited") == module.NOTE_STATUSES
    assert module.DOCUMENT_REASONS == DOCUMENT_REASONS
    assert (*module.OLD_DOCUMENT_REASONS, "no_code_set") == module.DOCUMENT_REASONS
    rounds = Base.metadata.tables[module.ROUNDS]
    assert rounds.columns["project_id"].nullable
    scope = next(index for index in rounds.indexes if index.name == module.OPEN_SCOPE_INDEX)
    assert tuple(column.name for column in scope.columns) == ("practice_id", "project_id", "level_group")
    assert scope.unique and scope.dialect_options["postgresql"]["nulls_not_distinct"] is True
    assert str(scope.dialect_options["postgresql"]["where"]) == module.OPEN_ROUNDS
    assert module.OPEN_GROUP_INDEX not in {index.name for index in rounds.indexes}


def test_the_upgrade_guards_the_table_before_widening_the_checks_and_builds_the_scope_index_without_blocking(
    monkeypatch,
):
    module = _migration()
    steps = _run(monkeypatch, "upgrade", _Recorder())

    assert steps[0] == "SET LOCAL lock_timeout = '30s'"
    assert steps[1] == "create table audit_verdicts"
    guard = steps.index(module.CREATE_SCOPE_GUARD)
    scope_trigger = next(i for i, step in enumerate(steps) if step.startswith("CREATE TRIGGER bodha_verdict_scope"))
    assert guard < scope_trigger
    assert "GRANT SELECT, INSERT ON audit_verdicts TO bodha_runtime" in steps
    assert not any("UPDATE" in step and step.startswith("GRANT") for step in steps)
    assert sum(step.startswith("CREATE TRIGGER") and "audit_verdicts" in step for step in steps) == 4
    assert module.ADD_ROUND_PROJECT_KEY.endswith("NOT VALID")
    widened = [step for step in steps if "DROP CONSTRAINT ck_" in step]
    assert all(step.endswith("NOT VALID") for step in widened) and len(widened) == 2
    assert "'audited'" in widened[0] and "reason IS NULL OR reason IN (" in widened[1] and "'no_code_set'" in widened[1]
    assert steps[steps.index("autocommit on") :] == [
        "autocommit on",
        "ALTER TABLE review_rounds VALIDATE CONSTRAINT fk_review_rounds_project_id_audit_projects",
        "ALTER TABLE notes VALIDATE CONSTRAINT ck_notes_status_allowed",
        "ALTER TABLE ehr_documents VALIDATE CONSTRAINT ck_ehr_documents_reason_allowed",
        "CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS uq_review_rounds_open_scope ON review_rounds "
        "(practice_id, project_id, level_group) NULLS NOT DISTINCT WHERE status IN ('checking', 'approvable')",
        "DROP INDEX CONCURRENTLY IF EXISTS uq_review_rounds_open_group",
        "autocommit off",
    ]


def test_a_run_again_after_a_failed_build_skips_the_committed_part_and_drops_the_invalid_index_first(monkeypatch):
    steps = _run(monkeypatch, "upgrade", _Recorder(invalid=("uq_review_rounds_open_scope",), applied=True))

    assert steps[0] == "autocommit on"
    assert not any(
        step.startswith(("create table", "CREATE TRIGGER", "ALTER TABLE review_rounds ADD")) for step in steps
    )
    dropped = steps.index("DROP INDEX CONCURRENTLY IF EXISTS uq_review_rounds_open_scope")
    built = next(index for index, step in enumerate(steps) if step.startswith("CREATE UNIQUE INDEX"))
    assert dropped == built - 1


def test_the_purge_removes_verdicts_before_round_notes_analyses_notes_and_projects():
    module = _migration()
    body = module.purge_with_verdicts(PURGE_BODY)
    verdicts = body.index("DELETE FROM audit_verdicts WHERE practice_id = $1")
    assert verdicts < body.index("DELETE FROM review_round_notes") < body.index("DELETE FROM review_rounds")
    assert verdicts < body.index("DELETE FROM analyses") < body.index("DELETE FROM notes")
    assert verdicts < body.index("DELETE FROM audit_projects")
    assert module.purge_without_verdicts(body) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_verdicts(body)
    with pytest.raises(RuntimeError):
        module.purge_without_verdicts(PURGE_BODY)


def test_the_downgrade_puts_the_practice_wide_round_index_back_before_dropping_the_scoped_one(monkeypatch):
    steps = _run(monkeypatch, "downgrade", _Recorder(purge=_migration().purge_with_verdicts(PURGE_BODY)))

    assert steps[:4] == [
        "autocommit on",
        "CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS uq_review_rounds_open_group ON review_rounds "
        "(practice_id, level_group) WHERE status IN ('checking', 'approvable')",
        "DROP INDEX CONCURRENTLY IF EXISTS uq_review_rounds_open_scope",
        "autocommit off",
    ]
    narrowed = [step for step in steps if "DROP CONSTRAINT ck_" in step]
    assert all("'audited'" not in step and "'no_code_set'" not in step for step in narrowed)
    assert "drop table audit_verdicts" in steps
    assert steps[-2:] == [
        "ALTER TABLE ehr_documents VALIDATE CONSTRAINT ck_ehr_documents_reason_allowed",
        "autocommit off",
    ]


def test_the_downgrade_is_refused_while_a_verdict_or_audited_note_exists(monkeypatch):
    with pytest.raises(RuntimeError, match="0048 is not downgraded"):
        _run(monkeypatch, "downgrade", _Recorder(kept=1))
