import sqlalchemy as sa
from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None

ATTESTATIONS = "provider_attestations"
ONE_LEVEL_ANSWER = "uq_provider_attestations_level_request"
LEVEL_ANSWERS_ONLY = "purpose = 'level_change'"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
HOLD_ANSWERS = f"LOCK TABLE {ATTESTATIONS} IN SHARE MODE"
DOUBLED_ANSWERS = f"""
SELECT count(*) FROM (
    SELECT request_id FROM {ATTESTATIONS}
    WHERE {LEVEL_ANSWERS_ONLY}
    GROUP BY request_id
    HAVING count(*) > 1
) AS doubled
"""
UPGRADE_REFUSED = (
    "{count} visit-level requests carry more than one provider answer in provider_attestations; "
    "0038 removes no record, so it stops here. List them with: SELECT request_id, count(*) FROM "
    f"{ATTESTATIONS} WHERE {LEVEL_ANSWERS_ONLY} GROUP BY request_id HAVING count(*) > 1"
)


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _run(HOLD_ANSWERS)
    doubled = op.get_bind().scalar(sa.text(DOUBLED_ANSWERS))
    if doubled:
        raise RuntimeError(UPGRADE_REFUSED.format(count=doubled))
    op.create_index(
        ONE_LEVEL_ANSWER, ATTESTATIONS, ["request_id"], unique=True, postgresql_where=sa.text(LEVEL_ANSWERS_ONLY)
    )


def downgrade() -> None:
    _run(LOCK_TIMEOUT)
    op.drop_index(ONE_LEVEL_ANSWER, table_name=ATTESTATIONS)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)
