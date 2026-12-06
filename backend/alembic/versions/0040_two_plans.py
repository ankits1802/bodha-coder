import json

import sqlalchemy as sa
from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None

TABLE = "practices"
TIER_CHECK = "ck_practices_service_tier_allowed"
RETIRED_TIER = "queries"
MOVED_TO = "complete"
TIERS_BEFORE = ("coding", "queries", "complete")
TIERS_AFTER = ("coding", "complete")
MOVED_TO_RATE_CENTS = 50
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
TIER_CHANGED = "service tier changed"
SYSTEM_ACTOR = "Bodha"
TIER_CHANGE = [{"field": "service_tier", "before": RETIRED_TIER, "after": MOVED_TO}]
CHANGES = f"'{json.dumps(TIER_CHANGE)}'::jsonb"
MOVE = sa.text(
    f"UPDATE {TABLE} SET service_tier = '{MOVED_TO}' WHERE service_tier = '{RETIRED_TIER}' "
    "RETURNING id, chart_rate_cents"
)
RECORD = sa.text(
    "INSERT INTO activity (id, actor_id, actor_name, action, practice_id, detail, changes) "
    f"VALUES (gen_random_uuid()::text, NULL, :actor, :action, :practice_id, :detail, {CHANGES})"
)
MOVED_RECORDS = (
    f"SELECT count(*) FROM activity WHERE action = '{TIER_CHANGED}' AND actor_id IS NULL AND changes @> {CHANGES}"
)
DOWNGRADE_REFUSED = "0040 moved practices from Coding and feedback to Complete and is not downgraded"


def allowed(tiers: tuple[str, ...]) -> str:
    return f"service_tier IN ({', '.join(repr(tier) for tier in tiers)})"


def moved_detail(rate_cents: int | None) -> str:
    return f"{MOVED_TO}, {MOVED_TO_RATE_CENTS if rate_cents is None else rate_cents} cents per chart"


def move_practices(bind: sa.Connection) -> list[str]:
    moved = bind.execute(MOVE).all()
    for practice_id, rate_cents in moved:
        values = {"actor": SYSTEM_ACTOR, "action": TIER_CHANGED, "practice_id": practice_id}
        bind.execute(RECORD, {**values, "detail": moved_detail(rate_cents)})
    return [practice_id for practice_id, _ in moved]


def upgrade() -> None:
    bind = op.get_bind()
    bind.exec_driver_sql(LOCK_TIMEOUT)
    op.drop_constraint(op.f(TIER_CHECK), TABLE, type_="check")
    move_practices(bind)
    op.create_check_constraint(op.f(TIER_CHECK), TABLE, allowed(TIERS_AFTER))


def downgrade() -> None:
    bind = op.get_bind()
    if bind.scalar(sa.text(MOVED_RECORDS)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    bind.exec_driver_sql(LOCK_TIMEOUT)
    op.drop_constraint(op.f(TIER_CHECK), TABLE, type_="check")
    op.create_check_constraint(op.f(TIER_CHECK), TABLE, allowed(TIERS_BEFORE))
