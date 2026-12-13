import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None

VERDICTS = "audit_verdicts"
NOTES = "notes"
ROUNDS = "review_rounds"
DOCUMENTS = "ehr_documents"
PROJECTS = "audit_projects"
ID_LENGTH = 36
CODE_LENGTH = 10
REASON_LENGTH = 24
DECIDER_LENGTH = 120
ROLE_LENGTH = 16
AUTO_REASON = "auto"
VERDICT_REASONS = ("approved", "round", "compliance confirm", "compliance keep", AUTO_REASON)
AUDITED = "audited"
OLD_NOTE_STATUSES = ("queued", "reading", "ready", "failed", "approved", "exported", "voided")
NOTE_STATUSES = (*OLD_NOTE_STATUSES, AUDITED)
NO_CODE_SET = "no_code_set"
OLD_DOCUMENT_REASONS = (
    "not_final",
    "no_attachment",
    "unsupported_format",
    "too_large",
    "attachment_unavailable",
    "attachment_mismatch",
    "file_refused",
    "no_service_date",
    "future_service_date",
    "no_provider",
    "no_place",
    "foreign_reference",
    "upload_refused",
)
DOCUMENT_REASONS = (*OLD_DOCUMENT_REASONS, NO_CODE_SET)
RUNTIME_ROLE = "bodha_runtime"
NOW = sa.text("clock_timestamp()")
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
NOTE_STATUS_CHECK = "ck_notes_status_allowed"
DOCUMENT_REASON_CHECK = "ck_ehr_documents_reason_allowed"
ROUND_PROJECT_KEY = "fk_review_rounds_project_id_audit_projects"
OPEN_SCOPE_INDEX = "uq_review_rounds_open_scope"
OPEN_GROUP_INDEX = "uq_review_rounds_open_group"
OPEN_ROUNDS = "status IN ('checking', 'approvable')"
CREATE_OPEN_SCOPE = (
    f"CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS {OPEN_SCOPE_INDEX} ON {ROUNDS} "
    f"(practice_id, project_id, level_group) NULLS NOT DISTINCT WHERE {OPEN_ROUNDS}"
)
CREATE_OPEN_GROUP = (
    f"CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS {OPEN_GROUP_INDEX} ON {ROUNDS} "
    f"(practice_id, level_group) WHERE {OPEN_ROUNDS}"
)
INVALID_INDEX = "SELECT NOT indisvalid FROM pg_index WHERE indexrelid = to_regclass(:name)"
VERDICTS_EXIST = f"SELECT to_regclass('{VERDICTS}') IS NOT NULL"
ADD_ROUND_PROJECT = f"ALTER TABLE {ROUNDS} ADD COLUMN project_id varchar({ID_LENGTH})"
ADD_ROUND_PROJECT_KEY = (
    f"ALTER TABLE {ROUNDS} ADD CONSTRAINT {ROUND_PROJECT_KEY} FOREIGN KEY (project_id) "
    f"REFERENCES {PROJECTS} (id) NOT VALID"
)
SCOPE_FUNCTION = "bodha_verdict_in_project"
SCOPE_TRIGGER = "bodha_verdict_scope"
CREATE_SCOPE_GUARD = (
    f"CREATE OR REPLACE FUNCTION {SCOPE_FUNCTION}() RETURNS trigger\n"
    "LANGUAGE plpgsql AS $body$\n"
    "BEGIN\n"
    "  IF NOT bodha_maintenance(TG_RELID) AND NOT EXISTS (\n"
    f"    SELECT 1 FROM {NOTES}\n"
    "    WHERE id = NEW.note_id AND project_id = NEW.project_id AND practice_id = NEW.practice_id\n"
    "  ) THEN\n"
    "    RAISE EXCEPTION 'bodha: % refused on %; a verdict belongs to a note of its bulk audit', TG_OP, TG_TABLE_NAME\n"
    "      USING ERRCODE = 'insufficient_privilege';\n"
    "  END IF;\n"
    "  RETURN NEW;\n"
    "END\n"
    "$body$"
)
VERDICT_TRIGGERS = ("bodha_append_only", "bodha_stamp", "bodha_no_truncate", SCOPE_TRIGGER)
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
ROUND_NOTES_ANCHOR = "    'DELETE FROM review_round_notes WHERE practice_id = $1',\n"
VERDICTS_STEP = f"    'DELETE FROM {VERDICTS} WHERE practice_id = $1',\n"
KEPT_DATA = (
    f"SELECT (SELECT count(*) FROM {VERDICTS}) + (SELECT count(*) FROM {NOTES} WHERE status = '{AUDITED}') "
    f"+ (SELECT count(*) FROM {ROUNDS} WHERE project_id IS NOT NULL) "
    f"+ (SELECT count(*) FROM {DOCUMENTS} WHERE reason = '{NO_CODE_SET}')"
)
DOWNGRADE_REFUSED = (
    "audit verdicts, audited notes, project rounds or no-code-set refusals exist; 0048 is not downgraded"
)


