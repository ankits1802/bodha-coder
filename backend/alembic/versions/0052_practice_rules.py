import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None

DRAFTS = "audit_rule_drafts"
RULES = "audit_project_rules"
PRACTICE_RULES = "audit_practice_rules"
JOBS = "audit_rule_jobs"
PROJECTS = "audit_projects"
ID_LENGTH = 36
KIND_LENGTH = 32
SOURCE_LENGTH = 2000
STATUS_LENGTH = 10
PROPOSED, APPROVED, REMOVED, EXCLUDED = "proposed", "approved", "removed", "excluded"
PRACTICE_STATUSES = (PROPOSED, APPROVED, REMOVED)
PROJECT_STATUSES = (*PRACTICE_STATUSES, EXCLUDED)
ADDED_STATUSES = (EXCLUDED,)
RUNTIME_ROLE = "bodha_runtime"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
PRACTICE_DRAFT = "project_id IS NULL"
PRACTICE_DRAFT_INDEX = "ix_audit_rule_drafts_practice"
COPY_UNIQUE = "uq_audit_project_rules_project_copy"
STATUS_CHECK = f"ck_{RULES}_status_allowed"
EXCLUDED_TOGETHER = f"ck_{RULES}_excluded_together"
EXCLUDED_MARKED = f"ck_{RULES}_excluded_marked"
COPY_COLUMNS = ("practice_rule_id", "excluded_by", "excluded_at")
COPY_UPDATES = ("excluded_by", "excluded_at")
RULE_WRITTEN_ONCE = ("id", "created_at", "practice_id", "project_id", "draft_id", "kind", "source", "created_by")
COPY_WRITTEN_ONCE = (*RULE_WRITTEN_ONCE, "practice_rule_id")
PRACTICE_WRITTEN_ONCE = ("id", "created_at", "practice_id", "draft_id", "kind", "source", "created_by")
PRACTICE_UPDATES = (
    "params",
    "status",
    "approved_by",
    "approved_at",
    "edited_by",
    "edited_at",
    "removed_by",
    "removed_at",
)
SCOPE_FUNCTION = "bodha_rule_in_project"
PRACTICE_SCOPE_FUNCTION = "bodha_rule_in_practice"
COPY_SCOPE_FUNCTION = "bodha_copy_in_practice"
SCOPE_TRIGGER = "bodha_rule_scope"
COPY_TRIGGER = "bodha_copy_scope"
REFUSED = "    RAISE EXCEPTION 'bodha: % refused on %; {reason}', TG_OP, TG_TABLE_NAME\n"
DENIED = "      USING ERRCODE = 'insufficient_privilege';\n"


def scope_guard(*, practice_drafts: bool) -> str:
    project_known = "NEW.project_id IS NOT NULL AND " if practice_drafts else ""
    return (
        f"CREATE OR REPLACE FUNCTION {SCOPE_FUNCTION}() RETURNS trigger\n"
        "LANGUAGE plpgsql AS $body$\n"
        "BEGIN\n"
        f"  IF NOT bodha_maintenance(TG_RELID) AND {project_known}NOT EXISTS (\n"
        f"    SELECT 1 FROM {PROJECTS} WHERE id = NEW.project_id AND practice_id = NEW.practice_id\n"
        "  ) THEN\n" + REFUSED.format(reason="a row belongs to a bulk audit of its practice") + DENIED + "  END IF;\n"
        "  RETURN NEW;\n"
        "END\n"
        "$body$"
    )


def _guard(name: str, condition: str, reason: str) -> str:
    return (
        f"CREATE OR REPLACE FUNCTION {name}() RETURNS trigger\n"
        "LANGUAGE plpgsql AS $body$\n"
        "BEGIN\n"
        f"  IF NOT bodha_maintenance(TG_RELID) AND NOT ({condition}) THEN\n"
        + REFUSED.format(reason=reason)
        + DENIED
        + "  END IF;\n"
        "  RETURN NEW;\n"
        "END\n"
        "$body$"
    )


