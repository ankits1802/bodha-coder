import importlib.util
from pathlib import Path

import pytest

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
PURGE_BODY = (
    "BEGIN\n"
    "    'DELETE FROM addendum_drafts WHERE practice_id = $1',\n"
    "    'DELETE FROM addendum_requests WHERE practice_id = $1',\n"
    "END"
)


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0035", VERSIONS / "0035_review_rounds.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0035_follows_0034_and_matches_the_models():
    module = _migration()
    assert (module.revision, module.down_revision) == ("0035", "0034")
    assert {"review_rounds", "review_round_notes"} <= set(Base.metadata.tables)
    notes = Base.metadata.tables["notes"]
    practices = Base.metadata.tables["practices"]
    assert {"level_group", "sampleable"} <= set(notes.c.keys())
    assert {"ask_raise_approval", "ask_lower_acceptance", "sample_pass_percent"} <= set(practices.c.keys())
    assert "confirm_level_changes" not in practices.c and "hold_until_confirmed" not in practices.c


def test_the_purge_deletes_rounds_before_the_requests_and_the_downgrade_takes_them_out_again():
    module = _migration()
    upgraded = module.purge_with_rounds(PURGE_BODY)
    assert (
        upgraded.index("review_round_notes") < upgraded.index("review_rounds WHERE") < upgraded.index("addendum_drafts")
    )
    assert module.purge_without_rounds(upgraded) == PURGE_BODY
    with pytest.raises(RuntimeError):
        module.purge_with_rounds(upgraded)
    with pytest.raises(RuntimeError):
        module.purge_without_rounds(PURGE_BODY)
