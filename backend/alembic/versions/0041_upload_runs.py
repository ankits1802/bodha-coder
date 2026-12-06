import sqlalchemy as sa
from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None

BATCHES = "batches"
RUN_COLUMN = "upload_run"
RUN_LENGTH = 36
BY_PRACTICE = "ix_batches_practice_id"
BY_PRACTICE_AND_TIME = "ix_batches_practice_created"
BY_RUN = "ix_batches_upload_run"
RUN_KNOWN = "upload_run IS NOT NULL"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    op.add_column(BATCHES, sa.Column(RUN_COLUMN, sa.String(RUN_LENGTH), nullable=True))
    op.create_index(BY_PRACTICE_AND_TIME, BATCHES, ["practice_id", "created_at"])
    op.create_index(BY_RUN, BATCHES, [RUN_COLUMN], postgresql_where=sa.text(RUN_KNOWN))
    op.drop_index(BY_PRACTICE, table_name=BATCHES)


def downgrade() -> None:
    _run(LOCK_TIMEOUT)
    op.create_index(BY_PRACTICE, BATCHES, ["practice_id"])
    op.drop_index(BY_RUN, table_name=BATCHES)
    op.drop_index(BY_PRACTICE_AND_TIME, table_name=BATCHES)
    op.drop_column(BATCHES, RUN_COLUMN)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)
