import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0055"
down_revision = "0053"
branch_labels = None
depends_on = None

ANSWERS = "audit_rule_answers"
CHECKS = "audit_rule_checks"
RULES = "audit_project_rules"
PROJECTS = "audit_projects"
NOTES = "notes"
ID_LENGTH = 36
RESULTS = ("flagged", "met", "not_applicable")
RESULT_LENGTH = 16
CHECK_STATUSES = ("queued", "running", "answered", "skipped", "failed")
STATUS_LENGTH = 10
ERROR_LENGTH = 300
MODEL_LENGTH = 60
PROMPT_VERSION_LENGTH = 20
DIGEST_LENGTH = 64
RUNTIME_ROLE = "bodha_runtime"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
CHECK_UPDATES = (
    "status",
    "requested_at",
    "attempts",
    "refusals",
    "started_at",
    "finished_at",
    "error",
    "model",
    "prompt_version",
    "prompt_sha256",
    "input_tokens",
    "output_tokens",
    "cost_microusd",
    "price_snapshot",
    "answer",
)
SCOPE_TRIGGER = "bodha_rule_scope"
PROJECT_SCOPE = "bodha_rule_in_project()"
NOTE_AND_RULE_SCOPE = "bodha_hit_in_project()"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
ANALYSES_ANCHOR = "    'DELETE FROM analyses WHERE note_id IN (SELECT id FROM notes WHERE practice_id = $1)',\n"
ANSWER_STEPS = (
    f"    'DELETE FROM {ANSWERS} WHERE practice_id = $1',\n",
    f"    'DELETE FROM {CHECKS} WHERE practice_id = $1',\n",
)
KEPT_DATA = f"SELECT count(*) FROM {CHECKS}"
DOWNGRADE_REFUSED = "rule checks, with the spend they recorded, exist; 0055 is not downgraded"


def allowed(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


def purge_with_answers(definition: str) -> str:
    steps = "".join(ANSWER_STEPS)
    if definition.count(ANALYSES_ANCHOR) != 1 or steps in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(ANALYSES_ANCHOR, steps + ANALYSES_ANCHOR, 1)


def purge_without_answers(definition: str) -> str:
    steps = "".join(ANSWER_STEPS)
    if definition.count(steps) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the rule answer steps")
    return definition.replace(steps, "", 1)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def _purge_definition() -> str:
    query = sa.text("SELECT pg_get_functiondef(CAST(:name AS regprocedure))")
    return op.get_bind().scalar(query, {"name": PURGE_FUNCTION})


def _runtime_role_exists() -> bool:
    found = op.get_bind().scalar(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": RUNTIME_ROLE})
    return bool(found)


def _key(table: str, column: str, target: str, *, ondelete: str | None = None) -> sa.ForeignKeyConstraint:
    name = op.f(f"fk_{table}_{column}_{target}")
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=name, ondelete=ondelete)


def _id(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(ID_LENGTH), nullable=nullable)


def _when(name: str, *, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _create_checks() -> None:
    op.create_table(
        CHECKS,
        _id("id"),
        _when("created_at", nullable=False),
        _id("practice_id"),
        _id("project_id"),
        _id("note_id"),
        _id("run_id"),
        sa.Column("rule_ids", JSONB(), nullable=False),
        _id("requested_by"),
        sa.Column("status", sa.String(STATUS_LENGTH), nullable=False),
        _when("requested_at", nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("refusals", sa.Integer(), nullable=False),
        _when("started_at"),
        _when("finished_at"),
        sa.Column("error", sa.String(ERROR_LENGTH), nullable=True),
        sa.Column("model", sa.String(MODEL_LENGTH), nullable=True),
        sa.Column("prompt_version", sa.String(PROMPT_VERSION_LENGTH), nullable=True),
        sa.Column("prompt_sha256", sa.String(DIGEST_LENGTH), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("cost_microusd", sa.BigInteger(), nullable=True),
        sa.Column("price_snapshot", JSONB(), nullable=True),
        sa.Column("answer", JSONB(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{CHECKS}")),
        _key(CHECKS, "practice_id", "practices"),
        _key(CHECKS, "project_id", PROJECTS),
        _key(CHECKS, "note_id", NOTES),
        _key(CHECKS, "requested_by", "users"),
        sa.CheckConstraint(allowed("status", CHECK_STATUSES), name=op.f(f"ck_{CHECKS}_status_allowed")),
    )
    op.create_index("ix_audit_rule_checks_queue", CHECKS, ["status", "requested_at"])
    op.create_index("ix_audit_rule_checks_run", CHECKS, ["project_id", "run_id"])
    op.create_index("ix_audit_rule_checks_note", CHECKS, ["note_id"])


def _create_answers() -> None:
    op.create_table(
        ANSWERS,
        _id("id"),
        _when("created_at", nullable=False),
        _id("practice_id"),
        _id("project_id"),
        _id("rule_id"),
        _id("note_id"),
        sa.Column("result", sa.String(RESULT_LENGTH), nullable=False),
        sa.Column("quote", sa.Text(), nullable=True),
        _when("answered_at", nullable=False),
        _id("analysis_id", nullable=True),
        _id("check_id", nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{ANSWERS}")),
        _key(ANSWERS, "practice_id", "practices"),
        _key(ANSWERS, "project_id", PROJECTS),
        _key(ANSWERS, "rule_id", RULES, ondelete="CASCADE"),
        _key(ANSWERS, "note_id", NOTES),
        _key(ANSWERS, "analysis_id", "analyses"),
        _key(ANSWERS, "check_id", CHECKS),
        sa.UniqueConstraint("rule_id", "note_id", name="uq_audit_rule_answers_rule_note"),
        sa.CheckConstraint(allowed("result", RESULTS), name=op.f(f"ck_{ANSWERS}_result_allowed")),
        sa.CheckConstraint("(analysis_id IS NULL) <> (check_id IS NULL)", name=op.f(f"ck_{ANSWERS}_one_source")),
    )
    op.create_index("ix_audit_rule_answers_project", ANSWERS, ["project_id", "rule_id"])
    op.create_index("ix_audit_rule_answers_note", ANSWERS, ["note_id"])


def _protect() -> None:
    _trigger(CHECKS, PROJECT_SCOPE)
    _trigger(ANSWERS, NOTE_AND_RULE_SCOPE)


def _trigger(table: str, function: str) -> None:
    _run(f"CREATE TRIGGER {SCOPE_TRIGGER} BEFORE INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION {function}")


def _grant() -> None:
    if not _runtime_role_exists():
        return
    _run(f"GRANT SELECT, INSERT ON {CHECKS} TO {RUNTIME_ROLE}")
    _run(f"GRANT UPDATE ({', '.join(CHECK_UPDATES)}) ON {CHECKS} TO {RUNTIME_ROLE}")
    _run(f"GRANT SELECT, INSERT, DELETE ON {ANSWERS} TO {RUNTIME_ROLE}")


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _create_checks()
    _create_answers()
    _protect()
    _grant()
    _run(purge_with_answers(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(LOCK_TIMEOUT)
    _run(purge_without_answers(_purge_definition()))
    for table in (ANSWERS, CHECKS):
        _run(f"DROP TRIGGER {SCOPE_TRIGGER} ON {table}")
    op.drop_table(ANSWERS)
    op.drop_table(CHECKS)
