import importlib.util
from pathlib import Path

import pytest

from app.models import Base
from app.models.ocr_runs import OCR_ENGINE_LENGTH, OCR_OUTCOMES

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM suggestions WHERE note_id IN (SELECT id FROM notes WHERE practice_id = $1)',\n"
    "    'DELETE FROM note_texts WHERE note_id IN (SELECT id FROM notes WHERE practice_id = $1)',\n"
    "    'DELETE FROM notes WHERE practice_id = $1',\n"
    "END"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0039", VERSIONS / "0039_ocr_runs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_migration_follows_0038_and_allows_exactly_the_outcomes_the_model_names():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0039", "0038")
    assert (module.OUTCOMES, module.ENGINE_LENGTH) == (OCR_OUTCOMES, OCR_ENGINE_LENGTH)
    columns = {"id", "created_at", "note_id", "file_sha256", "outcome", "engine", "pages_read", "pages_skipped"}
    assert set(Base.metadata.tables[module.RUNS].columns.keys()) == columns | {"words_key"}


def test_the_practice_purge_removes_ocr_runs_before_the_notes_they_belong_to():
    module = _migration()
    body = module.purge_with_ocr_runs(PURGE_BODY)
    runs = body.index("DELETE FROM ocr_runs WHERE note_id IN (SELECT id FROM notes WHERE practice_id = $1)")
    assert runs < body.index("DELETE FROM note_texts") < body.index("DELETE FROM notes WHERE practice_id = $1")
    assert module.purge_without_ocr_runs(body) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_ocr_runs(body)
    with pytest.raises(RuntimeError):
        module.purge_without_ocr_runs(PURGE_BODY)
