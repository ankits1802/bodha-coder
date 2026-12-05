import sqlalchemy as sa
from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None

TABLE = "providers"
COLUMN = "removed_at"
REMOVED_INACTIVE = "ck_providers_removed_inactive"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column(COLUMN, sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(op.f(REMOVED_INACTIVE), TABLE, f"{COLUMN} IS NULL OR NOT active")


def downgrade() -> None:
    op.drop_constraint(op.f(REMOVED_INACTIVE), TABLE, type_="check")
    op.drop_column(TABLE, COLUMN)
