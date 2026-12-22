import importlib.util
from pathlib import Path

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
CHAINED = VERSIONS / "0015_audit_hardening.sql"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0077", VERSIONS / "0077_access_log_notes_seen.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0077_adds_the_column_and_index_the_model_has():
    module = _migration()
    assert module.revision == "0077"
    assert list(VERSIONS.glob(f"{module.down_revision}_*.py"))
    table = Base.metadata.tables[module.ACCESS_LOG]
    assert table.columns[module.NOTES_SEEN].nullable
    assert module.SEEN_INDEX in {index.name for index in table.indexes}


def test_0077_keeps_the_content_that_earlier_entries_were_linked_with():
    module = _migration()
    assert module.ENTRY in CHAINED.read_text(encoding="utf-8")
    assert module.ENTRY_WITH_NOTES.startswith(module.ENTRY)
