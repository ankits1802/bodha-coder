import importlib.util
from pathlib import Path

from app.models import Base
from app.models.base import NAMING
from app.models.provider_requests import ONE_SENDER

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0043_bodha_sent_requests.py"
REQUESTS = "addendum_requests"


def _load(file_name: str):
    spec = importlib.util.spec_from_file_location(f"migration_{file_name[:4]}", VERSIONS / file_name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_0043_follows_0042_and_matches_the_request_model():
    module = _load(MIGRATION.name)
    requests = Base.metadata.tables[REQUESTS]
    assert (module.revision, module.down_revision) == ("0043", "0042")
    assert requests.c.sent_by.nullable and requests.c.follows_request_id.nullable
    assert [key.target_fullname for key in requests.c.follows_request_id.foreign_keys] == ["addendum_requests.id"]
    assert module.ONE_SENDER == ONE_SENDER == "(sent_by IS NULL) = (follows_request_id IS NOT NULL)"
    assert module.SENDER_CHECK in {constraint.name for constraint in requests.constraints}
    names = {"table_name": REQUESTS, "column_0_name": "follows_request_id", "referred_table_name": REQUESTS}
    assert NAMING["fk"] % names == module.FOLLOWS_KEY


def test_the_written_once_columns_start_from_0033s_and_add_the_followed_request():
    module = _load(MIGRATION.name)
    columns = [name.strip(" '") for name in module.REQUEST_WRITE_ONCE_NOW.split(",")]

    assert module.REQUEST_WRITE_ONCE == _load("0033_provider_requests.py").REQUEST_WRITE_ONCE_NOW
    assert columns[-1] == "follows_request_id" and "sent_by" in columns
    assert set(columns) <= set(Base.metadata.tables[REQUESTS].c.keys())


def test_the_downgrade_refuses_while_bodha_sent_requests_exist_and_no_row_is_rewritten():
    module = _load(MIGRATION.name)
    source = MIGRATION.read_text(encoding="utf-8")

    assert module.DOWNGRADE_BLOCKERS == "SELECT count(*) FROM addendum_requests WHERE sent_by IS NULL"
    assert "DELETE FROM" not in source and " SET " not in source
    assert module.LOCK_TIMEOUT == "SET LOCAL lock_timeout = '30s'"
