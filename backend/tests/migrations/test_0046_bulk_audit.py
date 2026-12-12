import importlib.util
from pathlib import Path

import pytest

from app.models import Base
from app.models.quality import AUDIT_CODE_LENGTH, AUDIT_NAME_LENGTH, AUDIT_PROJECT_STATUSES

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM code_sets WHERE note_id IN (SELECT id FROM notes WHERE practice_id = $1)',\n"
    "    'DELETE FROM notes WHERE practice_id = $1',\n"
    "    'DELETE FROM batches WHERE practice_id = $1',\n"
    "    'DELETE FROM providers WHERE practice_id = $1',\n"
    "END"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0046", VERSIONS / "0046_bulk_audit.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0046_follows_0045_and_its_tables_are_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0046", "0045")
    assert (module.STATUSES, module.NAME_LENGTH, module.CODE_LENGTH) == (
        AUDIT_PROJECT_STATUSES,
        AUDIT_NAME_LENGTH,
        AUDIT_CODE_LENGTH,
    )
    projects = set(Base.metadata.tables[module.PROJECTS].columns.keys())
    assert projects == set(module.PROJECT_WRITTEN_ONCE) | set(module.PROJECT_UPDATES)
    levels = {"id", "created_at", "practice_id", "project_id", "note_id", "code", "import_id", "imported_by"}
    assert set(Base.metadata.tables[module.CODER_LEVELS].columns.keys()) == levels


def test_notes_gain_only_a_nullable_project_with_a_partial_index_built_without_blocking_writes():
    module = _migration()
    notes = Base.metadata.tables["notes"]
    assert notes.columns[module.PROJECT_COLUMN].nullable
    [index] = [item for item in notes.indexes if item.name == module.PROJECT_INDEX]
    assert [column.name for column in index.columns] == [module.PROJECT_COLUMN]
    assert str(index.dialect_options["postgresql"]["where"]) == module.PROJECT_KNOWN
    assert module.CREATE_INDEX == (
        "CREATE INDEX CONCURRENTLY ix_notes_project ON notes (project_id) WHERE project_id IS NOT NULL"
    )
    assert module.ADD_PROJECT_KEY.endswith("NOT VALID")


def test_the_purge_removes_coder_levels_before_notes_and_projects_before_providers():
    module = _migration()
    body = module.purge_with_audits(PURGE_BODY)
    levels = body.index("DELETE FROM audit_coder_levels WHERE practice_id = $1")
    projects = body.index("DELETE FROM audit_projects WHERE practice_id = $1")
    assert levels < body.index("DELETE FROM notes WHERE practice_id = $1") < projects
    assert projects < body.index("DELETE FROM batches") < body.index("DELETE FROM providers")
    assert module.purge_without_audits(body) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_audits(body)
    with pytest.raises(RuntimeError):
        module.purge_without_audits(PURGE_BODY)
