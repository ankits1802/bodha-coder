import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY

revision = "0077"
down_revision = "0076"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
ACCESS_LOG = "access_log"
NOTES_SEEN = "note_ids"
SEEN_INDEX = "ix_access_log_notes_seen"
CONTENT = """
CREATE OR REPLACE FUNCTION bodha_access_log_content(entry access_log) RETURNS text
LANGUAGE sql STABLE AS $body$
SELECT ({entry})::text
$body$
"""
ENTRY = """jsonb_build_array(
  entry.id, entry.practice_id, entry.chain_seq, bodha_utc_text(entry.created_at), entry.actor_kind,
  entry.actor_id, entry.actor_name, entry.action, entry.note_id, entry.detail, entry.ip, entry.user_agent
)"""
ENTRY_WITH_NOTES = f"""{ENTRY} || CASE WHEN entry.note_ids IS NULL THEN '[]'::jsonb
  ELSE jsonb_build_array(to_jsonb(entry.note_ids)) END"""


def upgrade() -> None:
    bind = op.get_bind()
    bind.exec_driver_sql(LOCK_TIMEOUT)
    op.add_column(ACCESS_LOG, sa.Column(NOTES_SEEN, ARRAY(sa.String(36)), nullable=True))
    bind.exec_driver_sql(CONTENT.format(entry=ENTRY_WITH_NOTES))
    op.create_index(
        SEEN_INDEX,
        ACCESS_LOG,
        [NOTES_SEEN],
        postgresql_using="gin",
        postgresql_where=sa.text(f"{NOTES_SEEN} IS NOT NULL"),
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.exec_driver_sql(LOCK_TIMEOUT)
    bind.exec_driver_sql(CONTENT.format(entry=ENTRY))
    op.drop_index(SEEN_INDEX, table_name=ACCESS_LOG)
    op.drop_column(ACCESS_LOG, NOTES_SEEN)
