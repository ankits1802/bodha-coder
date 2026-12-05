import importlib.util
from pathlib import Path

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0034", VERSIONS / "0034_provider_removal.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0034_follows_0033_and_matches_the_model():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0034", "0033")
    providers = Base.metadata.tables["providers"]
    assert "removed_at" in providers.c and providers.c.removed_at.nullable
    names = {constraint.name for constraint in providers.constraints}
    assert module.REMOVED_INACTIVE in names
