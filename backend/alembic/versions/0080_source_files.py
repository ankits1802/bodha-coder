import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0080"
down_revision = "0079"
branch_labels = None
depends_on = None

FILES, READS, SPLITS, PARTS, NOTES = "source_files", "source_reads", "source_splits", "source_parts", "source_notes"
LEDGERS = (SPLITS, PARTS, NOTES)
CHANNELS = ("upload", "email", "folder", "ehr")
KINDS = ("pdf", "word")
STATES = ("reading", "waiting", "splitting", "placing", "split", "whole", "removed", "failed")
READ_STATUSES = ("queued", "running", "answered", "failed")
REASONS = ("bodha", "person", "changed", "undone", "whole")
PART_KINDS = ("note", "left_out")
OUTCOMES = ("note", "already_uploaded", "same_visit", "not_this_provider", "outside_codes", "removed")
WIDENED = {
    "ehr_documents": (("accepted", "duplicate", "refused"), ("accepted", "duplicate", "refused", "held")),
    "intake_messages": (("accepted", "refused", "test"), ("accepted", "refused", "test", "held")),
}
READ_UPDATES = (
    "status",
    "requested_at",
    "attempts",
    "refusals",
    "started_at",
    "finished_at",
    "error",
    "model",
    "prompt_version",
    "input_tokens",
    "output_tokens",
    "cost_microusd",
    "price_snapshot",
    "answer",
)
RUNTIME_ROLE = "bodha_runtime"
NOW = sa.text("clock_timestamp()")
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
PURGE_ANCHOR = "    'DELETE FROM file_reads WHERE practice_id = $1',\n"
PURGE_STEPS = "".join(
    f"    'DELETE FROM {table} WHERE practice_id = $1',\n" for table in (NOTES, PARTS, SPLITS, READS, FILES)
)
KEPT_DATA = (
    f"SELECT (SELECT count(*) FROM {FILES}) + (SELECT count(*) FROM ehr_documents WHERE outcome = 'held') "
    "+ (SELECT count(*) FROM intake_messages WHERE outcome = 'held')"
)
DOWNGRADE_REFUSED = "files that hold several notes are stored; 0080 is not downgraded"


def purge_with_sources(definition: str) -> str:
    if definition.count(PURGE_ANCHOR) != 1 or PURGE_STEPS in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(PURGE_ANCHOR, PURGE_STEPS + PURGE_ANCHOR, 1)


def purge_without_sources(definition: str) -> str:
    if definition.count(PURGE_STEPS) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the source file steps")
    return definition.replace(PURGE_STEPS, "", 1)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def _purge_definition() -> str:
    query = sa.text("SELECT pg_get_functiondef(CAST(:name AS regprocedure))")
    return op.get_bind().scalar(query, {"name": PURGE_FUNCTION})


def _runtime_role_exists() -> bool:
    found = op.get_bind().scalar(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": RUNTIME_ROLE})
    return bool(found)


def _id(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(36), nullable=nullable)


def _text(name: str, length: int, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(length), nullable=nullable)


def _number(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.Integer(), nullable=nullable)


def _when(name: str, *, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _stamped() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW)


def _key(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=op.f(f"fk_{table}_{column}_{target}"))


def _primary(table: str) -> sa.PrimaryKeyConstraint:
    return sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}"))


