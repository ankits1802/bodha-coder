import sqlalchemy as sa
from alembic import op

revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None

TABLE = "drive_connections"
ID_LENGTH = 36
SCOPE_LENGTH = 300
EMAIL_LENGTH = 320
SUBJECT_LENGTH = 128
REASON_LENGTH = 16
REVOKE_REASONS = ("disconnected", "replaced", "refused")
LIVE = "revoked_at IS NULL"
LIVE_INDEX = "uq_drive_connections_live"
SUBJECT_INDEX = "ix_drive_connections_subject"
RUNTIME_ROLE = "bodha_runtime"
NOW = sa.text("clock_timestamp()")
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
WRITTEN_ONCE = ("id", "created_at", "practice_id", "user_id", "scope", "google_email", "google_subject")
UPDATES = ("sealed_refresh_token", "last_used_at", "revoked_at", "revoked_reason")
TRIGGERS = ("bodha_stamp", "bodha_no_delete", "bodha_write_once", "bodha_no_truncate")
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
NOTES_ANCHOR = "    'DELETE FROM notes WHERE practice_id = $1',\n"
DRIVE_STEP = f"    'DELETE FROM {TABLE} WHERE practice_id = $1',\n"
KEPT_DATA = f"SELECT count(*) FROM {TABLE}"
DOWNGRADE_REFUSED = "Google Drive connections exist; 0053 is not downgraded"


def allowed(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IS NULL OR {column} IN ({listed})"


def purge_with_drive(definition: str) -> str:
    if definition.count(NOTES_ANCHOR) != 1 or DRIVE_STEP in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(NOTES_ANCHOR, DRIVE_STEP + NOTES_ANCHOR, 1)


def purge_without_drive(definition: str) -> str:
    if definition.count(DRIVE_STEP) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the Google Drive step")
    return definition.replace(DRIVE_STEP, "", 1)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def _purge_definition() -> str:
    query = sa.text("SELECT pg_get_functiondef(CAST(:name AS regprocedure))")
    return op.get_bind().scalar(query, {"name": PURGE_FUNCTION})


def _runtime_role_exists() -> bool:
    found = op.get_bind().scalar(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": RUNTIME_ROLE})
    return bool(found)


def _key(column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=op.f(f"fk_{TABLE}_{column}_{target}"))


def _when(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def _create_table() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.String(ID_LENGTH), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("practice_id", sa.String(ID_LENGTH), nullable=False),
        sa.Column("user_id", sa.String(ID_LENGTH), nullable=False),
        sa.Column("sealed_refresh_token", sa.Text(), nullable=True),
        sa.Column("scope", sa.String(SCOPE_LENGTH), nullable=False),
        sa.Column("google_email", sa.String(EMAIL_LENGTH), nullable=False),
        sa.Column("google_subject", sa.String(SUBJECT_LENGTH), nullable=False),
        _when("last_used_at"),
        _when("revoked_at"),
        sa.Column("revoked_reason", sa.String(REASON_LENGTH), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{TABLE}")),
        _key("practice_id", "practices"),
        _key("user_id", "users"),
        sa.CheckConstraint(f"({LIVE}) = (sealed_refresh_token IS NOT NULL)", name=op.f(f"ck_{TABLE}_token_while_live")),
        sa.CheckConstraint(f"({LIVE}) = (revoked_reason IS NULL)", name=op.f(f"ck_{TABLE}_revoked_with_reason")),
        sa.CheckConstraint(allowed("revoked_reason", REVOKE_REASONS), name=op.f(f"ck_{TABLE}_revoked_reason_allowed")),
    )
    op.create_index(LIVE_INDEX, TABLE, ["practice_id", "user_id"], unique=True, postgresql_where=sa.text(LIVE))
    op.create_index(SUBJECT_INDEX, TABLE, ["google_subject"])


def _trigger(name: str, timing: str, function: str) -> None:
    _run(f"CREATE TRIGGER {name} {timing} ON {TABLE} FOR EACH ROW EXECUTE FUNCTION {function}")


def _protect() -> None:
    guarded = ", ".join(f"'{column}'" for column in WRITTEN_ONCE)
    _trigger("bodha_stamp", "BEFORE INSERT", "bodha_stamp('created_at')")
    _trigger("bodha_no_delete", "BEFORE DELETE", "bodha_reject_change()")
    _trigger("bodha_write_once", "BEFORE UPDATE", f"bodha_write_once({guarded})")
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {TABLE} EXECUTE FUNCTION bodha_reject_change()")


def _grant() -> None:
    if not _runtime_role_exists():
        return
    _run(f"GRANT SELECT, INSERT ON {TABLE} TO {RUNTIME_ROLE}")
    _run(f"GRANT UPDATE ({', '.join(UPDATES)}) ON {TABLE} TO {RUNTIME_ROLE}")


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _create_table()
    _protect()
    _grant()
    _run(purge_with_drive(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(LOCK_TIMEOUT)
    _run(purge_without_drive(_purge_definition()))
    for trigger in TRIGGERS:
        _run(f"DROP TRIGGER {trigger} ON {TABLE}")
    op.drop_table(TABLE)
