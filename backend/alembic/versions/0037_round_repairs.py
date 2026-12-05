import sqlalchemy as sa
from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

ROUNDS = "review_rounds"
ROUND_NOTES = "review_round_notes"
DECISIONS = "decisions"
PROVIDER_ROLE = "provider"
DECIDER_PRESENT = f"actor_id IS NOT NULL OR actor_role = '{PROVIDER_ROLE}'"
DECIDER_CHECK = "ck_decisions_actor_present"
WRITE_ONCE_TRIGGER = "bodha_write_once"
WRITTEN_ONCE = {ROUND_NOTES: ("result", "checked_by", "checked_at"), ROUNDS: ("approved_by", "approved_at")}
NEW_ANSWERS = ("accept", "addendum", "approve", "keep")
CODE_CHANGE_ACTIONS = ("lower", "raise", "replace", "add", "remove", "review")
OTHER_CHANGE_KINDS = ("diagnosis", "code_review", "modifier")
QUESTION_KINDS = ("cdi_query", "diagnosis")
AGREEING_VISIT_CHOICES = ("keep", "accept")
SETTLED_NOTE_STATUSES = ("approved", "exported", "voided")


def allowed(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


LEVEL_GROUP_BACKFILL = """
UPDATE notes SET level_group = CASE
    WHEN suggestions.action = 'keep' THEN 'level_correct'
    WHEN suggestions.action IN ('raise', 'add') THEN 'billed_lower'
    WHEN suggestions.action = 'replace' AND suggestions.detail -> 'pays_more' = 'true'::jsonb THEN 'billed_lower'
    ELSE 'billed_higher' END
FROM suggestions
WHERE suggestions.analysis_id = notes.current_analysis_id
  AND suggestions.kind = 'em'
  AND suggestions.action IN ('keep', 'raise', 'lower', 'replace', 'add')
"""

ORANGE_SAMPLEABLE_BACKFILL = f"""
UPDATE notes SET sampleable = true
WHERE notes.status = 'ready' AND notes.level_group = 'billed_lower' AND NOT notes.sampleable
  AND notes.lane = 'coder' AND notes.lane_reason = 'code_changes'
  AND notes.flag_reason IS NULL AND notes.returned_at IS NULL
  AND EXISTS (SELECT 1 FROM suggestions s WHERE s.analysis_id = notes.current_analysis_id
              AND s.kind = 'em' AND s.action = 'raise')
  AND NOT EXISTS (SELECT 1 FROM suggestions s WHERE s.analysis_id = notes.current_analysis_id
                  AND {allowed("s.kind", OTHER_CHANGE_KINDS)} AND {allowed("s.action", CODE_CHANGE_ACTIONS)})
  AND NOT EXISTS (SELECT 1 FROM suggestions s WHERE s.analysis_id = notes.current_analysis_id
                  AND {allowed("s.kind", QUESTION_KINDS)} AND s.action = 'ask'
                  AND coalesce(s.detail ->> 'default_choice', 'accept') = 'ask')
  AND NOT EXISTS (SELECT 1 FROM decisions d JOIN suggestions s
                  ON s.analysis_id = notes.current_analysis_id AND s.key = d.suggestion_key
                  WHERE d.note_id = notes.id
                  AND NOT (s.kind = 'em' AND {allowed("d.choice", AGREEING_VISIT_CHOICES)}))
  AND NOT EXISTS (SELECT 1 FROM code_sets c WHERE c.note_id = notes.id AND c.kind = 'billed' AND c.revision > 1)
  AND NOT EXISTS (SELECT 1 FROM provider_attestations a WHERE a.note_id = notes.id AND a.answer = 'keep')
  AND NOT EXISTS (SELECT 1 FROM review_round_notes r JOIN review_rounds rr ON rr.id = r.round_id
                  WHERE r.note_id = notes.id AND r.analysis_id = notes.current_analysis_id
                  AND (r.result = 'changed' OR rr.status = 'ended'))
"""

LEGACY_LEVEL_HOLD = """
UPDATE addendum_requests SET hold_claim = true
WHERE status = 'sent' AND purpose = 'level_change' AND NOT hold_claim
  AND (questions -> 0 ->> 'direction') IS NULL
"""

SKIPPED_BACKFILL = f"""
UPDATE review_round_notes SET skipped = true
FROM review_rounds, notes
WHERE review_rounds.id = review_round_notes.round_id AND review_rounds.status = 'approved'
  AND notes.id = review_round_notes.note_id AND NOT {allowed("notes.status", SETTLED_NOTE_STATUSES)}
  AND notes.current_analysis_id = review_round_notes.analysis_id
"""

DOWNGRADE_BLOCKERS = (
    f"SELECT (SELECT count(*) FROM provider_attestations WHERE {allowed('answer', NEW_ANSWERS)})"
    " + (SELECT count(*) FROM decisions WHERE actor_id IS NULL)"
)
DOWNGRADE_REFUSED = (
    "providers answered visit levels (accept, addendum, approve or keep); 0035 cannot remove those answers, "
    "so 0037 is not downgraded"
)


def write_once_trigger(table: str, columns: tuple[str, ...]) -> str:
    guarded = ", ".join(f"'{column}'" for column in columns)
    return (
        f"CREATE TRIGGER {WRITE_ONCE_TRIGGER} BEFORE UPDATE ON {table} FOR EACH ROW "
        f"EXECUTE FUNCTION bodha_write_once({guarded})"
    )


def upgrade() -> None:
    op.add_column(ROUND_NOTES, sa.Column("skipped", sa.Boolean(), nullable=False, server_default="false"))
    op.alter_column(DECISIONS, "actor_id", existing_type=sa.String(36), nullable=True)
    op.create_check_constraint(op.f(DECIDER_CHECK), DECISIONS, DECIDER_PRESENT)
    _run(LEVEL_GROUP_BACKFILL)
    _run(ORANGE_SAMPLEABLE_BACKFILL)
    _run(LEGACY_LEVEL_HOLD)
    _run(SKIPPED_BACKFILL)
    for table, columns in WRITTEN_ONCE.items():
        _run(write_once_trigger(table, columns))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(DOWNGRADE_BLOCKERS)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    for table in WRITTEN_ONCE:
        _run(f"DROP TRIGGER {WRITE_ONCE_TRIGGER} ON {table}")
    op.drop_constraint(op.f(DECIDER_CHECK), DECISIONS, type_="check")
    op.alter_column(DECISIONS, "actor_id", existing_type=sa.String(36), nullable=False)
    op.drop_column(ROUND_NOTES, "skipped")


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)
