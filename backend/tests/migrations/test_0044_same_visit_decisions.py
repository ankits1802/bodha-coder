import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import CheckConstraint

from app.models import NOTE_CHANGE_FIELDS, Base
from app.models.tables import LANE_REASONS
from app.services.routing import SAME_VISIT_LANE_REASON
from app.services.same_visits import SEPARATE_VISITS

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0044", VERSIONS / "0044_same_visit_decisions.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Bind:
    def __init__(self, decisions: int) -> None:
        self.decisions = decisions
        self.statements: list[str] = []

    def exec_driver_sql(self, statement: str) -> None:
        self.statements.append(statement)

    def scalar(self, statement) -> int:
        self.statements.append(str(statement))
        return self.decisions


class _Op:
    def __init__(self, bind: _Bind) -> None:
        self._bind = bind

    def get_bind(self) -> _Bind:
        return self._bind


def _checks(table: str) -> dict[str, str]:
    constraints = Base.metadata.tables[table].constraints
    return {item.name: str(item.sqltext) for item in constraints if isinstance(item, CheckConstraint)}


def _run(monkeypatch, step: str, decisions: int = 0) -> list[str]:
    module = _migration()
    bind = _Bind(decisions)
    monkeypatch.setattr(module, "op", _Op(bind))
    getattr(module, step)()
    return bind.statements


def test_0044_follows_0043_and_its_checks_are_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0044", "0043")
    assert (*module.EARLIER_LANE_REASONS, module.SAME_VISIT) == LANE_REASONS
    assert (*module.EARLIER_FIELDS, module.SEPARATE_VISIT) == NOTE_CHANGE_FIELDS
    assert (module.SAME_VISIT, module.SEPARATE_VISIT) == (SAME_VISIT_LANE_REASON, SEPARATE_VISITS)
    upgraded_reasons = module.lane_reason_check(LANE_REASONS)
    assert _checks("notes")[module.LANE_REASON_CHECK] == upgraded_reasons
    assert _checks("note_changes")[module.FIELD_CHECK] == module.field_check(NOTE_CHANGE_FIELDS)


def test_the_upgrade_widens_both_checks_and_validates_them(monkeypatch):
    statements = _run(monkeypatch, "upgrade")

    assert statements[0] == LOCK_TIMEOUT
    assert statements[1:4] == [
        "ALTER TABLE notes DROP CONSTRAINT ck_notes_lane_reason_allowed",
        "ALTER TABLE notes ADD CONSTRAINT ck_notes_lane_reason_allowed CHECK "
        "(lane_reason IS NULL OR lane_reason IN ('flagged', 'levels_too_high', 'audit_risk', 'waiting_on_provider', "
        "'code_changes', 'questions', 'matches', 'returned', 'same_visit')) NOT VALID",
        "ALTER TABLE notes VALIDATE CONSTRAINT ck_notes_lane_reason_allowed",
    ]
    assert statements[4:] == [
        "ALTER TABLE note_changes DROP CONSTRAINT ck_note_changes_field_allowed",
        "ALTER TABLE note_changes ADD CONSTRAINT ck_note_changes_field_allowed CHECK "
        "(field IN ('status', 'flag', 'payer', 'assignee', 'visit_type', 'separate_visit')) NOT VALID",
        "ALTER TABLE note_changes VALIDATE CONSTRAINT ck_note_changes_field_allowed",
    ]


def test_the_downgrade_moves_same_visit_notes_to_the_coder_and_narrows_the_checks(monkeypatch):
    statements = _run(monkeypatch, "downgrade")

    assert statements[:3] == [
        "SELECT count(*) FROM note_changes WHERE field = 'separate_visit'",
        LOCK_TIMEOUT,
        "UPDATE notes SET lane = 'coder', lane_reason = 'code_changes', headline = 'Same visit as another note' "
        "WHERE lane_reason = 'same_visit'",
    ]
    assert "'same_visit'" not in statements[4] and "'separate_visit'" not in statements[7]


def test_the_downgrade_refuses_while_a_separate_visits_decision_is_kept(monkeypatch):
    with pytest.raises(RuntimeError) as refused:
        _run(monkeypatch, "downgrade", decisions=1)

    assert "0044 is not downgraded" in str(refused.value)
