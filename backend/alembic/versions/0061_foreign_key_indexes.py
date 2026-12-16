import sqlalchemy as sa
from alembic import op

revision = "0061"
down_revision = "0059"
branch_labels = None
depends_on = None

KEYED_COLUMNS = (
    ("addendum_drafts", ("practice_id",)),
    ("addendum_requests", ("analysis_id",)),
    ("addendum_requests", ("approved_claim_id",)),
    ("addendum_requests", ("follows_request_id",)),
    ("addendum_requests", ("sent_by",)),
    ("approved_claims", ("analysis_id",)),
    ("approved_claims", ("approved_by",)),
    ("approved_claims", ("final_code_set_id",)),
    ("audit_coder_levels", ("imported_by",)),
    ("audit_coder_levels", ("note_id",)),
    ("audit_coder_levels", ("practice_id",)),
    ("audit_packages", ("actor_id",)),
    ("audit_packages", ("practice_id",)),
    ("audit_practice_rules", ("approved_by",)),
    ("audit_practice_rules", ("created_by",)),
    ("audit_practice_rules", ("draft_id",)),
    ("audit_practice_rules", ("edited_by",)),
    ("audit_practice_rules", ("removed_by",)),
    ("audit_project_rules", ("approved_by",)),
    ("audit_project_rules", ("created_by",)),
    ("audit_project_rules", ("draft_id",)),
    ("audit_project_rules", ("edited_by",)),
    ("audit_project_rules", ("excluded_by",)),
    ("audit_project_rules", ("practice_id",)),
    ("audit_project_rules", ("practice_rule_id",)),
    ("audit_project_rules", ("removed_by",)),
    ("audit_projects", ("closed_by",)),
    ("audit_projects", ("created_by",)),
    ("audit_projects", ("provider_id",)),
    ("audit_rule_answers", ("analysis_id",)),
    ("audit_rule_answers", ("check_id",)),
    ("audit_rule_answers", ("practice_id",)),
    ("audit_rule_checks", ("practice_id",)),
    ("audit_rule_checks", ("requested_by",)),
    ("audit_rule_drafts", ("created_by",)),
    ("audit_rule_drafts", ("practice_id",)),
    ("audit_rule_hits", ("practice_id",)),
    ("audit_rule_jobs", ("practice_id",)),
    ("audit_runs", ("created_by",)),
    ("audit_runs", ("provider_id",)),
    ("audit_samples", ("analysis_id",)),
    ("audit_verdicts", ("analysis_id",)),
    ("audit_verdicts", ("decided_by",)),
    ("audit_verdicts", ("practice_id",)),
    ("audit_verdicts", ("round_id",)),
    ("batches", ("created_by",)),
    ("batches", ("place_code",)),
    ("batches", ("provider_id",)),
    ("chart_usage_sends", ("practice_id",)),
    ("claim_ack_files", ("connection_id",)),
    ("claim_ack_files", ("uploaded_by",)),
    ("claim_acks", ("item_id",)),
    ("claim_acks", ("practice_id",)),
    ("claim_deliveries", ("actor_id",)),
    ("claim_deliveries", ("practice_id",)),
    ("claim_details", ("confirmed_by",)),
    ("claim_export_items", ("approved_claim_id",)),
    ("claim_export_items", ("practice_id",)),
    ("claim_exports", ("actor_id",)),
    ("claim_submission_items", ("approved_claim_id",)),
    ("claim_submission_items", ("claim_detail_id",)),
    ("claim_submissions", ("actor_id",)),
    ("claim_submissions", ("connection_id",)),
    ("clearinghouse_connections", ("created_by",)),
    ("clearinghouse_connections", ("retired_by",)),
    ("code_sets", ("actor_id",)),
    ("decisions", ("actor_id",)),
    ("decisions", ("analysis_id",)),
    ("domain_claims", ("claimed_by",)),
    ("domain_join_requests", ("claim_id",)),
    ("domain_join_requests", ("decided_by",)),
    ("domain_join_requests", ("user_id",)),
    ("drive_connections", ("practice_id",)),
    ("drive_connections", ("user_id",)),
    ("ehr_connections", ("changed_by",)),
    ("ehr_documents", ("note_id",)),
    ("ehr_keys", ("created_by",)),
    ("ehr_keys", ("practice_id",)),
    ("ehr_keys", ("retired_by",)),
    ("ehr_pull_runs", ("connection_id",)),
    ("eval_cases", ("created_by",)),
    ("eval_cases", ("note_id",)),
    ("eval_runs", ("requested_by",)),
    ("inbox_items", ("practice_id",)),
    ("intake_addresses", ("created_by",)),
    ("intake_addresses", ("retired_by",)),
    ("intake_messages", ("address_id",)),
    ("intake_senders", ("added_by",)),
    ("intake_senders", ("practice_id",)),
    ("intake_senders", ("removed_by",)),
    ("intake_tests", ("message_id",)),
    ("intake_tests", ("practice_id",)),
    ("intake_tests", ("requested_by",)),
    ("mips_lists", ("updated_by",)),
    ("note_changes", ("actor_id",)),
    ("note_returns", ("actor_id",)),
    ("note_returns", ("analysis_id",)),
    ("note_returns", ("practice_id",)),
    ("note_texts", ("addendum_request_id",)),
    ("notes", ("approved_by",)),
    ("notes", ("compliance_cleared_by",)),
    ("notes", ("flagged_by",)),
    ("notes", ("voided_by",)),
    ("organization_memberships", ("added_by",)),
    ("organization_memberships", ("user_id", "realm")),
    ("passage_clusters", ("approved_by",)),
    ("passage_clusters", ("first_note_id",)),
    ("passage_clusters", ("practice_id",)),
    ("passage_notes", ("practice_id",)),
    ("paypal_charge_attempts", ("practice_id",)),
    ("paypal_charge_items", ("practice_id",)),
    ("paypal_charges", ("practice_id",)),
    ("practice_measures", ("created_by",)),
    ("practice_memberships", ("invited_by",)),
    ("practice_memberships", ("provider_id", "practice_id")),
    ("practice_memberships", ("user_id", "realm")),
    ("provider_attestations", ("approved_claim_id",)),
    ("provider_attestations", ("practice_id",)),
    ("provider_attestations", ("provider_id",)),
    ("provider_attestations", ("request_id",)),
    ("provider_devices", ("practice_id",)),
    ("provider_message_requests", ("practice_id",)),
    ("provider_messages", ("practice_id",)),
    ("providers", ("place_code",)),
    ("queue_views", ("practice_id",)),
    ("remittances", ("uploaded_by",)),
    ("review_comment_removals", ("practice_id",)),
    ("review_comment_removals", ("removed_by",)),
    ("review_comments", ("author_id",)),
    ("review_comments", ("practice_id",)),
    ("review_round_notes", ("checked_by",)),
    ("review_round_notes", ("note_id",)),
    ("review_round_notes", ("practice_id",)),
    ("review_rounds", ("approved_by",)),
    ("review_rounds", ("drawn_by",)),
    ("review_rounds", ("project_id",)),
    ("signature_adoptions", ("practice_id",)),
    ("signature_adoptions", ("signature_id",)),
    ("signatures", ("practice_id",)),
    ("signing_events", ("signature_id",)),
    ("signing_events", ("signer_provider_id",)),
    ("signing_events", ("signer_user_id",)),
    ("sso_connections", ("created_by",)),
    ("sso_connections", ("organization_id",)),
    ("sso_connections", ("practice_id",)),
    ("sso_connections", ("removed_by",)),
    ("sso_versions", ("created_by",)),
    ("upload_runs", ("created_by",)),
    ("upload_runs", ("project_id",)),
    ("user_identities", ("user_id", "realm")),
    ("users", ("last_practice_id",)),
)
INVALID_INDEX = "SELECT NOT indisvalid FROM pg_index WHERE indexrelid = to_regclass(:name)"


def index_name(table: str, columns: tuple[str, ...]) -> str:
    return f"ix_{table}_{'_'.join(columns)}"


def create_index(table: str, columns: tuple[str, ...]) -> str:
    return f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {index_name(table, columns)} ON {table} ({', '.join(columns)})"


def drop_index(name: str) -> str:
    return f"DROP INDEX CONCURRENTLY IF EXISTS {name}"


def _run(statement: str) -> None:
    op.get_bind().exec_driver_sql(statement)


def _build(table: str, columns: tuple[str, ...]) -> None:
    name = index_name(table, columns)
    if op.get_bind().scalar(sa.text(INVALID_INDEX), {"name": name}):
        _run(drop_index(name))
    _run(create_index(table, columns))


def upgrade() -> None:
    with op.get_context().autocommit_block():
        for table, columns in KEYED_COLUMNS:
            _build(table, columns)


def downgrade() -> None:
    with op.get_context().autocommit_block():
        for table, columns in reversed(KEYED_COLUMNS):
            _run(drop_index(index_name(table, columns)))
