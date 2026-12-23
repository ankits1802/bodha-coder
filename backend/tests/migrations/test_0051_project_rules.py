import importlib.util
from pathlib import Path

import pytest

from app.models import Base
from app.models.quality import RULE_KIND_LENGTH, RULE_MODEL_LENGTH, RULE_SOURCE_LENGTH, RULE_STATUSES

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM audit_coder_levels WHERE practice_id = $1',\n"
    "    'DELETE FROM notes WHERE practice_id = $1',\n"
    "    'DELETE FROM audit_projects WHERE practice_id = $1',\n"
    "END"
)


def _migration(name: str = "0051_project_rules.py"):
    spec = importlib.util.spec_from_file_location(f"migration_{name[:4]}", VERSIONS / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0051_follows_0050_and_its_tables_are_the_models_before_0052():
    module, later = _migration(), _migration("0052_practice_rules.py")
    assert (module.revision, module.down_revision) == ("0051", "0050")
    assert (module.STATUSES + later.ADDED_STATUSES, module.KIND_LENGTH, module.SOURCE_LENGTH, module.MODEL_LENGTH) == (
        RULE_STATUSES,
        RULE_KIND_LENGTH,
        RULE_SOURCE_LENGTH,
        RULE_MODEL_LENGTH,
    )
    rules = set(Base.metadata.tables[module.RULES].columns.keys())
    added_in_0081 = {"preset_rule"}
    assert rules == set(module.RULE_WRITTEN_ONCE) | set(module.RULE_UPDATES) | set(later.COPY_COLUMNS) | added_in_0081
    hits = {"id", "created_at", "practice_id", "project_id", "rule_id", "note_id"}
    assert set(Base.metadata.tables[module.HITS].columns.keys()) == hits
    drafts = {
        "id",
        "created_at",
        "practice_id",
        "project_id",
        "created_by",
        "text",
        "answer",
        "model",
        "input_tokens",
        "output_tokens",
        "cost_microusd",
        "price_snapshot",
    }
    assert set(Base.metadata.tables[module.DRAFTS].columns.keys()) == drafts


def test_the_purge_removes_hits_rules_and_drafts_before_notes_and_projects():
    module = _migration()
    body = module.purge_with_rules(PURGE_BODY)
    hits = body.index("DELETE FROM audit_rule_hits WHERE practice_id = $1")
    rules = body.index("DELETE FROM audit_project_rules WHERE practice_id = $1")
    drafts = body.index("DELETE FROM audit_rule_drafts WHERE practice_id = $1")
    assert hits < rules < drafts < body.index("DELETE FROM notes") < body.index("DELETE FROM audit_projects")
    assert module.purge_without_rules(body) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_rules(body)
    with pytest.raises(RuntimeError):
        module.purge_without_rules(PURGE_BODY)


def test_drafts_are_append_only_rules_are_never_deleted_and_hits_are_scoped_to_one_audit():
    module = _migration()
    source = (VERSIONS / "0051_project_rules.py").read_text(encoding="utf-8")
    assert module.DRAFT_TRIGGERS == ("bodha_append_only", "bodha_stamp", "bodha_no_truncate", "bodha_rule_scope")
    assert module.RULE_TRIGGERS == ("bodha_no_delete", "bodha_write_once", "bodha_rule_scope")
    assert "GRANT SELECT, INSERT, DELETE ON {HITS}" in source
    assert "project_id = NEW.project_id" in module.CREATE_HIT_SCOPE_GUARD
    assert "practice_id = NEW.practice_id" in module.CREATE_SCOPE_GUARD
