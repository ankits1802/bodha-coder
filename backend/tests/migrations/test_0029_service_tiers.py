import importlib.util
from pathlib import Path

from app.models import MAX_CHART_RATE_CENTS, SERVICE_TIERS

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0029", VERSIONS / "0029_service_tiers.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_existing_practices_keep_every_check_by_starting_on_the_complete_tier():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0029", "0028")
    assert module.EXISTING_TIER == "complete"
    assert module.TIERS == SERVICE_TIERS
    assert module.MAX_RATE_CENTS == MAX_CHART_RATE_CENTS
