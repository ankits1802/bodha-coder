import importlib.util
from pathlib import Path

import pytest

from app.codes.project_rules import ANSWERS
from app.models import Base
from app.models.rule_answers import (
    CHECK_ERROR_LENGTH,
    CHECK_MODEL_LENGTH,
    CHECK_PROMPT_VERSION_LENGTH,
    CHECK_STATUS_LENGTH,
    CHECK_STATUSES,
    RULE_ANSWER_LENGTH,
    RULE_ANSWER_RESULTS,
)

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM analysis_failures WHERE analysis_id IN\n"
    "       (SELECT analyses.id FROM analyses JOIN notes ON notes.id = analyses.note_id\n"
    "        WHERE notes.practice_id = $1)',\n"
    "    'DELETE FROM analyses WHERE note_id IN (SELECT id FROM notes WHERE practice_id = $1)',\n"
    "    'DELETE FROM audit_rule_hits WHERE practice_id = $1',\n"
    "    'DELETE FROM audit_project_rules WHERE practice_id = $1',\n"
    "    'DELETE FROM notes WHERE practice_id = $1',\n"
    "END"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0055", VERSIONS / "0055_rule_answers.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0055_follows_0053_and_its_tables_are_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0055", "0053")
    assert (module.RESULTS, module.RESULT_LENGTH) == (RULE_ANSWER_RESULTS, RULE_ANSWER_LENGTH)
    assert RULE_ANSWER_RESULTS == ANSWERS
    assert (module.CHECK_STATUSES, module.STATUS_LENGTH, module.ERROR_LENGTH) == (
        CHECK_STATUSES,
        CHECK_STATUS_LENGTH,
        CHECK_ERROR_LENGTH,
    )
    assert (module.MODEL_LENGTH, module.PROMPT_VERSION_LENGTH) == (CHECK_MODEL_LENGTH, CHECK_PROMPT_VERSION_LENGTH)
    answers = {
        "id",
        "created_at",
        "practice_id",
        "project_id",
        "rule_id",
        "note_id",
        "result",
        "quote",
        "answered_at",
        "analysis_id",
        "check_id",
    }
    assert set(Base.metadata.tables[module.ANSWERS].columns.keys()) == answers
    checks = set(Base.metadata.tables[module.CHECKS].columns.keys())
    assert checks == {
        "id",
        "created_at",
        "practice_id",
        "project_id",
        "note_id",
        "run_id",
        "rule_ids",
        "requested_by",
    } | set(module.CHECK_UPDATES)


def test_an_answer_goes_with_its_rule_and_names_one_source():
    rule = next(
        key
        for key in Base.metadata.tables["audit_rule_answers"].foreign_keys
        if key.column.table.name == "audit_project_rules"
    )
    constraints = {constraint.name for constraint in Base.metadata.tables["audit_rule_answers"].constraints}
    assert rule.ondelete == "CASCADE"
    assert "uq_audit_rule_answers_rule_note" in constraints
    assert "ck_audit_rule_answers_one_source" in constraints


def test_the_purge_removes_answers_then_checks_before_the_analyses_they_name():
    module = _migration()
    body = module.purge_with_answers(PURGE_BODY)
    answers = body.index("DELETE FROM audit_rule_answers WHERE practice_id = $1")
    checks = body.index("DELETE FROM audit_rule_checks WHERE practice_id = $1")
    assert body.index("DELETE FROM analysis_failures") < answers < checks < body.index("DELETE FROM analyses")
    assert checks < body.index("DELETE FROM audit_project_rules") < body.index("DELETE FROM notes")
    assert module.purge_without_answers(body) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_answers(body)
    with pytest.raises(RuntimeError):
        module.purge_without_answers(PURGE_BODY)


def test_checks_and_answers_are_scoped_to_their_audit_and_the_runtime_may_replace_answers():
    source = (VERSIONS / "0055_rule_answers.py").read_text(encoding="utf-8")
    module = _migration()
    assert (module.PROJECT_SCOPE, module.NOTE_AND_RULE_SCOPE) == ("bodha_rule_in_project()", "bodha_hit_in_project()")
    assert "GRANT SELECT, INSERT, DELETE ON {ANSWERS}" in source
    assert "GRANT SELECT, INSERT ON {CHECKS}" in source
