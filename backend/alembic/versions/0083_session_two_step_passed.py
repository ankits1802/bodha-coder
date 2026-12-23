import sqlalchemy as sa
from alembic import op

revision = "0083"
down_revision = "0082"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
SESSIONS = "sessions"
TWO_STEP_PASSED = "two_step_passed"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.add_column(SESSIONS, sa.Column(TWO_STEP_PASSED, sa.Boolean(), nullable=True))


def downgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.drop_column(SESSIONS, TWO_STEP_PASSED)
