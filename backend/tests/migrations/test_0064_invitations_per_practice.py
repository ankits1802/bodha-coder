import importlib.util
from pathlib import Path

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0064_invitations_per_practice.py"
LOCK_TIMEOUT = "SET LOCAL lock_timeout = '30s'"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0064", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Recorder:
    def __init__(self) -> None:
        self.steps: list[str] = []

    def exec_driver_sql(self, statement: str) -> None:
        self.steps.append(statement)


class _Op:
    def __init__(self, recorder: _Recorder) -> None:
        self._recorder = recorder

    def get_bind(self) -> _Recorder:
        return self._recorder

    def add_column(self, table: str, column) -> None:
        self._recorder.steps.append(f"add {table}.{column.name} {column.type} null={column.nullable}")

    def create_foreign_key(self, name: str, source: str, referent: str, local: list[str], remote: list[str]) -> None:
        self._recorder.steps.append(f"key {name} {source}({','.join(local)}) {referent}({','.join(remote)})")

    def drop_column(self, table: str, column: str) -> None:
        self._recorder.steps.append(f"drop {table}.{column}")

    def drop_constraint(self, name: str, table: str, type_: str) -> None:
        self._recorder.steps.append(f"drop {type_} {name} on {table}")


def _run(monkeypatch, step: str) -> list[str]:
    module = _migration()
    recorder = _Recorder()
    monkeypatch.setattr(module, "op", _Op(recorder))
    getattr(module, step)()
    return recorder.steps


def test_0064_follows_an_earlier_revision():
    module = _migration()
    assert module.revision == "0064"
    assert isinstance(module.down_revision, str) and module.down_revision < module.revision
    assert len(list(VERSIONS.glob(f"{module.down_revision}_*.py"))) == 1


def test_the_new_columns_are_the_models():
    tokens = Base.metadata.tables["user_tokens"]
    memberships = Base.metadata.tables["practice_memberships"]
    [key] = tokens.columns["practice_id"].foreign_keys
    assert (key.target_fullname, tokens.columns["practice_id"].nullable) == ("practices.id", True)
    assert (memberships.columns["invited_name"].type.length, memberships.columns["invited_name"].nullable) == (
        120,
        True,
    )


def test_upgrade_binds_each_unused_invite_link_only_of_a_person_invited_by_one_practice(monkeypatch):
    steps = _run(monkeypatch, "upgrade")
    assert steps[:4] == [
        LOCK_TIMEOUT,
        "add user_tokens.practice_id VARCHAR(36) null=True",
        "key fk_user_tokens_practice_id_practices user_tokens(practice_id) practices(id)",
        "add practice_memberships.invited_name VARCHAR(120) null=True",
    ]
    [bind] = steps[4:]
    assert bind.startswith("UPDATE user_tokens AS sent SET practice_id = member.practice_id ")
    for condition in (
        "sent.purpose = 'invite'",
        "sent.used_at IS NULL",
        "sent.practice_id IS NULL",
        "member.status = 'invited' AND member.ended_at IS NULL",
        "other.status = 'invited' AND other.ended_at IS NULL) = 1",
    ):
        assert condition in bind


def test_downgrade_removes_both_columns_and_the_key(monkeypatch):
    assert _run(monkeypatch, "downgrade") == [
        LOCK_TIMEOUT,
        "drop practice_memberships.invited_name",
        "drop foreignkey fk_user_tokens_practice_id_practices on user_tokens",
        "drop user_tokens.practice_id",
    ]
