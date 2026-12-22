import sqlalchemy as sa
from alembic import op

revision = "0076"
down_revision = "0074"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
NOTES = "notes"
CLEARED_ANALYSIS = "compliance_cleared_analysis_id"
KEEP_CLEARED_NOTES_THAT_WAIT = (
    "UPDATE notes SET compliance_cleared_analysis_id = current_analysis_id "
    "WHERE compliance_cleared_by IS NOT NULL AND (returned_at IS NOT NULL OR EXISTS ("
    "SELECT 1 FROM addendum_requests AS asked WHERE asked.note_id = notes.id AND asked.status = 'sent' "
    "AND asked.sent_by = notes.compliance_cleared_by AND asked.analysis_id = notes.current_analysis_id))"
)


def upgrade() -> None:
    op.execute(LOCK_TIMEOUT)
    op.add_column(NOTES, sa.Column(CLEARED_ANALYSIS, sa.String(36), nullable=True))
    op.execute(KEEP_CLEARED_NOTES_THAT_WAIT)


def downgrade() -> None:
    op.execute(LOCK_TIMEOUT)
    op.drop_column(NOTES, CLEARED_ANALYSIS)
