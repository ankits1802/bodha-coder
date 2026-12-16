import importlib.util
from contextlib import contextmanager
from pathlib import Path

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0058_suggestion_kind_index.py"
CREATE = (
    "CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_suggestions_analysis_kind ON suggestions "
    "(analysis_id, kind) INCLUDE (code_before, code_after, action)"
)
DROP = "DROP INDEX CONCURRENTLY IF EXISTS ix_suggestions_analysis_kind"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0058", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Recorder:
    def __init__(self, *, invalid: bool = False) -> None:
        self.steps: list[str] = []
        self.invalid = invalid

    def exec_driver_sql(self, statement: str) -> None:
        self.steps.append(statement)

    def scalar(self, statement, params):
        return self.invalid and params["name"] == "ix_suggestions_analysis_kind"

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


def test_0058_follows_0057_and_its_index_is_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0058", "0057")
    [index] = [item for item in Base.metadata.tables["suggestions"].indexes if item.name == module.KIND_INDEX]
    assert tuple(item.name for item in index.columns) == module.KIND_COLUMNS == ("analysis_id", "kind")
    assert tuple(index.dialect_options["postgresql"]["include"]) == module.KIND_INCLUDED
    assert module.KIND_INCLUDED == ("code_before", "code_after", "action")
    assert not index.unique


def test_the_upgrade_builds_the_index_outside_a_transaction_without_blocking_writes(monkeypatch):
    assert _run(monkeypatch, "upgrade", _Recorder()) == ["autocommit on", CREATE, "autocommit off"]


def test_a_run_again_after_a_failed_build_drops_the_invalid_index_before_building_it(monkeypatch):
    assert _run(monkeypatch, "upgrade", _Recorder(invalid=True)) == ["autocommit on", DROP, CREATE, "autocommit off"]


def test_the_downgrade_drops_it_outside_a_transaction_without_blocking_writes(monkeypatch):
    assert _run(monkeypatch, "downgrade", _Recorder()) == ["autocommit on", DROP, "autocommit off"]
