import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None

PROJECTS = "audit_projects"
CODER_LEVELS = "audit_coder_levels"
NOTES = "notes"
PROJECT_COLUMN = "project_id"
PROJECT_KEY = "fk_notes_project_id_audit_projects"
PROJECT_INDEX = "ix_notes_project"
PROJECT_KNOWN = "project_id IS NOT NULL"
ID_LENGTH = 36
NAME_LENGTH = 120
CODE_LENGTH = 10
STATUSES = ("open", "closed")
RUNTIME_ROLE = "bodha_runtime"
NOW = sa.text("clock_timestamp()")
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
PROJECT_WRITTEN_ONCE = (
    "id",
    "created_at",
    "practice_id",
    "name",
    "provider_id",
    "starts_on",
    "ends_on",
    "billed_codes",
    "created_by",
)
PROJECT_UPDATES = ("status", "closed_at", "closed_by")
LEVEL_TRIGGERS = ("bodha_append_only", "bodha_stamp", "bodha_no_truncate")
PROJECT_TRIGGERS = ("bodha_no_delete", "bodha_write_once")
ADD_PROJECT_KEY = (
    f"ALTER TABLE {NOTES} ADD CONSTRAINT {PROJECT_KEY} FOREIGN KEY ({PROJECT_COLUMN}) "
    f"REFERENCES {PROJECTS} (id) NOT VALID"
)
VALIDATE_PROJECT_KEY = f"ALTER TABLE {NOTES} VALIDATE CONSTRAINT {PROJECT_KEY}"
CREATE_INDEX = f"CREATE INDEX CONCURRENTLY {PROJECT_INDEX} ON {NOTES} ({PROJECT_COLUMN}) WHERE {PROJECT_KNOWN}"
DROP_INDEX = f"DROP INDEX CONCURRENTLY {PROJECT_INDEX}"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
NOTES_ANCHOR = "    'DELETE FROM notes WHERE practice_id = $1',\n"
BATCHES_ANCHOR = "    'DELETE FROM batches WHERE practice_id = $1',\n"
LEVELS_STEP = f"    'DELETE FROM {CODER_LEVELS} WHERE practice_id = $1',\n"
PROJECTS_STEP = f"    'DELETE FROM {PROJECTS} WHERE practice_id = $1',\n"
KEPT_DATA = f"SELECT count(*) FROM {PROJECTS}"
DOWNGRADE_REFUSED = "bulk audit projects exist; 0046 is not downgraded"


def purge_with_audits(definition: str) -> str:
    for anchor, step in ((NOTES_ANCHOR, LEVELS_STEP), (BATCHES_ANCHOR, PROJECTS_STEP)):
        if definition.count(anchor) != 1 or step in definition:
            raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
        definition = definition.replace(anchor, step + anchor, 1)
    return definition


def purge_without_audits(definition: str) -> str:
    for step in (LEVELS_STEP, PROJECTS_STEP):
        if definition.count(step) != 1:
            raise RuntimeError(f"{PURGE_FUNCTION} does not hold the bulk audit steps")
        definition = definition.replace(step, "", 1)
    return definition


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


def _key(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=op.f(f"fk_{table}_{column}_{target}"))


def _id(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID_LENGTH), nullable=nullable)


def _create_projects() -> None:
    op.create_table(
        PROJECTS,
        _id("id"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        _id("practice_id"),
        sa.Column("name", sa.String(NAME_LENGTH), nullable=False),
        _id("provider_id"),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("billed_codes", JSONB(), nullable=True),
        _id("created_by"),
        sa.Column("status", sa.String(8), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        _id("closed_by", nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{PROJECTS}")),
        _key(PROJECTS, "practice_id", "practices"),
        _key(PROJECTS, "provider_id", "providers"),
        _key(PROJECTS, "created_by", "users"),
        _key(PROJECTS, "closed_by", "users"),
        sa.CheckConstraint(allowed("status", STATUSES), name=op.f(f"ck_{PROJECTS}_status_allowed")),
        sa.CheckConstraint("ends_on >= starts_on", name=op.f(f"ck_{PROJECTS}_dates_ordered")),
        sa.CheckConstraint(
            "(status = 'closed') = (closed_at IS NOT NULL)", name=op.f(f"ck_{PROJECTS}_closed_together")
        ),
    )
    op.create_index("ix_audit_projects_practice_created", PROJECTS, ["practice_id", "created_at"])


def _create_coder_levels() -> None:
    op.create_table(
        CODER_LEVELS,
        _id("id"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        _id("practice_id"),
        _id("project_id"),
        _id("note_id"),
        sa.Column("code", sa.String(CODE_LENGTH), nullable=False),
        _id("import_id"),
        _id("imported_by"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{CODER_LEVELS}")),
        _key(CODER_LEVELS, "practice_id", "practices"),
        _key(CODER_LEVELS, "project_id", PROJECTS),
        _key(CODER_LEVELS, "note_id", NOTES),
        _key(CODER_LEVELS, "imported_by", "users"),
    )
    op.create_index("ix_audit_coder_levels_project", CODER_LEVELS, ["project_id", "note_id", "created_at"])


def _protect() -> None:
    guarded = ", ".join(f"'{column}'" for column in PROJECT_WRITTEN_ONCE)
    _run(
        f"CREATE TRIGGER bodha_no_delete BEFORE DELETE ON {PROJECTS} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()"
    )
    _run(
        f"CREATE TRIGGER bodha_write_once BEFORE UPDATE ON {PROJECTS} "
        f"FOR EACH ROW EXECUTE FUNCTION bodha_write_once({guarded})"
    )
    _run(
        f"CREATE TRIGGER bodha_append_only BEFORE UPDATE OR DELETE ON {CODER_LEVELS} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()"
    )
    _run(
        f"CREATE TRIGGER bodha_stamp BEFORE INSERT ON {CODER_LEVELS} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_stamp('created_at')"
    )
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {CODER_LEVELS} EXECUTE FUNCTION bodha_reject_change()")


def _grant() -> None:
    if not _runtime_role_exists():
        return
    _run(f"GRANT SELECT, INSERT ON {PROJECTS}, {CODER_LEVELS} TO {RUNTIME_ROLE}")
    _run(f"GRANT UPDATE ({', '.join(PROJECT_UPDATES)}) ON {PROJECTS} TO {RUNTIME_ROLE}")


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _create_projects()
    _create_coder_levels()
    _protect()
    op.add_column(NOTES, sa.Column(PROJECT_COLUMN, sa.String(ID_LENGTH), nullable=True))
    _run(ADD_PROJECT_KEY)
    _run(VALIDATE_PROJECT_KEY)
    _grant()
    _run(purge_with_audits(_purge_definition()))
    with op.get_context().autocommit_block():
        _run(CREATE_INDEX)


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    with op.get_context().autocommit_block():
        _run(DROP_INDEX)
    _run(LOCK_TIMEOUT)
    _run(purge_without_audits(_purge_definition()))
    op.drop_constraint(op.f(PROJECT_KEY), NOTES, type_="foreignkey")
    op.drop_column(NOTES, PROJECT_COLUMN)
    for trigger in LEVEL_TRIGGERS:
        _run(f"DROP TRIGGER {trigger} ON {CODER_LEVELS}")
    for trigger in PROJECT_TRIGGERS:
        _run(f"DROP TRIGGER {trigger} ON {PROJECTS}")
    op.drop_table(CODER_LEVELS)
    op.drop_table(PROJECTS)
