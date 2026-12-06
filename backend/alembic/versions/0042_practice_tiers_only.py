import sqlalchemy as sa
from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None

TABLE = "practices"
RETIRED_TIER = "queries"
STORED_TIERS = ("coding", "queries", "complete")
PRACTICE_TIERS = ("coding", "complete")
WIDE_CHECK = "ck_practices_service_tier_allowed"
PRACTICE_TIER_CHECK = "ck_practices_practice_tier_allowed"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
LEFT_ON_RETIRED = f"SELECT count(*) FROM {TABLE} WHERE service_tier = '{RETIRED_TIER}'"
UPGRADE_REFUSED = (
    "practices still on Coding and feedback ('queries'): {count}; 0042 allows only Coding and Complete, so it "
    "stops here and changes nothing. Move them to Complete the way 0040 does (DEPLOY.md, Two plans, step 3) and "
    f"migrate again. List them with: SELECT id, name FROM {TABLE} WHERE service_tier = '{RETIRED_TIER}'"
)


def tier_check(tiers: tuple[str, ...]) -> str:
    return f"service_tier IN ({', '.join(repr(tier) for tier in tiers)})"


def replacing(old: str, new: str, tiers: tuple[str, ...]) -> tuple[str, ...]:
    return (
        f"ALTER TABLE {TABLE} ADD CONSTRAINT {new} CHECK ({tier_check(tiers)}) NOT VALID",
        f"ALTER TABLE {TABLE} VALIDATE CONSTRAINT {new}",
        f"ALTER TABLE {TABLE} DROP CONSTRAINT {old}",
    )


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    left = op.get_bind().scalar(sa.text(LEFT_ON_RETIRED))
    if left:
        raise RuntimeError(UPGRADE_REFUSED.format(count=left))
    for statement in replacing(WIDE_CHECK, PRACTICE_TIER_CHECK, PRACTICE_TIERS):
        _run(statement)


def downgrade() -> None:
    _run(LOCK_TIMEOUT)
    for statement in replacing(PRACTICE_TIER_CHECK, WIDE_CHECK, STORED_TIERS):
        _run(statement)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)
