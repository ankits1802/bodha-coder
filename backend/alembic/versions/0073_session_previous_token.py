import sqlalchemy as sa
from alembic import op

revision = "0073"
down_revision = "0072"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
SESSIONS = "sessions"
PREVIOUS_HASH, HASH_LENGTH = "previous_hash", 64
ROTATED_AT = "rotated_at"
PREVIOUS_INDEX = "ix_sessions_previous_hash"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.add_column(SESSIONS, sa.Column(PREVIOUS_HASH, sa.String(HASH_LENGTH), nullable=True))
    op.add_column(SESSIONS, sa.Column(ROTATED_AT, sa.DateTime(timezone=True), nullable=True))
    op.create_index(PREVIOUS_INDEX, SESSIONS, [PREVIOUS_HASH])


def downgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.drop_index(PREVIOUS_INDEX, table_name=SESSIONS)
    op.drop_column(SESSIONS, ROTATED_AT)
    op.drop_column(SESSIONS, PREVIOUS_HASH)
