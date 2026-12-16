import sqlalchemy as sa
from alembic import op

revision = "0069"
down_revision = "0059"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
PRACTICES = "practices"
PAYS_UNTIL = "organization_pays_until"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.add_column(PRACTICES, sa.Column(PAYS_UNTIL, sa.Date(), nullable=True))


def downgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.drop_column(PRACTICES, PAYS_UNTIL)
