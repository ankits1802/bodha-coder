from alembic import op

revision = "0049"
down_revision = "0048"
branch_labels = None
depends_on = None

NOTES = "notes"
AUDIT_RISK_REASON = "audit_risk"
OLD_HEADLINE = "High audit risk"
NEW_HEADLINE = "Critical audit risk"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
RENAME = f"UPDATE {NOTES} SET headline = '{{new}}' WHERE lane_reason = '{AUDIT_RISK_REASON}' AND headline = '{{old}}'"


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    _run(RENAME.format(new=NEW_HEADLINE, old=OLD_HEADLINE))


def downgrade() -> None:
    _run(LOCK_TIMEOUT)
    _run(RENAME.format(new=OLD_HEADLINE, old=NEW_HEADLINE))


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)
