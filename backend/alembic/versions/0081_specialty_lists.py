import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0081"
down_revision = "0080"
branch_labels = None
depends_on = None

LISTS, RULES = "specialty_lists", "audit_project_rules"
RULE_WRITTEN_ONCE = (
    "id",
    "created_at",
    "practice_id",
    "project_id",
    "draft_id",
    "kind",
    "source",
    "created_by",
    "practice_rule_id",
)
PRESET_WRITTEN_ONCE = (*RULE_WRITTEN_ONCE, "preset_rule")
EXCLUDED_TOGETHER = f"ck_{RULES}_excluded_together"
EXCLUDED_PAIR = "(excluded_at IS NULL) = (excluded_by IS NULL) "
EXCLUDED_BEFORE = EXCLUDED_PAIR + "AND (excluded_at IS NULL OR practice_rule_id IS NOT NULL)"
EXCLUDED_AFTER = EXCLUDED_PAIR + "AND (excluded_at IS NULL OR practice_rule_id IS NOT NULL OR preset_rule IS NOT NULL)"
ADDED_CHECKS = {
    f"ck_{RULES}_draft_or_preset": "(draft_id IS NULL) = (preset_rule IS NOT NULL)",
    f"ck_{RULES}_one_origin": "practice_rule_id IS NULL OR preset_rule IS NULL",
}
PRESET_UNIQUE = "uq_audit_project_rules_project_preset"
RUNTIME_ROLE = "bodha_runtime"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
PURGE_ANCHOR = "    'DELETE FROM file_reads WHERE practice_id = $1',\n"
PURGE_STEP = f"    'DELETE FROM {LISTS} WHERE practice_id = $1',\n"
KEPT_DATA = f"SELECT (SELECT count(*) FROM {LISTS}) + (SELECT count(*) FROM {RULES} WHERE preset_rule IS NOT NULL)"
DOWNGRADE_REFUSED = "specialty lists or rules copied from them are stored; 0081 is not downgraded"


def purge_with_lists(definition: str) -> str:
    if definition.count(PURGE_ANCHOR) != 1 or PURGE_STEP in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(PURGE_ANCHOR, PURGE_STEP + PURGE_ANCHOR, 1)


def purge_without_lists(definition: str) -> str:
    if definition.count(PURGE_STEP) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the specialty list step")
    return definition.replace(PURGE_STEP, "", 1)


def write_once(columns: tuple[str, ...]) -> str:
    guarded = ", ".join(f"'{column}'" for column in columns)
    return (
        f"CREATE OR REPLACE TRIGGER bodha_write_once BEFORE UPDATE ON {RULES} "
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


def _id(name: str, *, nullable: bool = False) -> sa.Column:
    return sa.Column(name, sa.String(36), nullable=nullable)


def _key(column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=op.f(f"fk_{LISTS}_{column}_{target}"))


def _create_lists() -> None:
    op.create_table(
        LISTS,
        _id("id"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("clock_timestamp()")
        ),
        _id("practice_id"),
        sa.Column("specialty", sa.String(60), nullable=False),
        _id("provider_id", nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("restored", sa.Boolean(), nullable=False),
        sa.Column("codes", JSONB(), nullable=False),
        sa.Column("rules", JSONB(), nullable=False),
        _id("actor_id"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{LISTS}")),
        _key("practice_id", "practices"),
        _key("provider_id", "providers"),
        _key("actor_id", "users"),
        sa.UniqueConstraint(
            "practice_id",
            "specialty",
            "provider_id",
            "revision",
            name="uq_specialty_lists_scope_revision",
            postgresql_nulls_not_distinct=True,
        ),
        sa.CheckConstraint("revision > 0", name=op.f(f"ck_{LISTS}_revision_counts")),
    )
    for column in ("provider_id", "actor_id"):
        op.create_index(f"ix_{LISTS}_{column}", LISTS, [column])


def _protect_lists() -> None:
    _run(
        f"CREATE TRIGGER bodha_append_only BEFORE UPDATE OR DELETE ON {LISTS} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()"
    )
    _run(f"CREATE TRIGGER bodha_stamp BEFORE INSERT ON {LISTS} FOR EACH ROW EXECUTE FUNCTION bodha_stamp('created_at')")
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {LISTS} EXECUTE FUNCTION bodha_reject_change()")
    if _runtime_role_exists():
        _run(f"GRANT SELECT, INSERT ON {LISTS} TO {RUNTIME_ROLE}")


def _set_check(name: str, rule: str) -> None:
    op.create_check_constraint(op.f(name), RULES, rule)


def _add_presets() -> None:
    op.add_column(RULES, sa.Column("preset_rule", sa.String(120), nullable=True))
    op.alter_column(RULES, "draft_id", existing_type=sa.String(36), nullable=True)
    op.drop_constraint(op.f(EXCLUDED_TOGETHER), RULES, type_="check")
    _set_check(EXCLUDED_TOGETHER, EXCLUDED_AFTER)
    for name, rule in ADDED_CHECKS.items():
        _set_check(name, rule)
    op.create_unique_constraint(op.f(PRESET_UNIQUE), RULES, ["project_id", "preset_rule"])
    _run(write_once(PRESET_WRITTEN_ONCE))


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _create_lists()
    _protect_lists()
    _add_presets()
    _run(purge_with_lists(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(LOCK_TIMEOUT)
    _run(purge_without_lists(_purge_definition()))
    _run(write_once(RULE_WRITTEN_ONCE))
    op.drop_constraint(op.f(PRESET_UNIQUE), RULES, type_="unique")
    for name in (*ADDED_CHECKS, EXCLUDED_TOGETHER):
        op.drop_constraint(op.f(name), RULES, type_="check")
    _set_check(EXCLUDED_TOGETHER, EXCLUDED_BEFORE)
    op.alter_column(RULES, "draft_id", existing_type=sa.String(36), nullable=False)
    op.drop_column(RULES, "preset_rule")
    op.drop_table(LISTS)
