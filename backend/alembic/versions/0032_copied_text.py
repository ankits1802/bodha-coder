import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

NOTES = "passage_notes"
CLUSTERS = "passage_clusters"
PASSAGES = "passages"
NEW_TABLES = (NOTES, CLUSTERS, PASSAGES)
RUNTIME_ROLE = "bodha_runtime"
PURGE_FUNCTION = "bodha_purge_practice(text, integer)"
NOW = sa.text("clock_timestamp()")
SECTIONS = ("hpi", "ros", "exam", "assessment_plan", "time")
SECTION_LENGTH = 16
BAND_LOOKUP = "(ARRAY[band_0, band_1, band_2, band_3])"
PURGE_ANCHOR = "    'DELETE FROM paypal_charge_attempts WHERE practice_id = $1',\n"
PURGE_STEPS = (
    "    'DELETE FROM passages WHERE note_ref IN (SELECT id FROM passage_notes WHERE practice_id = $1)',\n"
    "    'DELETE FROM passage_notes WHERE practice_id = $1',\n"
    "    'DELETE FROM passage_clusters WHERE practice_id = $1',\n"
)


def purge_with_passages(definition: str) -> str:
    if definition.count(PURGE_ANCHOR) != 1 or PURGE_STEPS in definition:
        raise RuntimeError(f"{PURGE_FUNCTION} no longer reads as this migration expects")
    return definition.replace(PURGE_ANCHOR, PURGE_STEPS + PURGE_ANCHOR, 1)


def purge_without_passages(definition: str) -> str:
    if definition.count(PURGE_STEPS) != 1:
        raise RuntimeError(f"{PURGE_FUNCTION} does not hold the passage steps")
    return definition.replace(PURGE_STEPS, "", 1)


def allowed(column: str, values: tuple[str, ...]) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({listed})"


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def _purge_definition() -> str:
    query = sa.text("SELECT pg_get_functiondef(CAST(:name AS regprocedure))")
    return op.get_bind().scalar(query, {"name": PURGE_FUNCTION})


def _runtime_role_exists() -> bool:
    found = op.get_bind().scalar(sa.text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": RUNTIME_ROLE})
    return bool(found)


def _key(table: str) -> list[sa.SchemaItem]:
    return [
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
    ]


def _link(table: str, column: str, target: str, **options: str) -> sa.ForeignKeyConstraint:
    name = op.f(f"fk_{table}_{column}_{target}")
    return sa.ForeignKeyConstraint([column], [f"{target}.id"], name=name, **options)


def _check(table: str, name: str, condition: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(condition, name=op.f(f"ck_{table}_{name}"))


def _create_notes() -> None:
    op.create_table(
        NOTES,
        *_key(NOTES),
        sa.Column("note_id", sa.String(36), nullable=False),
        sa.Column("practice_id", sa.String(36), nullable=False),
        sa.Column("provider_id", sa.String(36), nullable=False),
        sa.Column("patient_key", sa.BigInteger(), nullable=True),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column("text_revision", sa.Integer(), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        _link(NOTES, "note_id", "notes"),
        _link(NOTES, "practice_id", "practices"),
        _link(NOTES, "provider_id", "providers"),
        sa.UniqueConstraint("note_id", name=op.f(f"uq_{NOTES}_note_id")),
    )
    op.create_index("ix_passage_notes_provider_day", NOTES, ["provider_id", "service_date"])
    op.create_index("ix_passage_notes_patient", NOTES, ["patient_key", "service_date"])
    op.create_index("ix_passage_notes_service_date", NOTES, ["service_date"])


def _create_clusters() -> None:
    op.create_table(
        CLUSTERS,
        *_key(CLUSTERS),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("practice_id", sa.String(36), nullable=False),
        sa.Column("first_note_id", sa.String(36), nullable=False),
        sa.Column("first_seen", sa.Date(), nullable=False),
        sa.Column("template", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("flagged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.String(36), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        _link(CLUSTERS, "practice_id", "practices"),
        _link(CLUSTERS, "first_note_id", "notes"),
        _link(CLUSTERS, "approved_by", "users"),
        _check(CLUSTERS, "approved_together", "(approved_by IS NULL) = (approved_at IS NULL)"),
    )
    op.create_index(
        "ix_passage_clusters_flagged",
        CLUSTERS,
        ["practice_id", "flagged_at"],
        postgresql_where=sa.text("flagged_at IS NOT NULL"),
    )


def _create_passages() -> None:
    op.create_table(
        PASSAGES,
        sa.Column("note_ref", sa.BigInteger(), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(SECTION_LENGTH), nullable=False),
        sa.Column("start_offset", sa.Integer(), nullable=False),
        sa.Column("end_offset", sa.Integer(), nullable=False),
        sa.Column("word_count", sa.Integer(), nullable=False),
        sa.Column("exact_hash", sa.BigInteger(), nullable=False),
        sa.Column("simhash", sa.BigInteger(), nullable=False),
        *[sa.Column(f"band_{band}", sa.BigInteger(), nullable=False) for band in range(4)],
        sa.Column("cluster_id", sa.BigInteger(), nullable=True),
        sa.PrimaryKeyConstraint("note_ref", "ordinal", name=op.f(f"pk_{PASSAGES}")),
        _link(PASSAGES, "note_ref", NOTES, ondelete="CASCADE"),
        _link(PASSAGES, "cluster_id", CLUSTERS),
        _check(PASSAGES, "section_allowed", allowed("section", SECTIONS)),
        _check(PASSAGES, "offsets_ordered", "start_offset >= 0 AND end_offset > start_offset"),
        _check(PASSAGES, "word_count_min", "word_count >= 0"),
    )
    op.create_index("ix_passages_bands", PASSAGES, [sa.text(BAND_LOOKUP)], postgresql_using="gin")
    op.create_index("ix_passages_cluster", PASSAGES, ["cluster_id"], postgresql_where=sa.text("cluster_id IS NOT NULL"))


def upgrade() -> None:
    _create_notes()
    _create_clusters()
    _create_passages()
    if _runtime_role_exists():
        _run(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {', '.join(NEW_TABLES)} TO {RUNTIME_ROLE}")
        _run(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {RUNTIME_ROLE}")
    _run(purge_with_passages(_purge_definition()))


def downgrade() -> None:
    _run(purge_without_passages(_purge_definition()))
    op.drop_index("ix_passages_cluster", table_name=PASSAGES)
    op.drop_index("ix_passages_bands", table_name=PASSAGES)
    op.drop_table(PASSAGES)
    op.drop_index("ix_passage_clusters_flagged", table_name=CLUSTERS)
    op.drop_table(CLUSTERS)
    op.drop_index("ix_passage_notes_service_date", table_name=NOTES)
    op.drop_index("ix_passage_notes_patient", table_name=NOTES)
    op.drop_index("ix_passage_notes_provider_day", table_name=NOTES)
    op.drop_table(NOTES)
