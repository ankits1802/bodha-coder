import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

USAGES = "chart_usages"
CHARGES = "paypal_charges"
ITEMS = "paypal_charge_items"
ATTEMPTS = "paypal_charge_attempts"
NEW_TABLES = (CHARGES, ITEMS, ATTEMPTS)
RUNTIME_ROLE = "bodha_runtime"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
NOW = sa.text("clock_timestamp()")
TRIGGERS = ("bodha_append_only", "bodha_stamp", "bodha_no_truncate")
PROCESSORS = ("stripe", "paypal")
DEFAULT_PROCESSOR = "stripe"
OUTCOMES = ("completed", "pending", "declined", "unanswered")
DETAIL_LENGTH = 200
PURGE_ANCHOR = "    'DELETE FROM chart_usage_sends WHERE practice_id = $1',\n"
PURGE_STEPS = (
    "    'DELETE FROM paypal_charge_attempts WHERE practice_id = $1',\n"
    "    'DELETE FROM paypal_charge_items WHERE practice_id = $1',\n"
    "    'DELETE FROM paypal_charges WHERE practice_id = $1',\n"
)
KEPT_DATA = (
    "SELECT (SELECT count(*) FROM paypal_charges) + (SELECT count(*) FROM chart_usages WHERE processor <> 'stripe')"
)


def purge_with_paypal_charges(definition: str) -> str:
    if definition.count(PURGE_ANCHOR) != 1 or PURGE_STEPS in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(PURGE_ANCHOR, PURGE_STEPS + PURGE_ANCHOR, 1)


def purge_without_paypal_charges(definition: str) -> str:
    if definition.count(PURGE_STEPS) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the PayPal charge steps")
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


def _charge_link(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(["charge_id"], [f"{CHARGES}.id"], name=op.f(f"fk_{table}_charge_id_{CHARGES}"))


def _create_charges() -> None:
    op.create_table(
        CHARGES,
        *_ledger(CHARGES),
        sa.Column("payment_token", sa.String(255), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("charts", sa.Integer(), nullable=False),
        sa.UniqueConstraint("payment_token", "practice_id", "period_end", name=op.f(f"uq_{CHARGES}_payment_token")),
        _check(CHARGES, "amount_min", "amount_cents > 0"),
        _check(CHARGES, "charts_min", "charts > 0"),
    )


def _create_items() -> None:
    op.create_table(
        ITEMS,
        *_ledger(ITEMS),
        sa.Column("charge_id", sa.String(36), nullable=False),
        sa.Column("usage_id", sa.String(36), nullable=False),
        _charge_link(ITEMS),
        sa.ForeignKeyConstraint(["usage_id"], [f"{USAGES}.id"], name=op.f(f"fk_{ITEMS}_usage_id_{USAGES}")),
        sa.UniqueConstraint("usage_id", name=op.f(f"uq_{ITEMS}_usage_id")),
    )
    op.create_index("ix_paypal_charge_items_charge", ITEMS, ["charge_id"])


def _create_attempts() -> None:
    op.create_table(
        ATTEMPTS,
        *_ledger(ATTEMPTS),
        sa.Column("charge_id", sa.String(36), nullable=False),
        sa.Column("request_id", sa.String(80), nullable=False),
        sa.Column("outcome", sa.String(12), nullable=False),
        sa.Column("order_id", sa.String(64), nullable=True),
        sa.Column("detail", sa.String(DETAIL_LENGTH), nullable=True),
        _charge_link(ATTEMPTS),
        _check(ATTEMPTS, "outcome_allowed", allowed("outcome", OUTCOMES)),
    )
    op.create_index("ix_paypal_charge_attempts_charge", ATTEMPTS, ["charge_id", "created_at"])


def _protect(table: str) -> None:
    _run(
        f"CREATE TRIGGER bodha_append_only BEFORE UPDATE OR DELETE ON {table} "
        "FOR EACH ROW EXECUTE FUNCTION bodha_reject_change()"
    )
    _run(f"CREATE TRIGGER bodha_stamp BEFORE INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION bodha_stamp('created_at')")
    _run(f"CREATE TRIGGER bodha_no_truncate BEFORE TRUNCATE ON {table} EXECUTE FUNCTION bodha_reject_change()")


def upgrade() -> None:
    op.add_column(
        USAGES,
        sa.Column("processor", sa.String(8), nullable=False, server_default=sa.text(f"'{DEFAULT_PROCESSOR}'")),
    )
    op.create_check_constraint(op.f(f"ck_{USAGES}_processor_allowed"), USAGES, allowed("processor", PROCESSORS))
    _create_charges()
    _create_items()
    _create_attempts()
    for table in NEW_TABLES:
        _protect(table)
    if _runtime_role_exists():
        _run(f"GRANT SELECT, INSERT ON {', '.join(NEW_TABLES)} TO {RUNTIME_ROLE}")
    _run(purge_with_paypal_charges(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(KEPT_DATA)):
        raise RuntimeError("PayPal charges exist; the earlier schema cannot hold them")
    _run(purge_without_paypal_charges(_purge_definition()))
    for table in reversed(NEW_TABLES):
        for trigger in TRIGGERS:
            _run(f"DROP TRIGGER {trigger} ON {table}")
    op.drop_index("ix_paypal_charge_attempts_charge", table_name=ATTEMPTS)
    op.drop_table(ATTEMPTS)
    op.drop_index("ix_paypal_charge_items_charge", table_name=ITEMS)
    op.drop_table(ITEMS)
    op.drop_table(CHARGES)
    op.drop_constraint(op.f(f"ck_{USAGES}_processor_allowed"), USAGES, type_="check")
    op.drop_column(USAGES, "processor")
