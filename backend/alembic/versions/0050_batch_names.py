import sqlalchemy as sa
from alembic import op

revision = "0050"
down_revision = "0049"
branch_labels = None
depends_on = None

RUNS = "upload_runs"
ID_LENGTH = 36
CHANNEL_LENGTH = 8
NAME_LENGTH = 80
UPLOAD_CHANNEL = "upload"
CHANNELS = ("upload", "email", "folder", "ehr")
BY_PRACTICE_AND_TIME = "ix_upload_runs_practice_created"
ONE_SYSTEM_RUN_A_DAY = "uq_upload_runs_system_day"
SYSTEM_RUN_DAY = "day IS NOT NULL"
RUNTIME_ROLE = "bodha_runtime"
NOW = sa.text("clock_timestamp()")
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
WRITTEN_ONCE = ("id", "created_at", "practice_id", "channel", "created_by", "project_id", "day")
UPDATES = ("name",)
TRIGGERS = ("bodha_stamp", "bodha_no_delete", "bodha_write_once", "bodha_no_truncate")
BACKFILL = (
    f"INSERT INTO {RUNS} (id, created_at, practice_id, channel, created_by, project_id) "
    f"SELECT DISTINCT ON (b.upload_run) b.upload_run, b.created_at, b.practice_id, '{UPLOAD_CHANNEL}', b.created_by, "
    "(SELECT n.project_id FROM notes n WHERE n.batch_id = b.id AND n.project_id IS NOT NULL LIMIT 1) "
    f"FROM batches b WHERE b.upload_run IS NOT NULL AND b.source = '{UPLOAD_CHANNEL}' "
    "ORDER BY b.upload_run, b.created_at, b.id"
)
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
PROJECTS_ANCHOR = "    'DELETE FROM audit_projects WHERE practice_id = $1',\n"
RUNS_STEP = f"    'DELETE FROM {RUNS} WHERE practice_id = $1',\n"
NAMED_RUNS = f"SELECT count(*) FROM {RUNS} WHERE name IS NOT NULL"
DOWNGRADE_REFUSED = "renamed batches exist; 0050 is not downgraded"


def purge_with_runs(definition: str) -> str:
    if definition.count(PROJECTS_ANCHOR) != 1 or RUNS_STEP in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(PROJECTS_ANCHOR, RUNS_STEP + PROJECTS_ANCHOR, 1)


def purge_without_runs(definition: str) -> str:
    if definition.count(RUNS_STEP) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the upload run step")
    return definition.replace(RUNS_STEP, "", 1)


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


def _key(column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=op.f(f"fk_{RUNS}_{column}_{target}"))


def _id(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID_LENGTH), nullable=nullable)


def _create_runs() -> None:
    op.create_table(
        RUNS,
        _id("id"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        _id("practice_id"),
        sa.Column("channel", sa.String(CHANNEL_LENGTH), nullable=False),
        _id("created_by", nullable=True),
        _id("project_id", nullable=True),
        sa.Column("day", sa.Date(), nullable=True),
        sa.Column("name", sa.String(NAME_LENGTH), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{RUNS}")),
        _key("practice_id", "practices"),
        _key("created_by", "users"),
        _key("project_id", "audit_projects"),
        sa.CheckConstraint(allowed("channel", CHANNELS), name=op.f(f"ck_{RUNS}_channel_allowed")),
        sa.CheckConstraint(
            f"(channel = '{UPLOAD_CHANNEL}') = (day IS NULL)", name=op.f(f"ck_{RUNS}_day_for_system_runs")
        ),
    )
    op.create_index(BY_PRACTICE_AND_TIME, RUNS, ["practice_id", "created_at"])
    op.create_index(
        ONE_SYSTEM_RUN_A_DAY,
        RUNS,
        ["practice_id", "channel", "day"],
        unique=True,
        postgresql_where=sa.text(SYSTEM_RUN_DAY),
    )


def _protect() -> None:
    guarded = ", ".join(f"'{column}'" for column in WRITTEN_ONCE)
    _run(f"CREATE TRIGGER bodha_stamp BEFORE INSERT ON {RUNS} FOR EACH ROW EXECUTE FUNCTION bodha_stamp('created_at')")
    _run(f"CREATE TRIGGER bodha_no_delete BEFORE DELETE ON {RUNS} FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()")
    _run(
        f"CREATE TRIGGER bodha_write_once BEFORE UPDATE ON {RUNS} "
        f"FOR EACH ROW EXECUTE FUNCTION bodha_write_once({guarded})"
    )
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {RUNS} EXECUTE FUNCTION bodha_reject_change()")


def _grant() -> None:
    if not _runtime_role_exists():
        return
    _run(f"GRANT SELECT, INSERT ON {RUNS} TO {RUNTIME_ROLE}")
    _run(f"GRANT UPDATE ({', '.join(UPDATES)}) ON {RUNS} TO {RUNTIME_ROLE}")


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _create_runs()
    _run(BACKFILL)
    _protect()
    _grant()
    _run(purge_with_runs(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(NAMED_RUNS)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(LOCK_TIMEOUT)
    _run(purge_without_runs(_purge_definition()))
    for trigger in TRIGGERS:
        _run(f"DROP TRIGGER {trigger} ON {RUNS}")
    op.drop_table(RUNS)
