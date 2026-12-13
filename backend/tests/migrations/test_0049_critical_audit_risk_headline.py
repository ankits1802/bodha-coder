import importlib.util
from pathlib import Path

from app.services.findings import Finding
from app.services.routing import place

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0049_critical_audit_risk_headline.py"
CRITICAL = Finding("audit_risk", "risk-1", "info", "Cloned note", "", severity="Critical", default_choice="keep")


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0049", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0049_follows_0048_and_renames_only_the_audit_risk_headline_to_what_placement_writes_now():
    module = _migration()
    placed = place([CRITICAL], flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)
    assert (module.revision, module.down_revision) == ("0049", "0048")
    assert (placed.reason, placed.headline) == (module.AUDIT_RISK_REASON, module.NEW_HEADLINE)
    assert module.RENAME.format(new=module.NEW_HEADLINE, old=module.OLD_HEADLINE) == (
        "UPDATE notes SET headline = 'Critical audit risk' "
        "WHERE lane_reason = 'audit_risk' AND headline = 'High audit risk'"
    )
    assert module.LOCK_TIMEOUT == "SET LOCAL lock_timeout = '30s'"
