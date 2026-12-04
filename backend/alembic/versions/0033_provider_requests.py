import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

REQUESTS = "addendum_requests"
MESSAGES = "provider_messages"
MESSAGE_REQUESTS = "provider_message_requests"
DEVICES = "provider_devices"
DRAFTS = "addendum_drafts"
NEW_TABLES = (MESSAGES, MESSAGE_REQUESTS, DEVICES, DRAFTS)
RUNTIME_ROLE = "bodha_runtime"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
NOW = sa.text("clock_timestamp()")
KINDS = ("asked", "reminder")
ROLES = ("asked", "reminder", "withdrawn")
CHANNELS = ("email", "sms")
AGENT_LENGTH = 300
ADDRESS_LENGTH = 64
NEW_MOMENTS = ("notify_at", "link_opened_at", "verified_at", "extended_at", "cancelled_at")
MOVED_CODE_COLUMNS = ("code_hash", "code_expires_at", "code_attempts")
REQUEST_WRITE_ONCE = (
    "'id', 'created_at', 'practice_id', 'note_id', 'analysis_id', 'provider_id', 'questions', 'sent_by', "
    "'answers', 'addendum_text', 'answered_at', 'purpose', 'approved_claim_id'"
)
REQUEST_WRITE_ONCE_NOW = REQUEST_WRITE_ONCE + ", 'built_text', 'notify_at'"
MESSAGE_WRITE_ONCE = "'id', 'created_at', 'practice_id', 'provider_id', 'kind', 'channel', 'token_hash'"
DEVICE_WRITE_ONCE = "'id', 'created_at', 'practice_id', 'provider_id', 'token_hash', 'expires_at', 'ip', 'user_agent'"
PURGE_ANCHOR = "    'DELETE FROM addendum_requests WHERE practice_id = $1',\n"
PURGE_STEPS = (
    "    'DELETE FROM addendum_drafts WHERE practice_id = $1',\n"
    "    'DELETE FROM provider_message_requests WHERE practice_id = $1',\n"
    "    'DELETE FROM provider_messages WHERE practice_id = $1',\n"
    "    'DELETE FROM provider_devices WHERE practice_id = $1',\n"
)
LEGACY_MESSAGES = (
    f"INSERT INTO {MESSAGES} (id, created_at, practice_id, provider_id, kind, channel, token_hash, code_hash, "
    "code_expires_at, code_attempts) SELECT id, created_at, practice_id, provider_id, 'asked', channel, token_hash, "
    f"code_hash, code_expires_at, COALESCE(code_attempts, 0) FROM {REQUESTS}"
)
LEGACY_LINKS = (
    f"INSERT INTO {MESSAGE_REQUESTS} (id, created_at, practice_id, message_id, request_id, role) "
    f"SELECT id, created_at, practice_id, id, id, 'asked' FROM {REQUESTS}"
)
NEW_DATA = (
    f"SELECT (SELECT count(*) FROM {MESSAGES} WHERE id NOT IN (SELECT id FROM {REQUESTS})) "
    f"+ (SELECT count(*) FROM {DEVICES}) + (SELECT count(*) FROM {DRAFTS}) "
    f"+ (SELECT count(*) FROM {REQUESTS} WHERE id NOT IN (SELECT id FROM {MESSAGES}))"
)
RESTORED_LINKS = (
    f"UPDATE {REQUESTS} SET token_hash = m.token_hash, code_hash = m.code_hash, "
    f"code_expires_at = m.code_expires_at, code_attempts = m.code_attempts FROM {MESSAGES} m "
    f"WHERE m.id = {REQUESTS}.id"
)


def purge_with_provider_messages(definition: str) -> str:
    if definition.count(PURGE_ANCHOR) != 1 or PURGE_STEPS in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(PURGE_ANCHOR, PURGE_STEPS + PURGE_ANCHOR, 1)


