import importlib.util
from pathlib import Path

import pytest

from app.models import SECTIONS, Base
from app.models.passages import BAND_LOOKUP, SECTION_LENGTH

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM paypal_charge_attempts WHERE practice_id = $1',\n"
    "    'DELETE FROM chart_usage_sends WHERE practice_id = $1',\n"
    "    'DELETE FROM notes WHERE practice_id = $1',\n"
    "END"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0032", VERSIONS / "0032_copied_text.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_migration_follows_0031_and_allows_exactly_the_sections_the_models_name():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0032", "0031")
    assert (module.SECTIONS, module.SECTION_LENGTH, module.BAND_LOOKUP) == (SECTIONS, SECTION_LENGTH, BAND_LOOKUP)
    assert set(module.NEW_TABLES) <= set(Base.metadata.tables)


def test_the_practice_purge_removes_passages_then_their_notes_then_clusters_before_the_notes():
    module = _migration()
    body = module.purge_with_passages(PURGE_BODY)
    order = [
        body.index("DELETE FROM passages WHERE note_ref IN (SELECT id FROM passage_notes WHERE practice_id = $1)"),
        body.index("DELETE FROM passage_notes WHERE practice_id = $1"),
        body.index("DELETE FROM passage_clusters WHERE practice_id = $1"),
        body.index("DELETE FROM paypal_charge_attempts WHERE practice_id = $1"),
        body.index("DELETE FROM notes WHERE practice_id = $1"),
    ]
    assert order == sorted(order)
    assert module.purge_without_passages(body) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_passages(body)
