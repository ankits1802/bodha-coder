import importlib.util
from pathlib import Path

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0072_provider_message_destination.py"


def test_0072_follows_an_earlier_revision_and_adds_the_columns_the_model_has():
    spec = importlib.util.spec_from_file_location("migration_0072", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.revision == "0072"
    assert list(VERSIONS.glob(f"{module.down_revision}_*.py"))
    columns = Base.metadata.tables[module.MESSAGES].columns
    assert (columns[module.SENT_TO].nullable, columns[module.SENT_TO].type.length) == (True, 320)
    assert (columns[module.RETIRED_AT].nullable, columns[module.RETIRED_AT].type.timezone) == (True, True)