def _check(table: str, name: str, rule: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(rule, name=op.f(f"ck_{table}_{name}"))


def _allowed(table: str, column: str, values: tuple[str, ...]) -> sa.CheckConstraint:
    listed = ", ".join(f"'{value}'" for value in values)
    return _check(table, f"{column}_allowed", f"{column} IN ({listed})")


def _create_files() -> None:
    op.create_table(
        FILES,
        _id("id"),
        _when("created_at", nullable=False),
        _id("practice_id"),
        _id("project_id", nullable=True),
        _id("upload_run_id", nullable=True),
        _id("uploaded_by", nullable=True),
        _text("channel", 8),
        _text("file_name", 300),
        _text("kind", 8),
        _text("sha256", 64),
        _number("size_bytes"),
        _number("pages"),
        _text("state", 10),
        _text("error", 300, nullable=True),
        _primary(FILES),
        _key(FILES, "practice_id", "practices"),
        _key(FILES, "project_id", "audit_projects"),
        _key(FILES, "upload_run_id", "upload_runs"),
        _key(FILES, "uploaded_by", "users"),
        _allowed(FILES, "channel", CHANNELS),
        _allowed(FILES, "kind", KINDS),
        _allowed(FILES, "state", STATES),
        _check(FILES, "has_pages", "pages > 0"),
    )
    op.create_index(
        "uq_source_files_practice_project_sha256",
        FILES,
        ["practice_id", "project_id", "sha256"],
        unique=True,
        postgresql_where=sa.text("state <> 'removed'"),
        postgresql_nulls_not_distinct=True,
    )
    op.create_index("ix_source_files_practice_state", FILES, ["practice_id", "state", "created_at"])
    for column in ("project_id", "upload_run_id", "uploaded_by"):
        op.create_index(f"ix_source_files_{column}", FILES, [column])


def _create_reads() -> None:
    op.create_table(
        READS,
        _id("id"),
        _when("created_at", nullable=False),
        _id("practice_id"),
        _id("source_id"),
        _text("status", 10),
        _when("requested_at", nullable=False),
        _number("attempts"),
        _number("refusals"),
        _when("started_at"),
        _when("finished_at"),
        _text("error", 300, nullable=True),
        _text("model", 60, nullable=True),
        _text("prompt_version", 20, nullable=True),
        _number("input_tokens", nullable=True),
        _number("output_tokens", nullable=True),
        sa.Column("cost_microusd", sa.BigInteger(), nullable=True),
        sa.Column("price_snapshot", JSONB(), nullable=True),
        sa.Column("answer", JSONB(), nullable=True),
        _primary(READS),
        _key(READS, "practice_id", "practices"),
        _key(READS, "source_id", FILES),
        _allowed(READS, "status", READ_STATUSES),
    )
    op.create_index("ix_source_reads_queue", READS, ["status", "requested_at"])
    op.create_index("ix_source_reads_source", READS, ["source_id", "created_at"])
    op.create_index("ix_source_reads_practice_id", READS, ["practice_id"])


def _create_splits() -> None:
    op.create_table(
        SPLITS,
        _id("id"),
        _stamped(),
        _id("practice_id"),
        _id("source_id"),
        _number("revision"),
        _text("reason", 8),
        sa.Column("notes", JSONB(), nullable=False),
        _id("actor_id", nullable=True),
        _primary(SPLITS),
        _key(SPLITS, "practice_id", "practices"),
        _key(SPLITS, "source_id", FILES),
        _key(SPLITS, "actor_id", "users"),
        sa.UniqueConstraint("source_id", "revision", name="uq_source_splits_source_revision"),
        _allowed(SPLITS, "reason", REASONS),
    )
    for column in ("practice_id", "actor_id"):
        op.create_index(f"ix_source_splits_{column}", SPLITS, [column])


def _create_parts() -> None:
    op.create_table(
        PARTS,
        _id("id"),
        _stamped(),
        _id("practice_id"),
        _id("split_id"),
        _number("position"),
        _text("kind", 8),
        sa.Column("pages", JSONB(), nullable=False),
        _text("file_key", 300, nullable=True),
        _text("sha256", 64, nullable=True),
        _primary(PARTS),
        _key(PARTS, "practice_id", "practices"),
        _key(PARTS, "split_id", SPLITS),
        sa.UniqueConstraint("split_id", "position", name="uq_source_parts_split_position"),
        _allowed(PARTS, "kind", PART_KINDS),
        _check(PARTS, "file_for_notes", "(kind = 'note') = (file_key IS NOT NULL AND sha256 IS NOT NULL)"),
    )
    op.create_index("ix_source_parts_practice_id", PARTS, ["practice_id"])


def _create_notes() -> None:
    op.create_table(
        NOTES,
        _id("id"),
        _stamped(),
        _id("practice_id"),
        _id("part_id"),
        _text("outcome", 20),
        _id("note_id", nullable=True),
        _primary(NOTES),
        _key(NOTES, "practice_id", "practices"),
        _key(NOTES, "part_id", PARTS),
        _key(NOTES, "note_id", "notes"),
        sa.UniqueConstraint("part_id", name="uq_source_notes_part"),
        _allowed(NOTES, "outcome", OUTCOMES),
        _check(NOTES, "note_when_made", "outcome <> 'note' OR note_id IS NOT NULL"),
    )
    for column in ("note_id", "practice_id"):
        op.create_index(f"ix_source_notes_{column}", NOTES, [column])


def _protect(table: str) -> None:
    _run(
        f"CREATE TRIGGER bodha_append_only BEFORE UPDATE OR DELETE ON {table} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()"
    )
    _run(f"CREATE TRIGGER bodha_stamp BEFORE INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION bodha_stamp('created_at')")
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {table} EXECUTE FUNCTION bodha_reject_change()")


def _grant() -> None:
    if not _runtime_role_exists():
        return
    _run(f"GRANT SELECT, INSERT ON {', '.join((FILES, READS, *LEDGERS))} TO {RUNTIME_ROLE}")
    _run(f"GRANT UPDATE (state, error) ON {FILES} TO {RUNTIME_ROLE}")
    _run(f"GRANT UPDATE ({', '.join(READ_UPDATES)}) ON {READS} TO {RUNTIME_ROLE}")


def _set_outcomes(table: str, values: tuple[str, ...]) -> None:
    listed = ", ".join(f"'{value}'" for value in values)
    name = f"ck_{table}_outcome_allowed"
    _run(f"ALTER TABLE {table} DROP CONSTRAINT {name}")
    _run(f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK (outcome IN ({listed}))")


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    for table, (_, widened) in WIDENED.items():
        _set_outcomes(table, widened)
    _create_files()
    _create_reads()
    _create_splits()
    _create_parts()
    _create_notes()
    for table in LEDGERS:
        _protect(table)
    _grant()
    _run(purge_with_sources(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(LOCK_TIMEOUT)
    _run(purge_without_sources(_purge_definition()))
    for table, (before, _) in WIDENED.items():
        _set_outcomes(table, before)
    for table in (NOTES, PARTS, SPLITS, READS, FILES):
        op.drop_table(table)
