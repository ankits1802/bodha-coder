import importlib.util
from pathlib import Path

import sqlalchemy as sa

from app.models import INBOX_KINDS, InboxItem

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"


def _migration():
    path = VERSIONS / "0082_files_to_split_in_the_inbox.py"
    spec = importlib.util.spec_from_file_location("migration_0082", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0082_follows_0081_and_allows_the_kinds_the_model_names():
    module = _migration()
    checks = {str(item.name) for item in InboxItem.__table__.constraints if isinstance(item, sa.CheckConstraint)}

    assert (module.revision, module.down_revision) == ("0082", "0081")
    assert module.NEW_INBOX_KINDS == INBOX_KINDS
    assert module.KIND_CHECK in checks
