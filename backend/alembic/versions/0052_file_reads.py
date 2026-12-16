import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None

READS = "file_reads"
RUNTIME_ROLE = "bodha_runtime"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
NOW = sa.text("clock_timestamp()")
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
TRIGGERS = ("bodha_append_only", "bodha_stamp", "bodha_no_truncate")
ID_LENGTH = 36
DIGEST_LENGTH = 64
VERSION_LENGTH = 16
MODEL_LENGTH = 60
PURGE_ANCHOR = "    'DELETE FROM notes WHERE practice_id = $1',\n"
PURGE_STEP = f"    'DELETE FROM {READS} WHERE practice_id = $1',\n"
KEPT_DATA = f"SELECT count(*) FROM {READS}"
DOWNGRADE_REFUSED = "files have been read into file_reads; 0052 is not downgraded"


def purge_with_file_reads(definition: str) -> str:
    if definition.count(PURGE_ANCHOR) != 1 or PURGE_STEP in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(PURGE_ANCHOR, PURGE_STEP + PURGE_ANCHOR, 1)


def purge_without_file_reads(definition: str) -> str:
    if definition.count(PURGE_STEP) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the file read step")
    return definition.replace(PURGE_STEP, "", 1)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def _purge_definition() -> str:
    query = sa.text("SELECT pg_get_functiondef(CAST(:name AS regprocedure))")
    return op.get_bind().scalar(query, {"name": PURGE_FUNCTION})


def _runtime_role_exists() -> bool:
    found = op.get_bind().scalar(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": RUNTIME_ROLE})
    return bool(found)


def _create_reads() -> None:
    op.create_table(
        READS,
        sa.Column("id", sa.String(ID_LENGTH), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("practice_id", sa.String(ID_LENGTH), nullable=False),
        sa.Column("file_sha256", sa.String(DIGEST_LENGTH), nullable=False),
        sa.Column("request_sha256", sa.String(DIGEST_LENGTH), nullable=False),
        sa.Column("prompt_version", sa.String(VERSION_LENGTH), nullable=False),
        sa.Column("model", sa.String(MODEL_LENGTH), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_microusd", sa.BigInteger(), nullable=True),
        sa.Column("price_snapshot", JSONB(), nullable=True),
        sa.Column("answer", JSONB(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{READS}")),
        sa.ForeignKeyConstraint(["practice_id"], ["practices.id"], name=op.f(f"fk_{READS}_practice_id_practices")),
    )
    op.create_index("ix_file_reads_request", READS, ["practice_id", "request_sha256"])
    op.create_index("ix_file_reads_file", READS, ["practice_id", "file_sha256", "created_at"])
    op.create_index("ix_file_reads_created", READS, ["created_at"])


def _protect() -> None:
    _run(
        f"CREATE TRIGGER bodha_append_only BEFORE UPDATE OR DELETE ON {READS} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()"
    )
    _run(f"CREATE TRIGGER bodha_stamp BEFORE INSERT ON {READS} FOR EACH ROW EXECUTE FUNCTION bodha_stamp('created_at')")
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {READS} EXECUTE FUNCTION bodha_reject_change()")


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _create_reads()
    _protect()
    if _runtime_role_exists():
        _run(f"GRANT SELECT, INSERT ON {READS} TO {RUNTIME_ROLE}")
    _run(purge_with_file_reads(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(LOCK_TIMEOUT)
    _run(purge_without_file_reads(_purge_definition()))
    for trigger in TRIGGERS:
        _run(f"DROP TRIGGER {trigger} ON {READS}")
    op.drop_table(READS)
