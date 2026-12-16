import sqlalchemy as sa
from alembic import op

revision = "0058"
down_revision = "0057"
branch_labels = None
depends_on = None

SUGGESTIONS = "suggestions"
KIND_INDEX = "ix_suggestions_analysis_kind"
KIND_COLUMNS = ("analysis_id", "kind")
KIND_INCLUDED = ("code_before", "code_after", "action")
CREATE = (
    f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {KIND_INDEX} ON {SUGGESTIONS} "
    f"({', '.join(KIND_COLUMNS)}) INCLUDE ({', '.join(KIND_INCLUDED)})"
)
DROP = f"DROP INDEX CONCURRENTLY IF EXISTS {KIND_INDEX}"
INVALID_INDEX = "SELECT NOT indisvalid FROM pg_index WHERE indexrelid = to_regclass(:name)"


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def upgrade() -> None:
    with op.get_context().autocommit_block():
        if op.get_bind().scalar(sa.text(INVALID_INDEX), {"name": KIND_INDEX}):
            _run(DROP)
        _run(CREATE)


def downgrade() -> None:
    with op.get_context().autocommit_block():
        _run(DROP)