CREATE_PRACTICE_SCOPE_GUARD = _guard(
    PRACTICE_SCOPE_FUNCTION,
    f"EXISTS (SELECT 1 FROM {DRAFTS} WHERE id = NEW.draft_id AND practice_id = NEW.practice_id AND {PRACTICE_DRAFT})",
    "a practice rule comes from a practice draft of its practice",
)
CREATE_COPY_SCOPE_GUARD = _guard(
    COPY_SCOPE_FUNCTION,
    f"NEW.practice_rule_id IS NULL OR EXISTS (SELECT 1 FROM {PRACTICE_RULES} WHERE id = NEW.practice_rule_id "
    "AND practice_id = NEW.practice_id AND draft_id = NEW.draft_id)",
    "a copy follows a practice rule of its practice",
)
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
DRAFTS_ANCHOR = f"    'DELETE FROM {DRAFTS} WHERE practice_id = $1',\n"
PRACTICE_STEPS = (
    f"    'DELETE FROM {JOBS} WHERE practice_id = $1',\n",
    f"    'DELETE FROM {PRACTICE_RULES} WHERE practice_id = $1',\n",
)
KEPT_DATA = (
    f"SELECT (SELECT count(*) FROM {PRACTICE_RULES}) + (SELECT count(*) FROM {JOBS})"
    f" + (SELECT count(*) FROM {DRAFTS} WHERE {PRACTICE_DRAFT})"
    f" + (SELECT count(*) FROM {RULES} WHERE practice_rule_id IS NOT NULL)"
)
DOWNGRADE_REFUSED = "practice rules, their drafts, copies or jobs exist; 0052 is not downgraded"


