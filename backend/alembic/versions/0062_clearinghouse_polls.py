import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0062"
down_revision = "0061"
branch_labels = None
depends_on = None

CONNECTIONS = "clearinghouse_connections"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
ERROR_LENGTH = 300
POLL_COLUMNS = ("polled_at", "poll_error", "read_failures")


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def poll_columns() -> list[sa.Column]:
    return [
        sa.Column("polled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("poll_error", sa.String(ERROR_LENGTH), nullable=True),
        sa.Column("read_failures", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    ]


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    for column in poll_columns():
        op.add_column(CONNECTIONS, column)


def downgrade() -> None:
    _run(LOCK_TIMEOUT)
    for column in reversed(POLL_COLUMNS):
        op.drop_column(CONNECTIONS, column)
