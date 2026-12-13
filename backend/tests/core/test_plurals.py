from app.core.plurals import counted, listed_range, plural


def test_a_count_takes_the_singular_only_for_one():
    assert [counted(count, "row") for count in (0, 1, 2)] == ["0 rows", "1 row", "2 rows"]
    assert counted(1_250, "note") == "1,250 notes"
    assert (counted(1, "patient seen often", "patients seen often"), plural(3, "entry", "entries")) == (
        "1 patient seen often",
        "entries",
    )


def test_a_listed_page_names_the_rows_it_shows_from_one():
    assert listed_range(0, 0, "row") == "no rows"
    assert listed_range(1, 0, "row") == "row 1"
    assert listed_range(2, 0, "row") == "rows 1 to 2"
    assert listed_range(50, 100, "item") == "items 101 to 150"
