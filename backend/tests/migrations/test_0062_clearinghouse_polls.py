import importlib.util
from pathlib import Path

from app.models import Base
from app.models.clearinghouse import POLL_ERROR_LENGTH

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def _load(name: str, file_name: str):
    spec = importlib.util.spec_from_file_location(name, VERSIONS / file_name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0062_adds_the_poll_columns_of_the_model_outside_the_written_once_guard():
    module = _load("migration_0062", "0062_clearinghouse_polls.py")
    assert module.revision == "0062" and int(module.down_revision) < int(module.revision)
    connections = Base.metadata.tables[module.CONNECTIONS].columns
    added = {column.name: column for column in module.poll_columns()}
    assert tuple(added) == module.POLL_COLUMNS
    assert all(connections[name].nullable == column.nullable for name, column in added.items())
    assert connections["poll_error"].type.length == module.ERROR_LENGTH == POLL_ERROR_LENGTH
    guarded = _load("migration_0022", "0022_clearinghouse_claims.py").written_once_columns()
    assert not set(module.POLL_COLUMNS) & set(guarded)
