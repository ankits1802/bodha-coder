import shutil
from datetime import date

import pytest

from app.codes.cms_codes import DATA_DIR, MANIFEST, CmsCodesCorrupt, code_standing, is_priced, load_cms_code_dates

SERVICE_DAY = date(2026, 11, 25)


@pytest.mark.parametrize(
    "code",
    [
        *("36415", "81002", "81003", "87880", "87804", "87635", "85025", "80053", "83036", "82962", "94760"),
        *("90686", "90662", "G0008", "G0009", "G0010", "Q2035"),
        *("J1100", "J3420", "J1885", "J0696", "J7030", "J3301", "J0897", "J0585", "J1745", "J9312"),
        "0001U",
    ],
)
def test_lab_vaccine_and_drug_codes_are_cms_codes_on_a_2026_date_of_service(code):
    assert code_standing(code, SERVICE_DAY).confirmed is True


@pytest.mark.parametrize(
    ("code", "day", "confirmed"),
    [
        ("J1030", date(2024, 3, 31), True),
        ("J1030", date(2024, 4, 1), False),
        ("G2211", date(2026, 12, 31), True),
        ("G2211", date(2027, 1, 1), False),
        ("J0671", date(2027, 3, 31), False),
        ("J0671", date(2027, 4, 1), True),
    ],
)
def test_a_level_ii_code_counts_from_its_cms_add_date_through_its_termination_date(code, day, confirmed):
    assert code_standing(code, day).confirmed is confirmed


def test_an_ended_or_later_code_names_the_day_that_decides_it():
    assert code_standing("G2211", date(2027, 1, 5)).ended == date(2026, 12, 31)
    assert code_standing("J0671", date(2027, 1, 5)).starts == date(2027, 4, 1)


def test_a_code_in_no_cms_set_is_not_confirmed():
    assert code_standing("99999", SERVICE_DAY).confirmed is False
    assert code_standing("J1030", SERVICE_DAY).confirmed is False


def test_an_undated_check_reads_the_whole_of_2026():
    assert code_standing("G2211", None).confirmed is True
    assert code_standing("J1030", None).confirmed is False


@pytest.mark.parametrize(
    ("code", "day", "priced"),
    [
        ("99214", SERVICE_DAY, True),
        ("94760", SERVICE_DAY, True),
        ("G2211", SERVICE_DAY, True),
        ("G2211", date(2023, 6, 1), False),
        ("90686", SERVICE_DAY, False),
        ("G0008", SERVICE_DAY, False),
        ("J1100", SERVICE_DAY, False),
        ("36415", SERVICE_DAY, False),
    ],
)
def test_only_codes_with_a_payable_status_and_relative_values_are_priced(code, day, priced):
    assert is_priced(code, day) is priced


def test_a_changed_code_file_is_refused(tmp_path):
    for name in (MANIFEST, "cms_codes.tsv.gz"):
        shutil.copy(DATA_DIR / name, tmp_path / name)
    (tmp_path / "cms_codes.tsv.gz").write_bytes(b"tampered")

    with pytest.raises(CmsCodesCorrupt, match="does not match its manifest checksum"):
        load_cms_code_dates(data_dir=tmp_path)
