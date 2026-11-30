import importlib.util
from pathlib import Path

import pytest

from app.models import BILLING_PROVIDERS, PAYPAL_ATTEMPT_OUTCOMES, PAYPAL_DETAIL_LENGTH, Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM chart_usage_sends WHERE practice_id = $1',\n"
    "    'DELETE FROM chart_usages WHERE practice_id = $1',\n"
    "END"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0031", VERSIONS / "0031_paypal_monthly_charges.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_migration_follows_0030_and_allows_exactly_the_values_the_models_name():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0031", "0030")
    assert module.PROCESSORS == BILLING_PROVIDERS
    assert (module.OUTCOMES, module.DETAIL_LENGTH) == (PAYPAL_ATTEMPT_OUTCOMES, PAYPAL_DETAIL_LENGTH)
    assert module.DEFAULT_PROCESSOR == "stripe"
    for table in module.NEW_TABLES:
        assert "practice_id" in Base.metadata.tables[table].columns, table


def test_the_practice_purge_removes_the_attempts_items_and_charges_before_the_chart_usage():
    module = _migration()
    body = module.purge_with_paypal_charges(PURGE_BODY)
    order = [
        body.index("DELETE FROM paypal_charge_attempts WHERE practice_id = $1"),
        body.index("DELETE FROM paypal_charge_items WHERE practice_id = $1"),
        body.index("DELETE FROM paypal_charges WHERE practice_id = $1"),
        body.index("DELETE FROM chart_usage_sends WHERE practice_id = $1"),
        body.index("DELETE FROM chart_usages WHERE practice_id = $1"),
    ]
    assert order == sorted(order)
    assert module.purge_without_paypal_charges(body) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_paypal_charges(body)
