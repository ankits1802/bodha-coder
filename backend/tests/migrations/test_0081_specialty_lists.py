import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa

from app.models import SpecialtyList
from app.models.quality import AuditProjectRule

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE = "BEGIN\n    'DELETE FROM file_reads WHERE practice_id = $1',\nEND"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0081", VERSIONS / "0081_specialty_lists.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _checks(table: sa.Table) -> dict[str, str]:
    return {str(item.name): str(item.sqltext) for item in table.constraints if isinstance(item, sa.CheckConstraint)}


def test_the_rule_checks_of_the_migration_are_the_checks_of_the_model():
    module = _migration()
    checks = _checks(AuditProjectRule.__table__)

    assert (module.revision, module.down_revision) == ("0081", "0080")
    assert checks[module.EXCLUDED_TOGETHER] == module.EXCLUDED_AFTER
    assert {name: checks[name] for name in module.ADDED_CHECKS} == module.ADDED_CHECKS
    names = {item.name for item in AuditProjectRule.__table__.constraints}
    assert module.PRESET_UNIQUE in names


def test_the_origin_of_a_copied_rule_is_written_once():
    assert "'preset_rule'" in _migration().write_once(_migration().PRESET_WRITTEN_ONCE)


def test_a_purge_removes_the_lists_and_the_step_comes_out_again():
    module = _migration()

    held = module.purge_with_lists(PURGE)

    assert SpecialtyList.__tablename__ in held
    assert module.purge_without_lists(held) == PURGE
    with pytest.raises(RuntimeError):
        module.purge_with_lists(held)