def allowed(column: str, values: tuple[str, ...], *, nullable: bool = False) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IS NULL OR {column} IN ({listed})" if nullable else f"{column} IN ({listed})"


def replace_check(table: str, name: str, condition: str) -> str:
    return f"ALTER TABLE {table} DROP CONSTRAINT {name}, ADD CONSTRAINT {name} CHECK ({condition}) NOT VALID"


def purge_with_verdicts(definition: str) -> str:
    if definition.count(ROUND_NOTES_ANCHOR) != 1 or VERDICTS_STEP in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(ROUND_NOTES_ANCHOR, VERDICTS_STEP + ROUND_NOTES_ANCHOR, 1)


def purge_without_verdicts(definition: str) -> str:
    if definition.count(VERDICTS_STEP) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the audit verdict step")
    return definition.replace(VERDICTS_STEP, "", 1)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def _purge_definition() -> str:
    query = sa.text("SELECT pg_get_functiondef(CAST(:name AS regprocedure))")
    return op.get_bind().scalar(query, {"name": PURGE_FUNCTION})


def _runtime_role_exists() -> bool:
    found = op.get_bind().scalar(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": RUNTIME_ROLE})
    return bool(found)


def _key(column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=op.f(f"fk_{VERDICTS}_{column}_{target}"))


def _id(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID_LENGTH), nullable=nullable)


