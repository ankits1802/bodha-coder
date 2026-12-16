import sqlalchemy as sa
from alembic import op

revision = "0064"
down_revision = "0062"
branch_labels = None
depends_on = None

TOKENS = "user_tokens"
MEMBERSHIPS = "practice_memberships"
PRACTICES = "practices"
LINK_PRACTICE = "practice_id"
INVITED_NAME = "invited_name"
ID_LENGTH = 36
NAME_LENGTH = 120
PRACTICE_KEY = "fk_user_tokens_practice_id_practices"
PRACTICE_INDEX = "ix_user_tokens_practice_id"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
BIND_SOLE_INVITATIONS = (
    "UPDATE user_tokens AS sent SET practice_id = member.practice_id "
    "FROM practice_memberships AS member "
    "WHERE sent.purpose = 'invite' AND sent.used_at IS NULL AND sent.practice_id IS NULL "
    "AND member.user_id = sent.user_id AND member.status = 'invited' AND member.ended_at IS NULL "
    "AND (SELECT count(*) FROM practice_memberships AS other "
    "WHERE other.user_id = sent.user_id AND other.status = 'invited' AND other.ended_at IS NULL) = 1"
)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    op.add_column(TOKENS, sa.Column(LINK_PRACTICE, sa.String(ID_LENGTH), nullable=True))
    op.create_foreign_key(PRACTICE_KEY, TOKENS, PRACTICES, [LINK_PRACTICE], ["id"])
    op.create_index(PRACTICE_INDEX, TOKENS, [LINK_PRACTICE])
    op.add_column(MEMBERSHIPS, sa.Column(INVITED_NAME, sa.String(NAME_LENGTH), nullable=True))
    _run(BIND_SOLE_INVITATIONS)


def downgrade() -> None:
    _run(LOCK_TIMEOUT)
    op.drop_column(MEMBERSHIPS, INVITED_NAME)
    op.drop_index(PRACTICE_INDEX, table_name=TOKENS)
    op.drop_constraint(PRACTICE_KEY, TOKENS, type_="foreignkey")
    op.drop_column(TOKENS, LINK_PRACTICE)
