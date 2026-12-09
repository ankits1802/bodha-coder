from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None

NOTES = "notes"
VISIT_INDEX = "ix_notes_visit"
VISIT_COLUMNS = ("practice_id", "service_date", "provider_id")
CREATE = f"CREATE INDEX CONCURRENTLY {VISIT_INDEX} ON {NOTES} ({', '.join(VISIT_COLUMNS)})"
DROP = f"DROP INDEX CONCURRENTLY {VISIT_INDEX}"


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.get_bind().exec_driver_sql(CREATE)


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.get_bind().exec_driver_sql(DROP)
