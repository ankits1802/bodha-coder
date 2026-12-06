import sqlalchemy as sa
from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None

ROUNDS = "review_rounds"
ROUND_NOTES = "review_round_notes"
NEW_TABLES = (ROUNDS, ROUND_NOTES)
RUNTIME_ROLE = "bodha_runtime"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
NOW = sa.text("clock_timestamp()")
LEVEL_GROUPS = ("level_correct", "billed_lower", "billed_higher")
SAMPLED_GROUPS = ("level_correct", "billed_lower")
ROUND_STATUSES = ("checking", "approvable", "approved", "ended")
SAMPLE_RESULTS = ("agreed", "changed")
OLD_ANSWERS = ("signed", "confirm", "disagree")
NEW_ANSWERS = (*OLD_ANSWERS, "accept", "addendum", "approve", "keep")
ANSWER_CHECK = "ck_provider_attestations_answer_allowed"
PURGE_ANCHOR = "    'DELETE FROM addendum_drafts WHERE practice_id = $1',\n"
PURGE_STEPS = (
    "    'DELETE FROM review_round_notes WHERE practice_id = $1',\n"
    "    'DELETE FROM review_rounds WHERE practice_id = $1',\n"
)
BACKFILL = """
UPDATE notes SET level_group = CASE suggestions.action
    WHEN 'keep' THEN 'level_correct'
    WHEN 'raise' THEN 'billed_lower'
    ELSE 'billed_higher' END
FROM suggestions
WHERE suggestions.analysis_id = notes.current_analysis_id
  AND suggestions.kind = 'em'
  AND suggestions.action IN ('keep', 'raise', 'lower', 'replace')
"""


SAMPLEABLE_BACKFILL = """
UPDATE notes SET sampleable = true
WHERE level_group = 'level_correct' AND status = 'ready' AND lane = 'approve' AND lane_reason = 'matches'
"""

DOWNGRADE_BLOCKERS = f"SELECT (SELECT count(*) FROM {ROUNDS}) + (SELECT count(*) FROM {ROUND_NOTES})"
DOWNGRADE_REFUSED = "review rounds or round notes exist; 0035 is not downgraded, so no round record is dropped"


def purge_with_rounds(definition: str) -> str:
    if definition.count(PURGE_ANCHOR) != 1 or PURGE_STEPS in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(PURGE_ANCHOR, PURGE_STEPS + PURGE_ANCHOR, 1)


def purge_without_rounds(definition: str) -> str:
    if definition.count(PURGE_STEPS) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the review round steps")
    return definition.replace(PURGE_STEPS, "", 1)


