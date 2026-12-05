import sqlalchemy as sa
from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None

MEMBERSHIPS = "practice_memberships"
PROVIDERS = "providers"
MESSAGES = "provider_messages"
ATTESTATIONS = "provider_attestations"
PROVIDER_ROLE = "provider"
STAFF_ROLES = ("admin", "coder", "cdi", "compliance", "biller", "viewer")
MEMBER_ROLES = (*STAFF_ROLES, PROVIDER_ROLE)
OLD_USER_ROLES = ("hq", *STAFF_ROLES)
NEW_USER_ROLES = (*OLD_USER_ROLES, PROVIDER_ROLE)
OLD_INBOX_KINDS = (
    "provider_answered",
    "level_disagreed",
    "request_expired",
    "mentioned",
    "training_assigned",
    "payment_failed",
    "plan_ending",
    "compliance_returned",
    "join_requested",
    "claim_rejected",
)
NEW_INBOX_KINDS = (*OLD_INBOX_KINDS, "provider_requests")
VIAS = ("link", "account")
LINK = "link"
PROVIDER_LINK = f"(role = '{PROVIDER_ROLE}') = (provider_id IS NOT NULL)"
MESSAGE_LINK = f"(via = '{LINK}') = (token_hash IS NOT NULL)"
SIGNER_LINK = f"(via = '{LINK}') = (user_id IS NULL)"
LIVE_PROVIDER_LINK = "provider_id IS NOT NULL AND ended_at IS NULL"
LIVE_PROVIDER_INDEX = "uq_practice_memberships_live_provider"
PROVIDER_KEY = "uq_providers_id"
PROVIDER_FOREIGN_KEY = "fk_practice_memberships_provider_id_providers"
MESSAGE_WRITE_ONCE = "'id', 'created_at', 'practice_id', 'provider_id', 'kind', 'channel', 'token_hash'"
MESSAGE_WRITE_ONCE_NOW = MESSAGE_WRITE_ONCE + ", 'via'"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
PURGE_ANCHOR = "    'DELETE FROM providers WHERE practice_id = $1',\n"
PURGE_STEP = "    'DELETE FROM practice_memberships WHERE practice_id = $1 AND provider_id IS NOT NULL',\n"
ADD_PROVIDER_TWO_STEP = (
    "UPDATE practices SET mfa_roles = mfa_roles || '[\"provider\"]'::jsonb "
    "WHERE NOT mfa_roles @> '[\"provider\"]'::jsonb"
)
DROP_PROVIDER_TWO_STEP = "UPDATE practices SET mfa_roles = mfa_roles - 'provider'"
ACCOUNT_ROWS = (
    "SELECT (SELECT count(*) FROM practice_memberships WHERE role = 'provider')"
    " + (SELECT count(*) FROM users WHERE role = 'provider')"
    " + (SELECT count(*) FROM provider_messages WHERE via = 'account')"
    " + (SELECT count(*) FROM provider_attestations WHERE via = 'account')"
    " + (SELECT count(*) FROM inbox_items WHERE kind = 'provider_requests')"
)


