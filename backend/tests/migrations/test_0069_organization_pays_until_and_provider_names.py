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
        self.filled: list[tuple[str, dict[str, str | None]]] = []

    def execute(self, statement, values=None) -> _Rows:
        if values is not None:
            self.filled.append((str(statement), values))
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
        ("Elena Varga", ("Varga", "Elena", None)),
        ("  Amara   Okafor ", ("Okafor", "Amara", None)),
        ("Liam O'Neil", ("O'Neil", "Liam", None)),
        ("Ana Ruiz-Soto", ("Ruiz-Soto", "Ana", None)),
        ("Dr. Jane Doe", ("Doe", "Jane", None)),
        ("Jane Doe, MD", ("Doe", "Jane", None)),
        ("Jane Doe MD, PhD", ("Doe", "Jane", None)),
        ("Jane Doe, M.D., Ph.D.", ("Doe", "Jane", None)),
        ("Ms Jane Doe FNP-C", ("Doe", "Jane", None)),
        ("John A. Smith", ("Smith", "John", None)),
        ("John A Smith", ("Smith", "John", None)),
        ("Robert Smith Jr", ("Smith", "Robert", "Jr")),
        ("Robert Smith, Jr.", ("Smith", "Robert", "Jr")),
        ("Dr. John A. Smith III, MD, FACP", ("Smith", "John", "III")),
        ("Mei Du", ("Du", "Mei", None)),
    ],
)
def test_the_first_and_last_name_are_found_around_a_title_an_initial_a_suffix_and_credentials(name, parts):
    assert _migration().name_parts(name) == parts


@pytest.mark.parametrize(
    "name",
    [
        "Varga",
        "Mary Ann Varga",
        "Maria De La Cruz",
        "De Leon",
        "Smith, John",
        "Varga, Elena",
        "Jane Doe,",
        "VARGA ELENA",
        "elena varga",
        "Dr Varga",
        "Elena Md",
        "Anh Do",
        "Elena Jr",
        "E. Varga",
        "A. John Smith",
        "John Smith A.",
        "Elena Varga2",
        "Ana Ruiz-Soto-Lee",
        "Ana O'Ruiz-Soto",
        "McKay Lee",
    ],
)
def test_a_name_that_could_be_split_more_than_one_way_is_left_for_the_practice(name):
    assert _migration().name_parts(name) is None


def test_providers_are_filled_with_their_last_name_first_name_and_suffix_where_the_name_is_clear():
    rows = [
        ("p1", "Elena Varga"),
        ("p2", "Varga, Elena"),
        ("p3", "Dr. Amara Okafor, MD"),
        ("p4", "Robert Smith Jr"),
        ("p5", "Maria De La Cruz"),
    ]
    bind = _Bind(rows)
    fill = "UPDATE providers SET last_name = :last, first_name = :first, name_suffix = :suffix WHERE id = :id"

    assert _migration().fill_names(bind) == 3
    assert bind.filled == [
        (fill, {"id": "p1", "last": "Varga", "first": "Elena", "suffix": None}),
        (fill, {"id": "p3", "last": "Okafor", "first": "Amara", "suffix": None}),
        (fill, {"id": "p4", "last": "Smith", "first": "Robert", "suffix": "Jr"}),
    ]
