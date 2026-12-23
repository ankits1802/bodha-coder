import sqlalchemy as sa
from alembic import op

revision = "0082"
down_revision = "0081"
branch_labels = None
depends_on = None

ITEMS, KIND_CHECK = "inbox_items", "ck_inbox_items_kind_allowed"
OLD_INBOX_KINDS = (
    "provider_answered",
    "level_disagreed",
    "request_expired",
    "mentioned",
    "training_assigned",
    "payment_failed",
    "plan_ending",
    "compliance_returned",
    "join_requested",
    "claim_rejected",
    "provider_requests",
)
SPLIT_KIND = "files_to_split"
NEW_INBOX_KINDS = (*OLD_INBOX_KINDS, SPLIT_KIND)
STORED = f"SELECT count(*) FROM {ITEMS} WHERE kind = '{SPLIT_KIND}'"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"


def allowed(kinds: tuple[str, ...]) -> str:
    return f"kind IN ({', '.join(repr(kind) for kind in kinds)})"


def upgrade() -> None:
    _allow(NEW_INBOX_KINDS)


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(STORED)):
        raise RuntimeError("inbox items about files to split are stored; 0082 is not downgraded")
    _allow(OLD_INBOX_KINDS)


def _allow(kinds: tuple[str, ...]) -> None:
    op.get_bind().exec_driver_sql(LOCK_TIMEOUT)
    op.drop_constraint(op.f(KIND_CHECK), ITEMS, type_="check")
    op.create_check_constraint(op.f(KIND_CHECK), ITEMS, allowed(kinds))
