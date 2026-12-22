import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0079"
down_revision = "0078"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
CLAIM_DETAILS = "claim_details"
COLUMNS = (
    ("facility_id", sa.String(36)),
    ("admission_date", sa.Date()),
    ("referring_last", sa.String(60)),
    ("referring_first", sa.String(35)),
    ("referring_npi", sa.String(10)),
    ("clia_number", sa.String(10)),
    ("drugs", JSONB()),
)


def upgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    for name, kind in COLUMNS:
        op.add_column(CLAIM_DETAILS, sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    for name, _ in reversed(COLUMNS):
        op.drop_column(CLAIM_DETAILS, name)
