import importlib.util
from pathlib import Path

from app.models import Base
from app.models.tables import DECIDER_PRESENT
from app.services.finding import CODE_CHANGE_ACTIONS
from app.services.routing import CHANGE_KINDS, QUESTION_KINDS

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0037", VERSIONS / "0037_round_repairs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0037_follows_0036_and_matches_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0037", "0036")
    round_notes = Base.metadata.tables["review_round_notes"]
    decisions = Base.metadata.tables["decisions"]
    assert "skipped" in round_notes.c and not round_notes.c.skipped.nullable
    assert decisions.c.actor_id.nullable
    assert module.DECIDER_PRESENT == DECIDER_PRESENT
    assert "ck_decisions_actor_present" in {constraint.name for constraint in decisions.constraints}


def test_the_write_once_columns_exist_and_use_the_shared_trigger_function():
    module = _migration()
    for table, columns in module.WRITTEN_ONCE.items():
        assert set(columns) <= set(Base.metadata.tables[table].c.keys())
    trigger = module.write_once_trigger("review_rounds", ("approved_by", "approved_at"))
    assert trigger == (
        "CREATE TRIGGER bodha_write_once BEFORE UPDATE ON review_rounds FOR EACH ROW "
        "EXECUTE FUNCTION bodha_write_once('approved_by', 'approved_at')"
    )


def test_the_backfills_follow_the_routing_rules():
    module = _migration()
    assert "WHEN suggestions.action IN ('raise', 'add') THEN 'billed_lower'" in module.LEVEL_GROUP_BACKFILL
    assert "'pays_more' = 'true'::jsonb THEN 'billed_lower'" in module.LEVEL_GROUP_BACKFILL
    assert module.CODE_CHANGE_ACTIONS == CODE_CHANGE_ACTIONS
    assert module.QUESTION_KINDS == QUESTION_KINDS
    assert (*module.OTHER_CHANGE_KINDS, "em") == tuple(sorted(CHANGE_KINDS, key=lambda kind: kind == "em"))
    assert "'copied_text', 'repeat_visit'" in module.ORANGE_SAMPLEABLE_BACKFILL
    assert "IS DISTINCT FROM" in module.LEVEL_GROUP_BACKFILL
    assert not hasattr(module, "LEGACY_LEVEL_HOLD")


def test_the_downgrade_refuses_only_while_a_decision_has_no_person():
    module = _migration()
    assert module.DOWNGRADE_BLOCKERS == "SELECT count(*) FROM decisions WHERE actor_id IS NULL"
