import sqlalchemy as sa
from alembic import op

revision = "0039"
down_revision = "0037"
branch_labels = None
depends_on = None

RUNS = "ocr_runs"
RUNTIME_ROLE = "bodha_runtime"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
NOW = sa.text("clock_timestamp()")
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
TRIGGERS = ("bodha_append_only", "bodha_stamp", "bodha_no_truncate")
OUTCOMES = ("read", "not_needed", "refused")
ENGINE_LENGTH = 16
PURGE_ANCHOR = "    'DELETE FROM note_texts WHERE note_id IN (SELECT id FROM notes WHERE practice_id = $1)',\n"
PURGE_STEP = "    'DELETE FROM ocr_runs WHERE note_id IN (SELECT id FROM notes WHERE practice_id = $1)',\n"
KEPT_DATA = f"SELECT count(*) FROM {RUNS}"
DOWNGRADE_REFUSED = "scanned pages have been read into ocr_runs; 0039 is not downgraded"


def purge_with_ocr_runs(definition: str) -> str:
    if definition.count(PURGE_ANCHOR) != 1 or PURGE_STEP in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(PURGE_ANCHOR, PURGE_STEP + PURGE_ANCHOR, 1)


def purge_without_ocr_runs(definition: str) -> str:
    if definition.count(PURGE_STEP) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the OCR run step")
    return definition.replace(PURGE_STEP, "", 1)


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


def _check(name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_{RUNS}_{name}"))


def _create_runs() -> None:
    op.create_table(
        RUNS,
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("note_id", sa.String(36), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("outcome", sa.String(12), nullable=False),
        sa.Column("engine", sa.String(ENGINE_LENGTH), nullable=True),
        sa.Column("pages_read", sa.Integer(), nullable=False),
        sa.Column("pages_skipped", sa.Integer(), nullable=False),
        sa.Column("words_key", sa.String(300), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{RUNS}")),
        sa.ForeignKeyConstraint(["note_id"], ["notes.id"], name=op.f(f"fk_{RUNS}_note_id_notes")),
        sa.UniqueConstraint("note_id", "file_sha256", name=op.f(f"uq_{RUNS}_note_id")),
        _check("outcome_allowed", allowed("outcome", OUTCOMES)),
        _check("pages_min", "pages_read >= 0 AND pages_skipped >= 0"),
        _check("words_kept", "(outcome = 'read') = (words_key IS NOT NULL)"),
    )


def _protect() -> None:
    _run(
        f"CREATE TRIGGER bodha_append_only BEFORE UPDATE OR DELETE ON {RUNS} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()"
    )
    _run(f"CREATE TRIGGER bodha_stamp BEFORE INSERT ON {RUNS} FOR EACH ROW EXECUTE FUNCTION bodha_stamp('created_at')")
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {RUNS} EXECUTE FUNCTION bodha_reject_change()")


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _create_runs()
    _protect()
    if _runtime_role_exists():
        _run(f"GRANT SELECT, INSERT ON {RUNS} TO {RUNTIME_ROLE}")
    _run(purge_with_ocr_runs(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(LOCK_TIMEOUT)
    _run(purge_without_ocr_runs(_purge_definition()))
    for trigger in TRIGGERS:
        _run(f"DROP TRIGGER {trigger} ON {RUNS}")
    op.drop_table(RUNS)
