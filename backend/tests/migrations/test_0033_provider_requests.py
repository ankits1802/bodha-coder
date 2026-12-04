import importlib.util
from pathlib import Path

import pytest

from app.models import Base
from app.models.provider_requests import (
    DEVICE_ADDRESS_LENGTH,
    DEVICE_AGENT_LENGTH,
    MESSAGE_KINDS,
    MESSAGE_ROLES,
    REQUEST_CHANNELS,
)

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM note_texts WHERE note_id IN (SELECT id FROM notes WHERE practice_id = $1)',\n"
    "    'DELETE FROM addendum_requests WHERE practice_id = $1',\n"
    "    'DELETE FROM providers WHERE practice_id = $1',\n"
    "END"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0033", VERSIONS / "0033_provider_requests.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_migration_follows_0032_and_allows_exactly_the_values_the_models_name():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0033", "0032")
    assert (module.KINDS, module.ROLES, module.CHANNELS) == (MESSAGE_KINDS, MESSAGE_ROLES, REQUEST_CHANNELS)
    assert (module.AGENT_LENGTH, module.ADDRESS_LENGTH) == (DEVICE_AGENT_LENGTH, DEVICE_ADDRESS_LENGTH)
    for table in module.NEW_TABLES:
        assert "practice_id" in Base.metadata.tables[table].columns, table
    requests = Base.metadata.tables["addendum_requests"].columns
    assert {"token_hash", "remind_at", "code_hash"}.isdisjoint(requests.keys())
    assert set(module.NEW_MOMENTS) <= set(requests.keys())


def test_the_practice_purge_removes_drafts_links_messages_and_devices_before_the_requests_and_providers():
    module = _migration()
    body = module.purge_with_provider_messages(PURGE_BODY)
    order = [
        body.index("DELETE FROM addendum_drafts WHERE practice_id = $1"),
        body.index("DELETE FROM provider_message_requests WHERE practice_id = $1"),
        body.index("DELETE FROM provider_messages WHERE practice_id = $1"),
        body.index("DELETE FROM provider_devices WHERE practice_id = $1"),
        body.index("DELETE FROM addendum_requests WHERE practice_id = $1"),
        body.index("DELETE FROM providers WHERE practice_id = $1"),
    ]
    assert order == sorted(order)
    assert module.purge_without_provider_messages(body) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_provider_messages(body)
