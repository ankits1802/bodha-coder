import sqlalchemy as sa
from alembic import op

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None

NOTES = "notes"
PROJECTS = "audit_projects"
PROJECT_KEY = "fk_notes_project_id_audit_projects"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
VALIDATE_PROJECT_KEY = f"ALTER TABLE {NOTES} VALIDATE CONSTRAINT {PROJECT_KEY}"
LIVE = "status <> 'voided'"
PROJECT_INDEX = "ix_notes_project"
PROJECT_COLUMNS = ("project_id", "service_date")
PROJECT_KNOWN = "project_id IS NOT NULL"
REGULAR_INDEX = "ix_notes_regular_work"
REGULAR_COLUMNS = ("practice_id", "status", "lane", "due_at")
REGULAR_WORK = "project_id IS NULL"
SCOPE_FILE_INDEX = "uq_notes_scope_file"
SCOPE_FILE_COLUMNS = ("practice_id", "project_id", "file_sha256")
PRACTICE_FILE_INDEX = "uq_notes_practice_file"
PRACTICE_FILE_COLUMNS = ("practice_id", "file_sha256")
INDEXES = (
    (
        PROJECT_INDEX,
        f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {PROJECT_INDEX} ON {NOTES} "
        f"({', '.join(PROJECT_COLUMNS)}) WHERE {PROJECT_KNOWN}",
    ),
    (
        REGULAR_INDEX,
        f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {REGULAR_INDEX} ON {NOTES} "
        f"({', '.join(REGULAR_COLUMNS)}) WHERE {REGULAR_WORK}",
    ),
    (
        SCOPE_FILE_INDEX,
        f"CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS {SCOPE_FILE_INDEX} ON {NOTES} "
        f"({', '.join(SCOPE_FILE_COLUMNS)}) NULLS NOT DISTINCT WHERE {LIVE}",
    ),
)
CREATE_PRACTICE_FILE = (
    f"CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS {PRACTICE_FILE_INDEX} ON {NOTES} "
    f"({', '.join(PRACTICE_FILE_COLUMNS)}) WHERE {LIVE}"
)
INVALID_INDEX = "SELECT NOT indisvalid FROM pg_index WHERE indexrelid = to_regclass(:name)"
GUARD_FUNCTION = "bodha_refuse_audit_note"
GUARD_TRIGGER = "bodha_audit_note_refused"
GUARDED_TABLES = ("addendum_requests", "approved_claims", "claim_export_items")
CREATE_GUARD = (
    f"CREATE OR REPLACE FUNCTION {GUARD_FUNCTION}() RETURNS trigger\n"
    "LANGUAGE plpgsql AS $body$\n"
    "BEGIN\n"
    "  IF NOT bodha_maintenance(TG_RELID)\n"
    f"     AND EXISTS (SELECT 1 FROM {NOTES} WHERE id = NEW.note_id AND {PROJECT_KNOWN}) THEN\n"
    "    RAISE EXCEPTION 'bodha: % refused on %; the note belongs to a bulk audit', TG_OP, TG_TABLE_NAME\n"
    "      USING ERRCODE = 'insufficient_privilege';\n"
    "  END IF;\n"
    "  RETURN NEW;\n"
    "END\n"
    "$body$"
)
KEPT_DATA = f"SELECT count(*) FROM {PROJECTS}"
DOWNGRADE_REFUSED = "bulk audit projects exist; 0047 is not downgraded"


def guard_trigger(table: str) -> str:
    return (
        f"CREATE OR REPLACE TRIGGER {GUARD_TRIGGER} BEFORE INSERT ON {table} "
        f"FOR EACH ROW EXECUTE FUNCTION {GUARD_FUNCTION}()"
    )


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def _drop_if_invalid(name: str) -> None:
    if op.get_bind().scalar(sa.text(INVALID_INDEX), {"name": name}):
        _run(f"DROP INDEX CONCURRENTLY IF EXISTS {name}")


def _build(name: str, statement: str) -> None:
    _drop_if_invalid(name)
    _run(statement)


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _run(CREATE_GUARD)
    for table in GUARDED_TABLES:
        _run(guard_trigger(table))
    with op.get_context().autocommit_block():
        _run(VALIDATE_PROJECT_KEY)
        for name, statement in INDEXES:
            _build(name, statement)
        _run(f"DROP INDEX CONCURRENTLY IF EXISTS {PRACTICE_FILE_INDEX}")


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    with op.get_context().autocommit_block():
        _build(PRACTICE_FILE_INDEX, CREATE_PRACTICE_FILE)
        for name, _ in reversed(INDEXES):
            _run(f"DROP INDEX CONCURRENTLY IF EXISTS {name}")
    _run(LOCK_TIMEOUT)
    for table in GUARDED_TABLES:
        _run(f"DROP TRIGGER IF EXISTS {GUARD_TRIGGER} ON {table}")
    _run(f"DROP FUNCTION IF EXISTS {GUARD_FUNCTION}()")
