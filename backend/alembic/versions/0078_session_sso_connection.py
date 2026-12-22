import sqlalchemy as sa
from alembic import op

revision = "0078"
down_revision = "0077"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
SESSIONS = "sessions"
CONNECTION = "sso_connection_id"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.add_column(SESSIONS, sa.Column(CONNECTION, sa.String(36), nullable=True))


def downgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.drop_column(SESSIONS, CONNECTION)
