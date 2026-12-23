import importlib.util
from pathlib import Path

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def test_0083_follows_0082_and_adds_the_column_the_model_has_empty_for_earlier_sessions():
    path = VERSIONS / "0083_session_two_step_passed.py"
    spec = importlib.util.spec_from_file_location("migration_0083", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    column = Base.metadata.tables[module.SESSIONS].columns[module.TWO_STEP_PASSED]

    assert (module.revision, module.down_revision) == ("0083", "0082")
    assert (column.nullable, column.default, column.server_default) == (True, None, None)
