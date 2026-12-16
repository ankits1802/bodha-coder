from alembic import op

revision = "0059"
down_revision = "0058"
branch_labels = None
depends_on = None

ANALYSES = "analyses"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
EARLIER_WRITTEN_ONCE = (
    "id",
    "note_id",
    "revision",
    "reason",
    "created_at",
    "report",
    "response_key",
    "prompt_key",
    "prompt_sha256",
    "document_key",
    "app_version",
    "generation",
    "model",
    "prompt_version",
    "input_tokens",
    "output_tokens",
    "finished_at",
    "cost_microusd",
    "price_snapshot",
)
SPEND_COUNTS = ("input_tokens", "output_tokens", "cost_microusd")
PRICES = "price_snapshot"
WRITTEN_ONCE = tuple(column for column in EARLIER_WRITTEN_ONCE if column not in (*SPEND_COUNTS, PRICES))
GROWS = "bodha_spend_only_grows"
DENIED = "USING ERRCODE = 'insufficient_privilege'"


def write_once(columns: tuple[str, ...]) -> str:
    guarded = ", ".join(f"'{column}'" for column in columns)
    return (
        f"CREATE OR REPLACE TRIGGER bodha_write_once BEFORE UPDATE ON {ANALYSES} "
        f"FOR EACH ROW EXECUTE FUNCTION bodha_write_once({guarded})"
    )


def count_grows(column: str) -> str:
    return f"OLD.{column} IS NULL OR coalesce(NEW.{column} >= OLD.{column}, false)"


def prices_kept(column: str) -> str:
    return f"coalesce(OLD.{column}, 'null'::jsonb) = 'null'::jsonb OR coalesce(NEW.{column} @> OLD.{column}, false)"


def _refuse_unless(column: str, condition: str) -> str:
    return (
        f"  IF NOT ({condition}) THEN\n"
        f"    RAISE EXCEPTION 'bodha: %.{column} only grows', TG_TABLE_NAME {DENIED};\n"
        "  END IF;\n"
    )


def spend_guard() -> str:
    checks = [_refuse_unless(column, count_grows(column)) for column in SPEND_COUNTS]
    checks.append(_refuse_unless(PRICES, prices_kept(PRICES)))
    return (
        f"CREATE OR REPLACE FUNCTION {GROWS}() RETURNS trigger\n"
        "LANGUAGE plpgsql AS $body$\n"
        "BEGIN\n"
        "  IF bodha_maintenance(TG_RELID) THEN\n"
        "    RETURN NEW;\n"
        "  END IF;\n" + "".join(checks) + "  RETURN NEW;\n"
        "END\n"
        "$body$"
    )


CREATE_TRIGGER = f"CREATE TRIGGER {GROWS} BEFORE UPDATE ON {ANALYSES} FOR EACH ROW EXECUTE FUNCTION {GROWS}()"
DROP_TRIGGER = f"DROP TRIGGER {GROWS} ON {ANALYSES}"
DROP_FUNCTION = f"DROP FUNCTION {GROWS}()"


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _run(spend_guard())
    _run(CREATE_TRIGGER)
    _run(write_once(WRITTEN_ONCE))


def downgrade() -> None:
    _run(LOCK_TIMEOUT)
    _run(write_once(EARLIER_WRITTEN_ONCE))
    _run(DROP_TRIGGER)
    _run(DROP_FUNCTION)
