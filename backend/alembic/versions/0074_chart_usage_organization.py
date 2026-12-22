import sqlalchemy as sa
from alembic import op

revision = "0074"
down_revision = "0073"
branch_labels = None
depends_on = None

LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
USAGES = "chart_usages"
PAYER = "organization_id"
PAYER_KEY = "fk_chart_usages_organization_id_organizations"
PAYER_INDEX = "ix_chart_usages_organization"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.add_column(USAGES, sa.Column(PAYER, sa.String(36), nullable=True))
    op.create_foreign_key(PAYER_KEY, USAGES, "organizations", [PAYER], ["id"])
    op.create_index(PAYER_INDEX, USAGES, [PAYER])


def downgrade() -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.drop_index(PAYER_INDEX, USAGES)
    op.drop_constraint(PAYER_KEY, USAGES, type_="foreignkey")
    op.drop_column(USAGES, PAYER)
