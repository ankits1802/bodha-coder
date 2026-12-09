import sqlalchemy as sa
from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None

NOTES = "notes"
CHANGES = "note_changes"
LANE_REASON_CHECK = "ck_notes_lane_reason_allowed"
FIELD_CHECK = "ck_note_changes_field_allowed"
EARLIER_LANE_REASONS = (
    "flagged",
    "levels_too_high",
    "audit_risk",
    "waiting_on_provider",
    "code_changes",
    "questions",
    "matches",
    "returned",
)
SAME_VISIT = "same_visit"
EARLIER_FIELDS = ("status", "flag", "payer", "assignee", "visit_type")
SEPARATE_VISIT = "separate_visit"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"
DOWNGRADE_BLOCKERS = f"SELECT count(*) FROM {CHANGES} WHERE field = '{SEPARATE_VISIT}'"
DOWNGRADE_REFUSED = "separate-visit decisions are kept in note_changes, which never change; 0044 is not downgraded"
SAME_VISIT_RELEASE = (
    f"UPDATE {NOTES} SET lane = 'coder', lane_reason = 'code_changes', headline = 'Same visit as another note' "
    f"WHERE lane_reason = '{SAME_VISIT}'"
)


def allowed(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def lane_reason_check(reasons: tuple[str, ...]) -> str:
    return f"lane_reason IS NULL OR lane_reason IN ({allowed(reasons)})"


def field_check(fields: tuple[str, ...]) -> str:
    return f"field IN ({allowed(fields)})"


def replacing(table: str, name: str, condition: str) -> tuple[str, ...]:
    return (
        f"ALTER TABLE {table} DROP CONSTRAINT {name}",
        f"ALTER TABLE {table} ADD CONSTRAINT {name} CHECK ({condition}) NOT VALID",
        f"ALTER TABLE {table} VALIDATE CONSTRAINT {name}",
    )


def upgrade() -> None:
    _run(LOCK_TIMEOUT)
    for statement in replacing(NOTES, LANE_REASON_CHECK, lane_reason_check((*EARLIER_LANE_REASONS, SAME_VISIT))):
        _run(statement)
    for statement in replacing(CHANGES, FIELD_CHECK, field_check((*EARLIER_FIELDS, SEPARATE_VISIT))):
        _run(statement)


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(DOWNGRADE_BLOCKERS)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(LOCK_TIMEOUT)
    _run(SAME_VISIT_RELEASE)
    for statement in replacing(NOTES, LANE_REASON_CHECK, lane_reason_check(EARLIER_LANE_REASONS)):
        _run(statement)
    for statement in replacing(CHANGES, FIELD_CHECK, field_check(EARLIER_FIELDS)):
        _run(statement)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)
