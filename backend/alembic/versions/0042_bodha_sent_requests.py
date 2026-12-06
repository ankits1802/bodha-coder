import sqlalchemy as sa
from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None

REQUESTS = "addendum_requests"
SENDER = "sent_by"
FOLLOWS = "follows_request_id"
ID_LENGTH = 36
FOLLOWS_KEY = "fk_addendum_requests_follows_request_id_addendum_requests"
ONE_SENDER = "(sent_by IS NULL) = (follows_request_id IS NOT NULL)"
SENDER_CHECK = "ck_addendum_requests_one_sender"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
REQUEST_WRITE_ONCE = (
    "'id', 'created_at', 'practice_id', 'note_id', 'analysis_id', 'provider_id', 'questions', 'sent_by', "
    "'answers', 'addendum_text', 'answered_at', 'purpose', 'approved_claim_id', 'built_text', 'notify_at'"
)
REQUEST_WRITE_ONCE_NOW = REQUEST_WRITE_ONCE + ", 'follows_request_id'"
ADD_SENDER_CHECK = f"ALTER TABLE {REQUESTS} ADD CONSTRAINT {SENDER_CHECK} CHECK ({ONE_SENDER}) NOT VALID"
VALIDATE_SENDER_CHECK = f"ALTER TABLE {REQUESTS} VALIDATE CONSTRAINT {SENDER_CHECK}"
DOWNGRADE_BLOCKERS = f"SELECT count(*) FROM {REQUESTS} WHERE {SENDER} IS NULL"
DOWNGRADE_REFUSED = "Bodha has sent provider requests that no person sent; 0042 is not downgraded"


def write_once_trigger(columns: str) -> str:
    return (
        f"CREATE TRIGGER bodha_write_once BEFORE UPDATE ON {REQUESTS} FOR EACH ROW "
        f"EXECUTE FUNCTION bodha_write_once({columns})"
    )


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    op.add_column(REQUESTS, sa.Column(FOLLOWS, sa.String(ID_LENGTH), nullable=True))
    op.create_foreign_key(op.f(FOLLOWS_KEY), REQUESTS, REQUESTS, [FOLLOWS], ["id"])
    op.alter_column(REQUESTS, SENDER, existing_type=sa.String(ID_LENGTH), nullable=True)
    _run(ADD_SENDER_CHECK)
    _run(VALIDATE_SENDER_CHECK)
    _run(f"DROP TRIGGER bodha_write_once ON {REQUESTS}")
    _run(write_once_trigger(REQUEST_WRITE_ONCE_NOW))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(DOWNGRADE_BLOCKERS)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(LOCK_TIMEOUT)
    _run(f"DROP TRIGGER bodha_write_once ON {REQUESTS}")
    _run(write_once_trigger(REQUEST_WRITE_ONCE))
    op.drop_constraint(op.f(SENDER_CHECK), REQUESTS, type_="check")
    op.alter_column(REQUESTS, SENDER, existing_type=sa.String(ID_LENGTH), nullable=False)
    op.drop_constraint(op.f(FOLLOWS_KEY), REQUESTS, type_="foreignkey")
    op.drop_column(REQUESTS, FOLLOWS)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)
