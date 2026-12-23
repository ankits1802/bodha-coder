import importlib.util
from pathlib import Path

import pytest

from app.models import INBOX_KINDS, PRACTICE_MEMBER_ROLES, ROLES, Base
from app.models.accounts import STAFF_MEMBER_ROLES

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM batches WHERE practice_id = $1',\n"
    "    'DELETE FROM providers WHERE practice_id = $1',\n"
    "    'DELETE FROM practice_memberships WHERE practice_id = $1',\n"
    "END"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0036", VERSIONS / "0036_provider_accounts.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0036_follows_0035_and_names_the_roles_and_kinds_the_models_name():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0036", "0035")
    assert module.STAFF_ROLES == STAFF_MEMBER_ROLES == ("admin", "coder", "cdi", "compliance", "biller", "viewer")
    assert module.MEMBER_ROLES == PRACTICE_MEMBER_ROLES
    assert module.NEW_USER_ROLES == ROLES
    assert INBOX_KINDS[: len(module.NEW_INBOX_KINDS)] == module.NEW_INBOX_KINDS
    assert module.NEW_INBOX_KINDS[:-1] == module.OLD_INBOX_KINDS


def test_the_models_link_a_provider_membership_and_mark_how_a_provider_answered():
    memberships = Base.metadata.tables["practice_memberships"]
    messages = Base.metadata.tables["provider_messages"]
    attestations = Base.metadata.tables["provider_attestations"]
    assert "provider_id" in memberships.c and memberships.c.provider_id.nullable
    assert messages.c.token_hash.nullable and "via" in messages.c
    assert "via" in attestations.c and attestations.c.user_id.nullable
    linked = {key.column.table.name for key in memberships.c.provider_id.foreign_keys}
    assert linked == {"providers"}


def test_the_purge_ends_provider_links_before_it_deletes_the_providers_and_the_downgrade_undoes_it():
    module = _migration()
    upgraded = module.purge_with_provider_accounts(PURGE_BODY)
    assert upgraded.index("provider_id IS NOT NULL") < upgraded.index("DELETE FROM providers")
    assert module.purge_without_provider_accounts(upgraded) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_provider_accounts(upgraded)
    with pytest.raises(RuntimeError):
        module.purge_without_provider_accounts(PURGE_BODY)
