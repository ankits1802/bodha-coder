import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

USAGES = "chart_usages"
SENDS = "chart_usage_sends"
NEW_TABLES = (USAGES, SENDS)
RUNTIME_ROLE = "bodha_runtime"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
NOW = sa.text("clock_timestamp()")
TRIGGERS = ("bodha_append_only", "bodha_stamp", "bodha_no_truncate")
TIERS = ("coding", "queries", "complete")
OUTCOMES = ("sent", "failed", "skipped")
DETAIL_LENGTH = 200
PER_CHART = "per_chart"
SEAT_PLANS = ("essentials", "professional")
PLAN_TABLES = ("practices", "organizations", "subscriptions")
EARLIER_PAID_PLAN = "professional"
PURGE_ANCHOR = "    'DELETE FROM note_returns WHERE practice_id = $1',\n"
PURGE_STEPS = (
    "    'DELETE FROM chart_usage_sends WHERE practice_id = $1',\n"
    "    'DELETE FROM chart_usages WHERE practice_id = $1',\n"
)
KEPT_DATA = "SELECT (SELECT count(*) FROM chart_usages) + (SELECT count(*) FROM chart_usage_sends)"


def purge_with_chart_usage(definition: str) -> str:
    if definition.count(PURGE_ANCHOR) != 1 or PURGE_STEPS in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(PURGE_ANCHOR, PURGE_STEPS + PURGE_ANCHOR, 1)


def purge_without_chart_usage(definition: str) -> str:
    if definition.count(PURGE_STEPS) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the chart usage steps")
    return definition.replace(PURGE_STEPS, "", 1)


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


def _ledger(table: str) -> list[sa.SchemaItem]:
    return [
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("practice_id", sa.String(36), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(["practice_id"], ["practices.id"], name=op.f(f"fk_{table}_practice_id_practices")),
    ]


def _check(table: str, name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_{table}_{name}"))


def _create_usages() -> None:
    op.create_table(
        USAGES,
        *_ledger(USAGES),
        sa.Column("note_id", sa.String(36), nullable=False),
        sa.Column("tier", sa.String(16), nullable=False),
        sa.Column("rate_cents", sa.Integer(), nullable=False),
        sa.Column("standard_rate", sa.Boolean(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["note_id"], ["notes.id"], name=op.f(f"fk_{USAGES}_note_id_notes")),
        sa.UniqueConstraint("note_id", name=op.f(f"uq_{USAGES}_note_id")),
        _check(USAGES, "tier_allowed", allowed("tier", TIERS)),
        _check(USAGES, "rate_min", "rate_cents >= 0"),
    )
    op.create_index("ix_chart_usages_practice", USAGES, ["practice_id", "read_at"])


def _create_sends() -> None:
    op.create_table(
        SENDS,
        *_ledger(SENDS),
        sa.Column("usage_id", sa.String(36), nullable=False),
        sa.Column("outcome", sa.String(8), nullable=False),
        sa.Column("detail", sa.String(DETAIL_LENGTH), nullable=True),
        sa.ForeignKeyConstraint(["usage_id"], [f"{USAGES}.id"], name=op.f(f"fk_{SENDS}_usage_id_{USAGES}")),
        _check(SENDS, "outcome_allowed", allowed("outcome", OUTCOMES)),
    )
    op.create_index("ix_chart_usage_sends_usage", SENDS, ["usage_id", "created_at"])


def _protect(table: str) -> None:
    _run(
        f"CREATE TRIGGER bodha_append_only BEFORE UPDATE OR DELETE ON {table} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()"
    )
    _run(f"CREATE TRIGGER bodha_stamp BEFORE INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION bodha_stamp('created_at')")
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {table} EXECUTE FUNCTION bodha_reject_change()")


def _rename_plans(old: tuple[str, ...], new: str) -> None:
    for table in PLAN_TABLES:
        op.execute(
            sa.text(f"UPDATE {table} SET plan = :new WHERE plan IN :old").bindparams(
                sa.bindparam("old", expanding=True), new=new, old=list(old)
            )
        )


def upgrade() -> None:
    _rename_plans(SEAT_PLANS, PER_CHART)
    op.execute(sa.text("UPDATE subscriptions SET interval = 'monthly'"))
    op.drop_constraint(op.f("ck_subscriptions_quantity_min"), "subscriptions", type_="check")
    op.drop_column("subscriptions", "quantity")
    _create_usages()
    _create_sends()
    for table in NEW_TABLES:
        _protect(table)
    if _runtime_role_exists():
        _run(f"GRANT SELECT, INSERT ON {', '.join(NEW_TABLES)} TO {RUNTIME_ROLE}")
    _run(purge_with_chart_usage(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError("chart usage exists; the earlier schema cannot hold it")
    _run(purge_without_chart_usage(_purge_definition()))
    for table in NEW_TABLES:
        for trigger in TRIGGERS:
            _run(f"DROP TRIGGER {trigger} ON {table}")
    op.drop_index("ix_chart_usage_sends_usage", table_name=SENDS)
    op.drop_table(SENDS)
    op.drop_index("ix_chart_usages_practice", table_name=USAGES)
    op.drop_table(USAGES)
    op.add_column("subscriptions", sa.Column("quantity", sa.Integer(), nullable=False, server_default=sa.text("1")))
    op.create_check_constraint(op.f("ck_subscriptions_quantity_min"), "subscriptions", "quantity >= 1")
    _rename_plans((PER_CHART,), EARLIER_PAID_PLAN)
