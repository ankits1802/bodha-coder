import importlib.util
from pathlib import Path

from sqlalchemy import Date

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0069_organization_pays_until.py"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0069", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0069_follows_an_earlier_revision_and_adds_the_column_the_model_has():
    module = _migration()
    assert module.revision == "0069"
    assert list(VERSIONS.glob(f"{module.down_revision}_*.py"))
    column = Base.metadata.tables[module.PRACTICES].columns[module.PAYS_UNTIL]
    assert (column.nullable, isinstance(column.type, Date)) == (True, True)
