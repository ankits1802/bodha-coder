import importlib.util
from pathlib import Path

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def test_0074_adds_the_payer_the_model_has_and_leaves_rows_the_running_code_writes_valid():
    path = VERSIONS / "0074_chart_usage_organization.py"
    spec = importlib.util.spec_from_file_location("migration_0074", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.revision == "0074"
    assert list(VERSIONS.glob(f"{module.down_revision}_*.py"))
    table = Base.metadata.tables[module.USAGES]
    column = table.columns[module.PAYER]
    [key] = column.foreign_keys
    assert (column.nullable, column.type.length, key.target_fullname) == (True, 36, "organizations.id")
    assert key.constraint.name == module.PAYER_KEY
    assert module.PAYER_INDEX in {index.name for index in table.indexes}
