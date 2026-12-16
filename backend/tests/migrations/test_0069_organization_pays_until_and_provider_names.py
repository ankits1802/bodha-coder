import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import Date

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = VERSIONS / "0069_organization_pays_until_and_provider_names.py"


def _migration():
    spec = importlib.util.spec_from_file_location("migration_0069", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Rows:
    def __init__(self, rows: list[tuple[str, str]]) -> None:
        self.rows = rows

    def all(self) -> list[tuple[str, str]]:
        return self.rows


class _Bind:
    def __init__(self, rows: list[tuple[str, str]]) -> None:
        self.rows = rows
        self.filled: list[dict[str, str]] = []

    def execute(self, statement, values=None) -> _Rows:
        if values is not None:
            self.filled.append(values)
        return _Rows(self.rows)


def test_0069_follows_an_earlier_revision_and_adds_the_columns_the_model_has():
    module = _migration()
    assert module.revision == "0069"
    assert list(VERSIONS.glob(f"{module.down_revision}_*.py"))
    column = Base.metadata.tables[module.PRACTICES].columns[module.PAYS_UNTIL]
    assert (column.nullable, isinstance(column.type, Date)) == (True, True)
    providers = Base.metadata.tables[module.PROVIDERS].columns
    assert [(name, providers[name].nullable, providers[name].type.length) for name, _ in module.NAME_PARTS] == [
        ("last_name", True, 60),
        ("first_name", True, 35),
        ("name_suffix", True, 10),
    ]
    assert [length for _, length in module.NAME_PARTS] == [60, 35, 10]


@pytest.mark.parametrize(
    ("name", "parts"),
    [
        ("Elena Varga", ("Varga", "Elena")),
        ("  Amara   Okafor ", ("Okafor", "Amara")),
        ("Liam O'Neil", ("O'Neil", "Liam")),
        ("Ana Ruiz-Soto", ("Ruiz-Soto", "Ana")),
    ],
)
def test_a_name_of_a_first_and_a_last_word_is_split(name, parts):
    assert _migration().name_parts(name) == parts


@pytest.mark.parametrize(
    "name",
    [
        "Varga",
        "Mary Ann Varga",
        "Varga, Elena",
        "VARGA ELENA",
        "elena varga",
        "Dr Varga",
        "Elena Md",
        "Elena Jr",
        "De Leon",
        "E. Varga",
        "Elena Varga2",
        "Ana Ruiz-Soto-Lee",
        "Ana O'Ruiz-Soto",
        "McKay Lee",
    ],
)
def test_a_name_that_could_be_split_more_than_one_way_is_left_for_the_practice(name):
    assert _migration().name_parts(name) is None


def test_only_providers_with_a_plain_two_word_name_are_filled():
    bind = _Bind([("p1", "Elena Varga"), ("p2", "Varga, Elena"), ("p3", "Dr Amara Okafor"), ("p4", "Liam O'Neil")])

    assert _migration().fill_names(bind) == 2
    assert bind.filled == [
        {"id": "p1", "last": "Varga", "first": "Elena"},
        {"id": "p4", "last": "O'Neil", "first": "Liam"},
    ]