def _create_verdicts() -> None:
    op.create_table(
        VERDICTS,
        _id("id"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        _id("practice_id"),
        _id("project_id"),
        _id("note_id"),
        _id("analysis_id", nullable=True),
        sa.Column("visit_code", sa.String(CODE_LENGTH), nullable=True),
        sa.Column("codes", JSONB(), nullable=False),
        sa.Column("decisions", JSONB(), nullable=False),
        sa.Column("reason", sa.String(REASON_LENGTH), nullable=False),
        _id("round_id", nullable=True),
        _id("decided_by", nullable=True),
        sa.Column("decider_name", sa.String(DECIDER_LENGTH), nullable=False),
        sa.Column("decider_role", sa.String(ROLE_LENGTH), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{VERDICTS}")),
        _key("practice_id", "practices"),
        _key("project_id", PROJECTS),
        _key("note_id", NOTES),
        _key("analysis_id", "analyses"),
        _key("round_id", ROUNDS),
        _key("decided_by", "users"),
        sa.CheckConstraint(allowed("reason", VERDICT_REASONS), name=op.f(f"ck_{VERDICTS}_reason_allowed")),
        sa.CheckConstraint(
            f"(decided_by IS NULL) = (reason = '{AUTO_REASON}')", name=op.f(f"ck_{VERDICTS}_person_unless_auto")
        ),
    )
    op.create_index("ix_audit_verdicts_note", VERDICTS, ["note_id", "created_at"])
    op.create_index("ix_audit_verdicts_project", VERDICTS, ["project_id", "created_at"])


def _protect() -> None:
    _run(CREATE_SCOPE_GUARD)
    _run(
        f"CREATE TRIGGER bodha_append_only BEFORE UPDATE OR DELETE ON {VERDICTS} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()"
    )
    _run(
        f"CREATE TRIGGER bodha_stamp BEFORE INSERT ON {VERDICTS} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_stamp('created_at')"
    )
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {VERDICTS} EXECUTE FUNCTION bodha_reject_change()")
    _run(f"CREATE TRIGGER {SCOPE_TRIGGER} BEFORE INSERT ON {VERDICTS} FOR EACH ROW EXECUTE FUNCTION {SCOPE_FUNCTION}()")


def _grant() -> None:
    if _runtime_role_exists():
        _run(f"GRANT SELECT, INSERT ON {VERDICTS} TO {RUNTIME_ROLE}")


def _drop_if_invalid(name: str) -> None:
    if op.get_bind().scalar(sa.text(INVALID_INDEX), {"name": name}):
        _run(f"DROP INDEX CONCURRENTLY IF EXISTS {name}")


def _build(name: str, statement: str) -> None:
    _drop_if_invalid(name)
    _run(statement)


def _transactional_part() -> None:
    _run(LOCK_TIMEOUT)
    _create_verdicts()
    _protect()
    _grant()
    _run(purge_with_verdicts(_purge_definition()))
    _run(ADD_ROUND_PROJECT)
    _run(ADD_ROUND_PROJECT_KEY)
    _run(replace_check(NOTES, NOTE_STATUS_CHECK, allowed("status", NOTE_STATUSES)))
    _run(replace_check(DOCUMENTS, DOCUMENT_REASON_CHECK, allowed("reason", DOCUMENT_REASONS, nullable=True)))


def upgrade() -> None:
    if not op.get_bind().scalar(sa.text(VERDICTS_EXIST)):
        _transactional_part()
    with op.get_context().autocommit_block():
        _run(f"ALTER TABLE {ROUNDS} VALIDATE CONSTRAINT {ROUND_PROJECT_KEY}")
        _run(f"ALTER TABLE {NOTES} VALIDATE CONSTRAINT {NOTE_STATUS_CHECK}")
        _run(f"ALTER TABLE {DOCUMENTS} VALIDATE CONSTRAINT {DOCUMENT_REASON_CHECK}")
        _build(OPEN_SCOPE_INDEX, CREATE_OPEN_SCOPE)
        _run(f"DROP INDEX CONCURRENTLY IF EXISTS {OPEN_GROUP_INDEX}")


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    with op.get_context().autocommit_block():
        _build(OPEN_GROUP_INDEX, CREATE_OPEN_GROUP)
        _run(f"DROP INDEX CONCURRENTLY IF EXISTS {OPEN_SCOPE_INDEX}")
    _run(LOCK_TIMEOUT)
    _run(replace_check(DOCUMENTS, DOCUMENT_REASON_CHECK, allowed("reason", OLD_DOCUMENT_REASONS, nullable=True)))
    _run(replace_check(NOTES, NOTE_STATUS_CHECK, allowed("status", OLD_NOTE_STATUSES)))
    _run(f"ALTER TABLE {ROUNDS} DROP CONSTRAINT {ROUND_PROJECT_KEY}")
    _run(f"ALTER TABLE {ROUNDS} DROP COLUMN project_id")
    _run(purge_without_verdicts(_purge_definition()))
    for trigger in VERDICT_TRIGGERS:
        _run(f"DROP TRIGGER {trigger} ON {VERDICTS}")
    _run(f"DROP FUNCTION {SCOPE_FUNCTION}()")
    op.drop_table(VERDICTS)
    with op.get_context().autocommit_block():
        _run(f"ALTER TABLE {NOTES} VALIDATE CONSTRAINT {NOTE_STATUS_CHECK}")
        _run(f"ALTER TABLE {DOCUMENTS} VALIDATE CONSTRAINT {DOCUMENT_REASON_CHECK}")