def allowed(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def upgrade() -> None:
    _attestation_answers(NEW_ANSWERS)
    _notes_and_practices()
    _create_rounds()
    _create_round_notes()
    if _runtime_role_exists():
        _run(f"GRANT SELECT, INSERT, UPDATE ON {', '.join(NEW_TABLES)} TO {RUNTIME_ROLE}")
    _run(purge_with_rounds(_purge_definition()))


def downgrade() -> None:
    if op.get_bind().scalar(sa.text(DOWNGRADE_BLOCKERS)):
        raise RuntimeError(DOWNGRADE_REFUSED)
    _run(purge_without_rounds(_purge_definition()))
    op.drop_index("uq_review_round_notes_round_note", table_name=ROUND_NOTES)
    op.drop_index("uq_review_round_notes_live_note", table_name=ROUND_NOTES)
    op.drop_index(op.f("ix_review_round_notes_round_id"), table_name=ROUND_NOTES)
    op.drop_table(ROUND_NOTES)
    op.drop_index("uq_review_rounds_open_group", table_name=ROUNDS)
    op.drop_index(op.f("ix_review_rounds_practice_id"), table_name=ROUNDS)
    op.drop_table(ROUNDS)
    for name in ("sample_percent_lower_range", "sample_percent_correct_range", "sample_pass_percent_range"):
        op.drop_constraint(op.f(f"ck_practices_{name}"), "practices", type_="check")
    op.drop_column("practices", "sample_pass_percent")
    op.drop_column("practices", "sample_percent_lower")
    op.drop_column("practices", "sample_percent_correct")
    op.drop_column("practices", "ask_lower_acceptance")
    op.add_column("practices", sa.Column("hold_until_confirmed", sa.Boolean(), nullable=False, server_default="false"))
    op.alter_column("practices", "ask_raise_approval", new_column_name="confirm_level_changes")
    op.drop_constraint(op.f("ck_notes_level_group_allowed"), "notes", type_="check")
    op.drop_column("notes", "sampleable")
    op.drop_column("notes", "level_group")
    _attestation_answers(OLD_ANSWERS)


def _attestation_answers(answers: tuple[str, ...]) -> None:
    op.drop_constraint(op.f(ANSWER_CHECK), "provider_attestations", type_="check")
    op.create_check_constraint(op.f(ANSWER_CHECK), "provider_attestations", allowed("answer", answers))


def _notes_and_practices() -> None:
    op.add_column("notes", sa.Column("level_group", sa.String(16), nullable=True))
    op.add_column("notes", sa.Column("sampleable", sa.Boolean(), nullable=False, server_default="false"))
    op.create_check_constraint(
        op.f("ck_notes_level_group_allowed"), "notes", f"level_group IS NULL OR {allowed('level_group', LEVEL_GROUPS)}"
    )
    _run(BACKFILL)
    _run(SAMPLEABLE_BACKFILL)
    op.alter_column("practices", "confirm_level_changes", new_column_name="ask_raise_approval")
    op.add_column("practices", sa.Column("ask_lower_acceptance", sa.Boolean(), nullable=False, server_default="true"))
    op.drop_column("practices", "hold_until_confirmed")
    op.add_column("practices", sa.Column("sample_pass_percent", sa.SmallInteger(), nullable=False, server_default="95"))
    op.create_check_constraint(
        op.f("ck_practices_sample_pass_percent_range"), "practices", "sample_pass_percent BETWEEN 50 AND 100"
    )
    for column, default in (("sample_percent_correct", "5"), ("sample_percent_lower", "10")):
        op.add_column("practices", sa.Column(column, sa.SmallInteger(), nullable=False, server_default=default))
        op.create_check_constraint(op.f(f"ck_practices_{column}_range"), "practices", f"{column} BETWEEN 0 AND 100")


def _create_rounds() -> None:
    op.create_table(
        ROUNDS,
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("practice_id", sa.String(36), nullable=False),
        sa.Column("level_group", sa.String(16), nullable=False),
        sa.Column("percent", sa.SmallInteger(), nullable=False),
        sa.Column("pass_percent", sa.SmallInteger(), nullable=False),
        sa.Column("seed", sa.BigInteger(), nullable=False),
        sa.Column("drawn_by", sa.String(36), nullable=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("widened", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("approved_by", sa.String(36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{ROUNDS}")),
        sa.ForeignKeyConstraint(["practice_id"], ["practices.id"], name=op.f(f"fk_{ROUNDS}_practice_id_practices")),
        sa.ForeignKeyConstraint(["drawn_by"], ["users.id"], name=op.f(f"fk_{ROUNDS}_drawn_by_users")),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], name=op.f(f"fk_{ROUNDS}_approved_by_users")),
        sa.CheckConstraint(allowed("level_group", SAMPLED_GROUPS), name=op.f(f"ck_{ROUNDS}_level_group_allowed")),
        sa.CheckConstraint(allowed("status", ROUND_STATUSES), name=op.f(f"ck_{ROUNDS}_status_allowed")),
    )
    op.create_index(op.f("ix_review_rounds_practice_id"), ROUNDS, ["practice_id"])
    op.create_index(
        "uq_review_rounds_open_group",
        ROUNDS,
        ["practice_id", "level_group"],
        unique=True,
        postgresql_where=sa.text("status IN ('checking', 'approvable')"),
    )


def _create_round_notes() -> None:
    op.create_table(
        ROUND_NOTES,
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("round_id", sa.String(36), nullable=False),
        sa.Column("practice_id", sa.String(36), nullable=False),
        sa.Column("note_id", sa.String(36), nullable=False),
        sa.Column("analysis_id", sa.String(36), nullable=True),
        sa.Column("sampled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("result", sa.String(8), nullable=True),
        sa.Column("checked_by", sa.String(36), nullable=True),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{ROUND_NOTES}")),
        sa.ForeignKeyConstraint(["round_id"], [f"{ROUNDS}.id"], name=op.f(f"fk_{ROUND_NOTES}_round_id_review_rounds")),
        sa.ForeignKeyConstraint(
            ["practice_id"], ["practices.id"], name=op.f(f"fk_{ROUND_NOTES}_practice_id_practices")
        ),
        sa.ForeignKeyConstraint(["note_id"], ["notes.id"], name=op.f(f"fk_{ROUND_NOTES}_note_id_notes")),
        sa.ForeignKeyConstraint(["checked_by"], ["users.id"], name=op.f(f"fk_{ROUND_NOTES}_checked_by_users")),
        sa.CheckConstraint(allowed("result", SAMPLE_RESULTS), name=op.f(f"ck_{ROUND_NOTES}_result_allowed")),
    )
    op.create_index(op.f("ix_review_round_notes_round_id"), ROUND_NOTES, ["round_id"])
    op.create_index(
        "uq_review_round_notes_live_note",
        ROUND_NOTES,
        ["note_id"],
        unique=True,
        postgresql_where=sa.text("released_at IS NULL"),
    )
    op.create_index("uq_review_round_notes_round_note", ROUND_NOTES, ["round_id", "note_id"], unique=True)


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def _purge_definition() -> str:
    query = sa.text("SELECT pg_get_functiondef(CAST(:name AS regprocedure))")
    return op.get_bind().scalar(query, {"name": PURGE_FUNCTION})


def _runtime_role_exists() -> bool:
    found = op.get_bind().scalar(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": RUNTIME_ROLE})
    return bool(found)
