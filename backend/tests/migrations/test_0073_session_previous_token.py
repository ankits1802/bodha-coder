import importlib.util
from pathlib import Path

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0073_session_previous_token.py"


def test_0073_follows_an_earlier_revision_and_adds_the_columns_and_index_the_model_has():
    spec = importlib.util.spec_from_file_location("migration_0073", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.revision == "0073"
    assert list(VERSIONS.glob(f"{module.down_revision}_*.py"))
    table = Base.metadata.tables[module.SESSIONS]
    previous, rotated = table.columns[module.PREVIOUS_HASH], table.columns[module.ROTATED_AT]
    assert (previous.nullable, previous.type.length) == (True, 64)
    assert (rotated.nullable, rotated.type.timezone) == (True, True)
    assert module.PREVIOUS_INDEX in {index.name for index in table.indexes}
