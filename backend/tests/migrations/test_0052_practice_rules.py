import importlib.util
from pathlib import Path

import pytest

from app.models import Base
from app.models.quality import PRACTICE_RULE_STATUSES, RULE_KIND_LENGTH, RULE_SOURCE_LENGTH, RULE_STATUSES

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM audit_rule_hits WHERE practice_id = $1',\n"
    "    'DELETE FROM audit_project_rules WHERE practice_id = $1',\n"
    "    'DELETE FROM audit_rule_drafts WHERE practice_id = $1',\n"
    "    'DELETE FROM notes WHERE practice_id = $1',\n"
    "    'DELETE FROM audit_projects WHERE practice_id = $1',\n"
    "END"
)


def _migration(name: str):
    spec = importlib.util.spec_from_file_location(f"migration_{name[:4]}", VERSIONS / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0052_follows_0051_and_its_tables_are_the_models():
    module = _migration("0052_practice_rules.py")
    assert (module.revision, module.down_revision) == ("0052", "0051")
    assert (module.PRACTICE_STATUSES, module.PROJECT_STATUSES) == (PRACTICE_RULE_STATUSES, RULE_STATUSES)
    assert (module.KIND_LENGTH, module.SOURCE_LENGTH) == (RULE_KIND_LENGTH, RULE_SOURCE_LENGTH)
    practice = set(Base.metadata.tables[module.PRACTICE_RULES].columns.keys())
    assert practice == set(module.PRACTICE_WRITTEN_ONCE) | set(module.PRACTICE_UPDATES)
    copies = set(Base.metadata.tables[module.RULES].columns.keys())
    assert set(module.COPY_COLUMNS) <= copies
    assert set(module.COPY_WRITTEN_ONCE) | set(module.COPY_UPDATES) <= copies
    assert set(Base.metadata.tables[module.JOBS].columns.keys()) == {"id", "created_at", "practice_id", "project_id"}
    assert Base.metadata.tables[module.DRAFTS].columns["project_id"].nullable is True


def test_the_purge_removes_jobs_and_practice_rules_after_their_copies_and_before_their_drafts():
    module = _migration("0052_practice_rules.py")
    body = module.purge_with_practice_rules(PURGE_BODY)
    copies = body.index("DELETE FROM audit_project_rules WHERE practice_id = $1")
    jobs = body.index("DELETE FROM audit_rule_jobs WHERE practice_id = $1")
    practice = body.index("DELETE FROM audit_practice_rules WHERE practice_id = $1")
    drafts = body.index("DELETE FROM audit_rule_drafts WHERE practice_id = $1")
    assert copies < jobs < practice < drafts < body.index("DELETE FROM audit_projects")
    assert module.purge_without_practice_rules(body) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_practice_rules(body)
    with pytest.raises(RuntimeError):
        module.purge_without_practice_rules(PURGE_BODY)


def test_a_practice_draft_passes_the_scope_guard_and_downgrade_restores_the_guard_of_0051():
    earlier, module = _migration("0051_project_rules.py"), _migration("0052_practice_rules.py")
    assert module.scope_guard(practice_drafts=False) == earlier.CREATE_SCOPE_GUARD
    assert "NEW.project_id IS NOT NULL AND NOT EXISTS" in module.scope_guard(practice_drafts=True)
    assert "project_id IS NULL" in module.CREATE_PRACTICE_SCOPE_GUARD
    assert "draft_id = NEW.draft_id" in module.CREATE_COPY_SCOPE_GUARD
    assert module.RULE_WRITTEN_ONCE == earlier.RULE_WRITTEN_ONCE
    assert module.COPY_WRITTEN_ONCE == (*earlier.RULE_WRITTEN_ONCE, "practice_rule_id")
    assert "bodha_write_once('id'" in module.write_once(module.RULES, module.COPY_WRITTEN_ONCE)