def purge_without_provider_messages(definition: str) -> str:
    if definition.count(PURGE_STEPS) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the provider message steps")
    return definition.replace(PURGE_STEPS, "", 1)


def allowed(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def _purge_definition() -> str:
    query = sa.text("SELECT pg_get_functiondef(CAST(:name AS regprocedure))")
    return op.get_bind().scalar(query, {"name": PURGE_FUNCTION})


def _runtime_role_exists() -> bool:
    found = op.get_bind().scalar(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": RUNTIME_ROLE})
    return bool(found)


def _owned(table: str) -> list[sa.SchemaItem]:
    return [
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("practice_id", sa.String(36), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(["practice_id"], ["practices.id"], name=op.f(f"fk_{table}_practice_id_practices")),
    ]


def _provider_link(table: str) -> list[sa.SchemaItem]:
    return [
        sa.Column("provider_id", sa.String(36), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["providers.id"], name=op.f(f"fk_{table}_provider_id_providers")),
    ]


def _check(table: str, name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_{table}_{name}"))


def _create_messages() -> None:
    op.create_table(
        MESSAGES,
        *_owned(MESSAGES),
        *_provider_link(MESSAGES),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("channel", sa.String(8), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("code_hash", sa.String(64), nullable=True),
        sa.Column("code_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("code_attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.UniqueConstraint("token_hash", name=op.f(f"uq_{MESSAGES}_token_hash")),
        _check(MESSAGES, "kind_allowed", allowed("kind", KINDS)),
        _check(MESSAGES, "channel_allowed", allowed("channel", CHANNELS)),
    )
    op.create_index("ix_provider_messages_provider", MESSAGES, ["provider_id", "practice_id", "created_at"])


def _create_message_requests() -> None:
    op.create_table(
        MESSAGE_REQUESTS,
        *_owned(MESSAGE_REQUESTS),
        sa.Column("message_id", sa.String(36), nullable=False),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("role", sa.String(12), nullable=False),
        sa.ForeignKeyConstraint(
            ["message_id"], [f"{MESSAGES}.id"], name=op.f(f"fk_{MESSAGE_REQUESTS}_message_id_{MESSAGES}")
        ),
        sa.ForeignKeyConstraint(
            ["request_id"], [f"{REQUESTS}.id"], name=op.f(f"fk_{MESSAGE_REQUESTS}_request_id_{REQUESTS}")
        ),
        sa.UniqueConstraint("message_id", "request_id", name=op.f(f"uq_{MESSAGE_REQUESTS}_message_id")),
        _check(MESSAGE_REQUESTS, "role_allowed", allowed("role", ROLES)),
    )
    op.create_index("ix_provider_message_requests_request", MESSAGE_REQUESTS, ["request_id", "created_at"])


def _create_devices() -> None:
    op.create_table(
        DEVICES,
        *_owned(DEVICES),
        *_provider_link(DEVICES),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip", sa.String(ADDRESS_LENGTH), nullable=True),
        sa.Column("user_agent", sa.String(AGENT_LENGTH), nullable=True),
        sa.UniqueConstraint("token_hash", name=op.f(f"uq_{DEVICES}_token_hash")),
    )
    op.create_index("ix_provider_devices_provider", DEVICES, ["provider_id", "practice_id"])


def _create_drafts() -> None:
    op.create_table(
        DRAFTS,
        *_owned(DRAFTS),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("answers", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("wording", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["request_id"], [f"{REQUESTS}.id"], name=op.f(f"fk_{DRAFTS}_request_id_{REQUESTS}")),
        sa.UniqueConstraint("request_id", name=op.f(f"uq_{DRAFTS}_request_id")),
    )


def _write_once(table: str, columns: str) -> None:
    _run(
        f"CREATE TRIGGER bodha_write_once BEFORE UPDATE ON {table} FOR EACH ROW "
        f"EXECUTE FUNCTION bodha_write_once({columns})"
    )


def _stamped(table: str) -> None:
    _run(f"CREATE TRIGGER bodha_stamp BEFORE INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION bodha_stamp('created_at')")
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {table} EXECUTE FUNCTION bodha_reject_change()")


def _protect_new_tables() -> None:
    _write_once(MESSAGES, MESSAGE_WRITE_ONCE)
    _stamped(MESSAGES)
    _run(
        f"CREATE TRIGGER bodha_append_only BEFORE UPDATE OR DELETE ON {MESSAGE_REQUESTS} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()"
    )
    _stamped(MESSAGE_REQUESTS)
    _write_once(DEVICES, DEVICE_WRITE_ONCE)
    _stamped(DEVICES)


def _change_requests() -> None:
    op.add_column(REQUESTS, sa.Column("built_text", sa.Text(), nullable=True))
    for column in NEW_MOMENTS:
        op.add_column(REQUESTS, sa.Column(column, sa.DateTime(timezone=True), nullable=True))
    _run(f"UPDATE {REQUESTS} SET notify_at = created_at")
    _run(f"DROP TRIGGER bodha_write_once ON {REQUESTS}")
    _write_once(REQUESTS, REQUEST_WRITE_ONCE_NOW)


def _grant_runtime() -> None:
    if not _runtime_role_exists():
        return
    _run(f"GRANT SELECT, INSERT, UPDATE ON {MESSAGES}, {DEVICES} TO {RUNTIME_ROLE}")
    _run(f"GRANT SELECT, INSERT ON {MESSAGE_REQUESTS} TO {RUNTIME_ROLE}")
    _run(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {DRAFTS} TO {RUNTIME_ROLE}")


def upgrade() -> None:
    _create_messages()
    _create_message_requests()
    _create_devices()
    _create_drafts()
    _run(LEGACY_MESSAGES)
    _run(LEGACY_LINKS)
    _change_requests()
    for column in (*MOVED_CODE_COLUMNS, "remind_at", "token_hash"):
        op.drop_column(REQUESTS, column)
    op.add_column(
        "users",
        sa.Column("notify_request_updates", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    _protect_new_tables()
    _grant_runtime()
    _run(purge_with_provider_messages(_purge_definition()))


def _restore_request_columns() -> None:
    op.add_column(REQUESTS, sa.Column("token_hash", sa.String(64), nullable=True))
    op.add_column(REQUESTS, sa.Column("code_hash", sa.String(64), nullable=True))
    op.add_column(REQUESTS, sa.Column("code_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(REQUESTS, sa.Column("code_attempts", sa.Integer(), nullable=False, server_default=sa.text("0")))
    op.add_column(REQUESTS, sa.Column("remind_at", sa.DateTime(timezone=True), nullable=True))
    _run(RESTORED_LINKS)
    op.alter_column(REQUESTS, "token_hash", nullable=False)
    op.create_unique_constraint(op.f(f"uq_{REQUESTS}_token_hash"), REQUESTS, ["token_hash"])


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(NEW_DATA)):
        raise RuntimeError("provider messages, devices or drafts exist; the earlier schema cannot hold them")
    _run(purge_without_provider_messages(_purge_definition()))
    _run(f"DROP TRIGGER bodha_write_once ON {REQUESTS}")
    _write_once(REQUESTS, REQUEST_WRITE_ONCE)
    _restore_request_columns()
    op.drop_column("users", "notify_request_updates")
    op.drop_column(REQUESTS, "built_text")
    for column in NEW_MOMENTS:
        op.drop_column(REQUESTS, column)
    op.drop_table(DRAFTS)
    op.drop_index("ix_provider_devices_provider", table_name=DEVICES)
    op.drop_table(DEVICES)
    op.drop_index("ix_provider_message_requests_request", table_name=MESSAGE_REQUESTS)
    op.drop_table(MESSAGE_REQUESTS)
    op.drop_index("ix_provider_messages_provider", table_name=MESSAGES)
    op.drop_table(MESSAGES)