def allowed(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


def purge_with_practice_rules(definition: str) -> str:
    steps = "".join(PRACTICE_STEPS)
    if definition.count(DRAFTS_ANCHOR) != 1 or steps in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(DRAFTS_ANCHOR, steps + DRAFTS_ANCHOR, 1)


def purge_without_practice_rules(definition: str) -> str:
    steps = "".join(PRACTICE_STEPS)
    if definition.count(steps) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the practice rule steps")
    return definition.replace(steps, "", 1)


def write_once(table: str, columns: tuple[str, ...]) -> str:
    guarded = ", ".join(f"'{column}'" for column in columns)
    return (
        f"CREATE OR REPLACE TRIGGER bodha_write_once BEFORE UPDATE ON {table} "
        f"FOR EACH ROW EXECUTE FUNCTION bodha_write_once({guarded})"
    )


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


def _when(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def _created() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)


def _create_practice_rules() -> None:
    op.create_table(
        PRACTICE_RULES,
        _id("id"),
        _created(),
        _id("practice_id"),
        _id("draft_id"),
        sa.Column("kind", sa.String(KIND_LENGTH), nullable=False),
        sa.Column("params", JSONB(), nullable=False),
        sa.Column("source", sa.String(SOURCE_LENGTH), nullable=False),
        sa.Column("status", sa.String(STATUS_LENGTH), nullable=False),
        _id("created_by"),
        _id("approved_by", nullable=True),
        _when("approved_at"),
        _id("edited_by", nullable=True),
        _when("edited_at"),
        _id("removed_by", nullable=True),
        _when("removed_at"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{PRACTICE_RULES}")),
        _key(PRACTICE_RULES, "practice_id", "practices"),
        _key(PRACTICE_RULES, "draft_id", DRAFTS),
        *(_key(PRACTICE_RULES, person, "users") for person in ("created_by", "approved_by", "edited_by", "removed_by")),
        sa.CheckConstraint(allowed("status", PRACTICE_STATUSES), name=op.f(f"ck_{PRACTICE_RULES}_status_allowed")),
        sa.CheckConstraint(
            f"(status = '{APPROVED}') = (approved_at IS NOT NULL AND approved_by IS NOT NULL)",
            name=op.f(f"ck_{PRACTICE_RULES}_approved_together"),
        ),
        sa.CheckConstraint(
            f"(status = '{REMOVED}') = (removed_at IS NOT NULL)", name=op.f(f"ck_{PRACTICE_RULES}_removed_together")
        ),
    )
    op.create_index("ix_audit_practice_rules_practice", PRACTICE_RULES, ["practice_id", "created_at"])


def _create_jobs() -> None:
    op.create_table(
        JOBS,
        _id("id"),
        _created(),
        _id("practice_id"),
        _id("project_id"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{JOBS}")),
        _key(JOBS, "practice_id", "practices"),
        _key(JOBS, "project_id", PROJECTS),
    )
    op.create_index("ix_audit_rule_jobs_project", JOBS, ["project_id", "created_at"])


def _open_drafts_to_the_practice() -> None:
    op.alter_column(DRAFTS, "project_id", existing_type=sa.String(ID_LENGTH), nullable=True)
    op.create_index(
        PRACTICE_DRAFT_INDEX, DRAFTS, ["practice_id", "created_at"], postgresql_where=sa.text(PRACTICE_DRAFT)
    )


def _add_copies() -> None:
    op.add_column(RULES, _id("practice_rule_id", nullable=True))
    op.add_column(RULES, _id("excluded_by", nullable=True))
    op.add_column(RULES, _when("excluded_at"))
    for column, target in (("practice_rule_id", PRACTICE_RULES), ("excluded_by", "users")):
        op.create_foreign_key(op.f(f"fk_{RULES}_{column}_{target}"), RULES, target, [column], ["id"])
    op.drop_constraint(op.f(STATUS_CHECK), RULES, type_="check")
    op.create_check_constraint(op.f(STATUS_CHECK), RULES, allowed("status", PROJECT_STATUSES))
    op.create_check_constraint(
        op.f(EXCLUDED_TOGETHER),
        RULES,
        "(excluded_at IS NULL) = (excluded_by IS NULL) AND (excluded_at IS NULL OR practice_rule_id IS NOT NULL)",
    )
    op.create_check_constraint(op.f(EXCLUDED_MARKED), RULES, f"status <> '{EXCLUDED}' OR excluded_at IS NOT NULL")
    op.create_unique_constraint(op.f(COPY_UNIQUE), RULES, ["project_id", "practice_rule_id"])


def _trigger(name: str, timing: str, table: str, function: str) -> None:
    _run(f"CREATE TRIGGER {name} {timing} ON {table} FOR EACH ROW EXECUTE FUNCTION {function}")


def _protect() -> None:
    _run(scope_guard(practice_drafts=True))
    _run(CREATE_PRACTICE_SCOPE_GUARD)
    _run(CREATE_COPY_SCOPE_GUARD)
    _trigger("bodha_no_delete", "BEFORE DELETE", PRACTICE_RULES, "bodha_reject_change()")
    _run(write_once(PRACTICE_RULES, PRACTICE_WRITTEN_ONCE))
    _trigger(SCOPE_TRIGGER, "BEFORE INSERT", PRACTICE_RULES, f"{PRACTICE_SCOPE_FUNCTION}()")
    _run(write_once(RULES, COPY_WRITTEN_ONCE))
    _trigger(COPY_TRIGGER, "BEFORE INSERT", RULES, f"{COPY_SCOPE_FUNCTION}()")
    _trigger(SCOPE_TRIGGER, "BEFORE INSERT", JOBS, f"{SCOPE_FUNCTION}()")


def _grant() -> None:
    if not _runtime_role_exists():
        return
    _run(f"GRANT SELECT, INSERT ON {PRACTICE_RULES} TO {RUNTIME_ROLE}")
    _run(f"GRANT UPDATE ({', '.join(PRACTICE_UPDATES)}) ON {PRACTICE_RULES} TO {RUNTIME_ROLE}")
    _run(f"GRANT UPDATE ({', '.join(COPY_UPDATES)}) ON {RULES} TO {RUNTIME_ROLE}")
    _run(f"GRANT SELECT, INSERT, DELETE ON {JOBS} TO {RUNTIME_ROLE}")


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _create_practice_rules()
    _create_jobs()
    _open_drafts_to_the_practice()
    _add_copies()
    _protect()
    _grant()
    _run(purge_with_practice_rules(_purge_definition()))


def _drop_copies() -> None:
    op.drop_constraint(op.f(COPY_UNIQUE), RULES, type_="unique")
    for name in (EXCLUDED_MARKED, EXCLUDED_TOGETHER, STATUS_CHECK):
        op.drop_constraint(op.f(name), RULES, type_="check")
    op.create_check_constraint(op.f(STATUS_CHECK), RULES, allowed("status", PRACTICE_STATUSES))
    for column in reversed(COPY_COLUMNS):
        op.drop_column(RULES, column)


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(LOCK_TIMEOUT)
    _run(purge_without_practice_rules(_purge_definition()))
    _run(f"DROP TRIGGER {SCOPE_TRIGGER} ON {JOBS}")
    _run(f"DROP TRIGGER {COPY_TRIGGER} ON {RULES}")
    _run(write_once(RULES, RULE_WRITTEN_ONCE))
    for trigger in ("bodha_no_delete", "bodha_write_once", SCOPE_TRIGGER):
        _run(f"DROP TRIGGER {trigger} ON {PRACTICE_RULES}")
    _run(f"DROP FUNCTION {COPY_SCOPE_FUNCTION}()")
    _run(f"DROP FUNCTION {PRACTICE_SCOPE_FUNCTION}()")
    _run(scope_guard(practice_drafts=False))
    _drop_copies()
    op.drop_index(PRACTICE_DRAFT_INDEX, table_name=DRAFTS)
    op.alter_column(DRAFTS, "project_id", existing_type=sa.String(ID_LENGTH), nullable=False)
    op.drop_table(JOBS)
    op.drop_table(PRACTICE_RULES)