def allowed(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def purge_with_provider_accounts(definition: str) -> str:
    if definition.count(PURGE_ANCHOR) != 1 or PURGE_STEP in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(PURGE_ANCHOR, PURGE_STEP + PURGE_ANCHOR, 1)


def purge_without_provider_accounts(definition: str) -> str:
    if definition.count(PURGE_STEP) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the provider account step")
    return definition.replace(PURGE_STEP, "", 1)


def upgrade() -> None:
    _roles(MEMBER_ROLES, NEW_USER_ROLES)
    _provider_link()
    _messages_upgrade()
    op.add_column(ATTESTATIONS, sa.Column("via", sa.String(8), nullable=False, server_default=LINK))
    _add_check(ATTESTATIONS, "via_allowed", allowed("via", VIAS))
    op.add_column(ATTESTATIONS, sa.Column("user_id", sa.String(36), nullable=True))
    _add_check(ATTESTATIONS, "signer_link", SIGNER_LINK)
    _replace_check("inbox_items", "kind_allowed", allowed("kind", NEW_INBOX_KINDS))
    _run(ADD_PROVIDER_TWO_STEP)
    _run(purge_with_provider_accounts(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(ACCOUNT_ROWS)):
        raise RuntimeError("provider accounts exist; end and remove them before downgrading")
    _run(purge_without_provider_accounts(_purge_definition()))
    _run(DROP_PROVIDER_TWO_STEP)
    _replace_check("inbox_items", "kind_allowed", allowed("kind", OLD_INBOX_KINDS))
    op.drop_constraint(op.f(f"ck_{ATTESTATIONS}_signer_link"), ATTESTATIONS, type_="check")
    op.drop_column(ATTESTATIONS, "user_id")
    op.drop_constraint(op.f(f"ck_{ATTESTATIONS}_via_allowed"), ATTESTATIONS, type_="check")
    op.drop_column(ATTESTATIONS, "via")
    _messages_downgrade()
    op.drop_index(LIVE_PROVIDER_INDEX, table_name=MEMBERSHIPS)
    op.drop_constraint(op.f(f"ck_{MEMBERSHIPS}_provider_link"), MEMBERSHIPS, type_="check")
    op.drop_constraint(op.f(PROVIDER_FOREIGN_KEY), MEMBERSHIPS, type_="foreignkey")
    op.drop_column(MEMBERSHIPS, "provider_id")
    op.drop_constraint(op.f(PROVIDER_KEY), PROVIDERS, type_="unique")
    _roles(STAFF_ROLES, OLD_USER_ROLES)


def _roles(member_roles: tuple[str, ...], user_roles: tuple[str, ...]) -> None:
    _replace_check(MEMBERSHIPS, "role_allowed", allowed("role", member_roles))
    _replace_check("users", "role_allowed", allowed("role", user_roles))


def _provider_link() -> None:
    op.create_unique_constraint(op.f(PROVIDER_KEY), PROVIDERS, ["id", "practice_id"])
    op.add_column(MEMBERSHIPS, sa.Column("provider_id", sa.String(36), nullable=True))
    op.create_foreign_key(
        op.f(PROVIDER_FOREIGN_KEY), MEMBERSHIPS, PROVIDERS, ["provider_id", "practice_id"], ["id", "practice_id"]
    )
    op.create_check_constraint(op.f(f"ck_{MEMBERSHIPS}_provider_link"), MEMBERSHIPS, PROVIDER_LINK)
    op.create_index(
        LIVE_PROVIDER_INDEX, MEMBERSHIPS, ["provider_id"], unique=True, postgresql_where=sa.text(LIVE_PROVIDER_LINK)
    )


def _messages_upgrade() -> None:
    op.add_column(MESSAGES, sa.Column("via", sa.String(8), nullable=False, server_default=LINK))
    _add_check(MESSAGES, "via_allowed", allowed("via", VIAS))
    op.alter_column(MESSAGES, "token_hash", existing_type=sa.String(64), nullable=True)
    _add_check(MESSAGES, "link_has_token", MESSAGE_LINK)
    _write_once(MESSAGE_WRITE_ONCE_NOW)


def _messages_downgrade() -> None:
    _write_once(MESSAGE_WRITE_ONCE)
    op.drop_constraint(op.f(f"ck_{MESSAGES}_link_has_token"), MESSAGES, type_="check")
    op.alter_column(MESSAGES, "token_hash", existing_type=sa.String(64), nullable=False)
    op.drop_constraint(op.f(f"ck_{MESSAGES}_via_allowed"), MESSAGES, type_="check")
    op.drop_column(MESSAGES, "via")


def _add_check(table: str, name: str, condition: str) -> None:
    op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, condition)


def _replace_check(table: str, name: str, condition: str) -> None:
    op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, condition)


def _write_once(columns: str) -> None:
    _run(f"DROP TRIGGER bodha_write_once ON {MESSAGES}")
    _run(
        f"CREATE TRIGGER bodha_write_once BEFORE UPDATE ON {MESSAGES} FOR EACH ROW "
        f"EXECUTE FUNCTION bodha_write_once({columns})"
    )


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def _purge_definition() -> str:
    query = sa.text("SELECT pg_get_functiondef(CAST(:name AS regprocedure))")
    return op.get_bind().scalar(query, {"name": PURGE_FUNCTION})
