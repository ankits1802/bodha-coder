import importlib.util
from pathlib import Path

from app.models import LEVEL_CHANGE_PURPOSE, Base
from app.models.review_audit import ONE_LEVEL_ANSWER

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0038_one_level_answer.py"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0038", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0038_follows_0037_and_matches_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0038", "0037")
    assert module.ONE_LEVEL_ANSWER == ONE_LEVEL_ANSWER
    [index] = [item for item in Base.metadata.tables["provider_attestations"].indexes if item.name == ONE_LEVEL_ANSWER]
    assert index.unique
    assert [column.name for column in index.columns] == ["request_id"]
    assert str(index.dialect_options["postgresql"]["where"]) == module.LEVEL_ANSWERS_ONLY
    assert module.LEVEL_ANSWERS_ONLY == "purpose = 'level_change'" == f"purpose = '{LEVEL_CHANGE_PURPOSE}'"


def test_the_upgrade_counts_doubled_visit_level_answers_and_removes_no_record():
    module = _migration()
    assert "GROUP BY request_id" in module.DOUBLED_ANSWERS
    assert "HAVING count(*) > 1" in module.DOUBLED_ANSWERS
    assert "purpose = 'level_change'" in module.DOUBLED_ANSWERS
    assert module.UPGRADE_REFUSED.format(count=2).startswith("2 visit-level requests carry more than one")
    source = MIGRATION.read_text(encoding="utf-8")
    assert "DELETE FROM" not in source and "UPDATE " not in source
    assert module.LOCK_TIMEOUT == "SET LOCAL lock_timeout = '30s'"
