import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

TABLE = "practices"
TIERS = ("coding", "queries", "complete")
EXISTING_TIER = "complete"
MAX_RATE_CENTS = 10_000


def upgrade() -> None:
    op.add_column(
        TABLE, sa.Column("service_tier", sa.String(16), nullable=False, server_default=sa.text(f"'{EXISTING_TIER}'"))
    )
    op.add_column(TABLE, sa.Column("chart_rate_cents", sa.Integer(), nullable=True))
    allowed = ", ".join(repr(tier) for tier in TIERS)
    op.create_check_constraint(op.f("ck_practices_service_tier_allowed"), TABLE, f"service_tier IN ({allowed})")
    op.create_check_constraint(
        op.f("ck_practices_chart_rate_range"),
        TABLE,
        f"chart_rate_cents IS NULL OR chart_rate_cents BETWEEN 0 AND {MAX_RATE_CENTS}",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_practices_chart_rate_range"), TABLE, type_="check")
    op.drop_constraint(op.f("ck_practices_service_tier_allowed"), TABLE, type_="check")
    op.drop_column(TABLE, "chart_rate_cents")
    op.drop_column(TABLE, "service_tier")
