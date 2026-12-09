import importlib.util
from contextlib import contextmanager
from pathlib import Path

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0045_note_visit_index.py"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0045", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Recorder:
    def __init__(self) -> None:
        self.steps: list[str] = []

    def exec_driver_sql(self, statement: str) -> None:
        self.steps.append(statement)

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


def _run(monkeypatch, step: str) -> list[str]:
    module = _migration()
    recorder = _Recorder()
    monkeypatch.setattr(module, "op", _Op(recorder))
    getattr(module, step)()
    return recorder.steps


def test_0045_follows_0044_and_its_index_is_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0045", "0044")
    [index] = [item for item in Base.metadata.tables["notes"].indexes if item.name == module.VISIT_INDEX]
    assert tuple(item.name for item in index.columns) == module.VISIT_COLUMNS
    assert module.VISIT_COLUMNS == ("practice_id", "service_date", "provider_id")
    assert not index.unique


def test_the_upgrade_builds_the_index_outside_a_transaction_without_blocking_writes(monkeypatch):
    assert _run(monkeypatch, "upgrade") == [
        "autocommit on",
        "CREATE INDEX CONCURRENTLY ix_notes_visit ON notes (practice_id, service_date, provider_id)",
        "autocommit off",
    ]


def test_the_downgrade_drops_it_outside_a_transaction_without_blocking_writes(monkeypatch):
    assert _run(monkeypatch, "downgrade") == [
        "autocommit on",
        "DROP INDEX CONCURRENTLY ix_notes_visit",
        "autocommit off",
    ]
