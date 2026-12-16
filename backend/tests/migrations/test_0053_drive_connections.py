import importlib.util
from pathlib import Path

import pytest

from app.models.drive import DRIVE_REVOKE_REASONS, DriveConnection

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
NOTES = "    'DELETE FROM notes WHERE practice_id = $1',\n"
BATCHES = "    'DELETE FROM batches WHERE practice_id = $1',\n"
PURGE = "  FOREACH step IN ARRAY ARRAY[\n" + NOTES + BATCHES


def _load():
    spec = importlib.util.spec_from_file_location("migration_0053", VERSIONS / "0053_drive_connections.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_migration_follows_0052():
    module = _load()
    assert (module.revision, module.down_revision) == ("0053", "0052")


def test_the_purge_removes_drive_connections_before_the_notes_and_the_downgrade_takes_it_back():
    module = _load()
    body = module.purge_with_drive(PURGE)
    assert body.index("DELETE FROM drive_connections WHERE practice_id = $1") < body.index(NOTES)
    assert module.purge_without_drive(body) == PURGE
    with pytest.raises(RuntimeError):
        module.purge_with_drive(body)
    with pytest.raises(RuntimeError):
        module.purge_without_drive(PURGE)


def test_the_migration_writes_the_columns_and_reasons_the_model_names():
    module = _load()
    columns = set(DriveConnection.__table__.columns.keys())
    assert set(module.WRITTEN_ONCE) | set(module.UPDATES) == columns
    assert not set(module.WRITTEN_ONCE) & set(module.UPDATES)
    assert module.REVOKE_REASONS == DRIVE_REVOKE_REASONS
