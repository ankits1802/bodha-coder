import sqlalchemy as sa
from alembic import op

revision = "0072"
down_revision = "0069"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
MESSAGES = "provider_messages"
SENT_TO, SENT_TO_LENGTH = "sent_to", 320
RETIRED_AT = "retired_at"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.add_column(MESSAGES, sa.Column(SENT_TO, sa.String(SENT_TO_LENGTH), nullable=True))
    op.add_column(MESSAGES, sa.Column(RETIRED_AT, sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.drop_column(MESSAGES, RETIRED_AT)
    op.drop_column(MESSAGES, SENT_TO)
