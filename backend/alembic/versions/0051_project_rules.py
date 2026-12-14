import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0051"
down_revision = "0050"
branch_labels = None
depends_on = None

DRAFTS = "audit_rule_drafts"
RULES = "audit_project_rules"
HITS = "audit_rule_hits"
PROJECTS = "audit_projects"
NOTES = "notes"
ID_LENGTH = 36
KIND_LENGTH = 32
SOURCE_LENGTH = 2000
MODEL_LENGTH = 60
STATUS_LENGTH = 10
PROPOSED, APPROVED, REMOVED = "proposed", "approved", "removed"
STATUSES = (PROPOSED, APPROVED, REMOVED)
RUNTIME_ROLE = "bodha_runtime"
NOW = sa.text("clock_timestamp()")
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
RULE_WRITTEN_ONCE = ("id", "created_at", "practice_id", "project_id", "draft_id", "kind", "source", "created_by")
RULE_UPDATES = (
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
HIT_SCOPE_FUNCTION = "bodha_hit_in_project"
SCOPE_TRIGGER = "bodha_rule_scope"
CREATE_SCOPE_GUARD = (
    f"CREATE OR REPLACE FUNCTION {SCOPE_FUNCTION}() RETURNS trigger\n"
    "LANGUAGE plpgsql AS $body$\n"
    "BEGIN\n"
    "  IF NOT bodha_maintenance(TG_RELID) AND NOT EXISTS (\n"
    f"    SELECT 1 FROM {PROJECTS} WHERE id = NEW.project_id AND practice_id = NEW.practice_id\n"
    "  ) THEN\n"
    "    RAISE EXCEPTION 'bodha: % refused on %; a row belongs to a bulk audit of its practice', TG_OP, TG_TABLE_NAME\n"
    "      USING ERRCODE = 'insufficient_privilege';\n"
    "  END IF;\n"
    "  RETURN NEW;\n"
    "END\n"
    "$body$"
)
CREATE_HIT_SCOPE_GUARD = (
    f"CREATE OR REPLACE FUNCTION {HIT_SCOPE_FUNCTION}() RETURNS trigger\n"
    "LANGUAGE plpgsql AS $body$\n"
    "BEGIN\n"
    "  IF NOT bodha_maintenance(TG_RELID) AND NOT (\n"
    f"    EXISTS (SELECT 1 FROM {NOTES} WHERE id = NEW.note_id AND project_id = NEW.project_id\n"
    "      AND practice_id = NEW.practice_id)\n"
    f"    AND EXISTS (SELECT 1 FROM {RULES} WHERE id = NEW.rule_id AND project_id = NEW.project_id)\n"
    "  ) THEN\n"
    "    RAISE EXCEPTION 'bodha: % refused on %; a hit joins a rule and a note of one audit', TG_OP, TG_TABLE_NAME\n"
    "      USING ERRCODE = 'insufficient_privilege';\n"
    "  END IF;\n"
    "  RETURN NEW;\n"
    "END\n"
    "$body$"
)
DRAFT_TRIGGERS = ("bodha_append_only", "bodha_stamp", "bodha_no_truncate", SCOPE_TRIGGER)
RULE_TRIGGERS = ("bodha_no_delete", "bodha_write_once", SCOPE_TRIGGER)
HIT_TRIGGERS = (SCOPE_TRIGGER,)
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
NOTES_ANCHOR = "    'DELETE FROM notes WHERE practice_id = $1',\n"
RULE_STEPS = (
    f"    'DELETE FROM {HITS} WHERE practice_id = $1',\n"
    f"    'DELETE FROM {RULES} WHERE practice_id = $1',\n"
    f"    'DELETE FROM {DRAFTS} WHERE practice_id = $1',\n"
)
KEPT_DATA = f"SELECT (SELECT count(*) FROM {DRAFTS}) + (SELECT count(*) FROM {RULES})"
DOWNGRADE_REFUSED = "project rules or their drafts exist; 0051 is not downgraded"


def allowed(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


def purge_with_rules(definition: str) -> str:
    steps = "".join(RULE_STEPS)
    if definition.count(NOTES_ANCHOR) != 1 or steps in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(NOTES_ANCHOR, steps + NOTES_ANCHOR, 1)


def purge_without_rules(definition: str) -> str:
    steps = "".join(RULE_STEPS)
    if definition.count(steps) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the project rule steps")
    return definition.replace(steps, "", 1)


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


def _created(*, stamped: bool) -> sa.Column:
    default = NOW if stamped else None
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=default)


def _create_drafts() -> None:
    op.create_table(
        DRAFTS,
        _id("id"),
        _created(stamped=True),
        _id("practice_id"),
        _id("project_id"),
        _id("created_by"),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("answer", JSONB(), nullable=False),
        sa.Column("model", sa.String(MODEL_LENGTH), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_microusd", sa.BigInteger(), nullable=True),
        sa.Column("price_snapshot", JSONB(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{DRAFTS}")),
        _key(DRAFTS, "practice_id", "practices"),
        _key(DRAFTS, "project_id", PROJECTS),
        _key(DRAFTS, "created_by", "users"),
    )
    op.create_index("ix_audit_rule_drafts_project", DRAFTS, ["project_id", "created_at"])


def _when(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=True)


def _create_rules() -> None:
    op.create_table(
        RULES,
        _id("id"),
        _created(stamped=False),
        _id("practice_id"),
        _id("project_id"),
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
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{RULES}")),
        _key(RULES, "practice_id", "practices"),
        _key(RULES, "project_id", PROJECTS),
        _key(RULES, "draft_id", DRAFTS),
        *(_key(RULES, person, "users") for person in ("created_by", "approved_by", "edited_by", "removed_by")),
        sa.CheckConstraint(allowed("status", STATUSES), name=op.f(f"ck_{RULES}_status_allowed")),
        sa.CheckConstraint(
            f"(status = '{APPROVED}') = (approved_at IS NOT NULL AND approved_by IS NOT NULL)",
            name=op.f(f"ck_{RULES}_approved_together"),
        ),
        sa.CheckConstraint(
            f"(status = '{REMOVED}') = (removed_at IS NOT NULL)", name=op.f(f"ck_{RULES}_removed_together")
        ),
    )
    op.create_index("ix_audit_project_rules_project", RULES, ["project_id", "created_at"])


def _create_hits() -> None:
    op.create_table(
        HITS,
        _id("id"),
        _created(stamped=False),
        _id("practice_id"),
        _id("project_id"),
        _id("rule_id"),
        _id("note_id"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{HITS}")),
        _key(HITS, "practice_id", "practices"),
        _key(HITS, "project_id", PROJECTS),
        _key(HITS, "rule_id", RULES),
        _key(HITS, "note_id", NOTES),
        sa.UniqueConstraint("rule_id", "note_id", name="uq_audit_rule_hits_rule_note"),
    )
    op.create_index("ix_audit_rule_hits_project", HITS, ["project_id", "rule_id"])
    op.create_index("ix_audit_rule_hits_note", HITS, ["note_id"])


def _protect() -> None:
    _run(CREATE_SCOPE_GUARD)
    _run(CREATE_HIT_SCOPE_GUARD)
    guarded = ", ".join(f"'{column}'" for column in RULE_WRITTEN_ONCE)
    _trigger("bodha_append_only", "BEFORE UPDATE OR DELETE", DRAFTS, "bodha_reject_change()")
    _trigger("bodha_stamp", "BEFORE INSERT", DRAFTS, "bodha_stamp('created_at')")
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {DRAFTS} EXECUTE FUNCTION bodha_reject_change()")
    _trigger("bodha_no_delete", "BEFORE DELETE", RULES, "bodha_reject_change()")
    _trigger("bodha_write_once", "BEFORE UPDATE", RULES, f"bodha_write_once({guarded})")
    for table in (DRAFTS, RULES):
        _trigger(SCOPE_TRIGGER, "BEFORE INSERT", table, f"{SCOPE_FUNCTION}()")
    _trigger(SCOPE_TRIGGER, "BEFORE INSERT", HITS, f"{HIT_SCOPE_FUNCTION}()")


def _trigger(name: str, timing: str, table: str, function: str) -> None:
    _run(f"CREATE TRIGGER {name} {timing} ON {table} FOR EACH ROW EXECUTE FUNCTION {function}")


def _grant() -> None:
    if not _runtime_role_exists():
        return
    _run(f"GRANT SELECT, INSERT ON {DRAFTS}, {RULES} TO {RUNTIME_ROLE}")
    _run(f"GRANT UPDATE ({', '.join(RULE_UPDATES)}) ON {RULES} TO {RUNTIME_ROLE}")
    _run(f"GRANT SELECT, INSERT, DELETE ON {HITS} TO {RUNTIME_ROLE}")


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _create_drafts()
    _create_rules()
    _create_hits()
    _protect()
    _grant()
    _run(purge_with_rules(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(LOCK_TIMEOUT)
    _run(purge_without_rules(_purge_definition()))
    for table, triggers in ((HITS, HIT_TRIGGERS), (RULES, RULE_TRIGGERS), (DRAFTS, DRAFT_TRIGGERS)):
        for trigger in triggers:
            _run(f"DROP TRIGGER {trigger} ON {table}")
    _run(f"DROP FUNCTION {HIT_SCOPE_FUNCTION}()")
    _run(f"DROP FUNCTION {SCOPE_FUNCTION}()")
    op.drop_table(HITS)
    op.drop_table(RULES)
    op.drop_table(DRAFTS)
