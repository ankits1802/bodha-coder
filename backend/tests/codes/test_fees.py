import json
import shutil
from datetime import date
from decimal import Decimal

import pytest

from app.codes.billing_codes import Code, parse_code_list
from app.codes.fees import DATA_DIR, FeeDataCorrupt, fee_schedule_for, load_fee_schedule, rate_setting_for

SERVICE_DATE = date(2026, 11, 25)


@pytest.fixture(scope="module")
def schedule():
    return load_fee_schedule("2026")


def test_the_release_and_conversion_factor_come_from_the_manifest(schedule):
    assert schedule.release == "RVU26D"
    assert schedule.conversion_factor == Decimal("33.4009")


@pytest.mark.parametrize(
    ("code", "setting", "amount"),
    [
        ("99214", "non_facility", Decimal("135.61")),
        ("99214", "facility", Decimal("84.50")),
        ("99213", "non_facility", Decimal("95.19")),
        ("99215", "non_facility", Decimal("192.39")),
        ("96127", "non_facility", Decimal("5.01")),
        ("G2212", "non_facility", Decimal("34.07")),
        ("99292", "facility", Decimal("100.20")),
    ],
)
def test_the_national_amount_is_the_rvu_total_times_the_conversion_factor(schedule, code, setting, amount):
    assert schedule.unit_amount(code, setting) == amount


@pytest.mark.parametrize("code", ["99417", "3074F", "J1100", "36415", "0054T", "ZZZZZ"])
def test_codes_without_a_national_amount_have_none(schedule, code):
    assert schedule.unit_amount(code, "non_facility") is None


def test_a_claim_estimate_multiplies_units_and_skips_diagnoses(schedule):
    estimate = schedule.estimate(parse_code_list("99214-25, 96127x2, 99417, I10").codes, "non_facility")
    assert [(line.code.label(), line.amount) for line in estimate.lines] == [
        ("99214-25", Decimal("135.61")),
        ("96127 ×2", Decimal("10.02")),
        ("99417", None),
    ]
    assert estimate.total == Decimal("145.63")
    assert estimate.unpriced == ("99417",)


def test_a_modifier_that_changes_the_payment_leaves_the_line_unpriced(schedule):
    estimate = schedule.estimate((Code("99214", "CPT"), Code("20610", "CPT", ("50",))), "non_facility")
    assert [line.amount for line in estimate.lines] == [Decimal("135.61"), None]


@pytest.mark.parametrize(
    ("place", "setting"),
    [("11", "non_facility"), ("12", "non_facility"), ("13", "non_facility"), ("10", "non_facility")]
    + [("32", "non_facility"), ("02", "facility"), ("21", "facility"), ("22", "facility"), ("23", "facility")]
    + [("31", "facility"), ("00", None)],
)
def test_the_place_of_service_picks_the_facility_or_non_facility_rate(place, setting):
    assert rate_setting_for(place) == setting


def test_only_the_vendored_calendar_years_have_a_schedule():
    assert fee_schedule_for(SERVICE_DATE) is not None
    assert fee_schedule_for(date(2025, 1, 1)).release == "RVU25D"
    assert fee_schedule_for(date(2023, 1, 1)).release == "RVU23D"
    assert fee_schedule_for(date(2022, 12, 31)) is None
    assert fee_schedule_for(date(2027, 1, 1)).release == "RVU27A"
    assert fee_schedule_for(date(2028, 1, 1)) is None


@pytest.mark.parametrize(
    ("code", "setting", "amount"),
    [("99214", "non_facility", Decimal("125.18")), ("99310", "facility", Decimal("148.47"))]
    + [("99309", "facility", Decimal("104.16"))],
)
def test_2025_visits_are_priced_from_the_october_2025_release_and_its_single_conversion_factor(code, setting, amount):
    schedule = load_fee_schedule("2025")

    assert (schedule.release, schedule.conversion_factor) == ("RVU25D", Decimal("32.3465"))
    assert schedule.unit_amount(code, setting) == amount


@pytest.mark.parametrize(
    ("code", "setting", "amount"),
    [("99214", "non_facility", Decimal("128.43")), ("99214", "facility", Decimal("97.60"))]
    + [("99310", "facility", Decimal("153.51")), ("99309", "facility", Decimal("106.74"))],
)
def test_2023_visits_are_priced_from_the_october_2023_release_and_its_single_conversion_factor(code, setting, amount):
    schedule = fee_schedule_for(date(2023, 6, 14))

    assert (schedule.release, schedule.conversion_factor) == ("RVU23D", Decimal("33.8872"))
    assert schedule.unit_amount(code, setting) == amount


@pytest.mark.parametrize(
    ("day", "release", "factor", "office", "nursing"),
    [
        (date(2024, 1, 1), "RVU24A", "32.7442", "126.07", "149.97"),
        (date(2024, 3, 8), "RVU24A", "32.7442", "126.07", "149.97"),
        (date(2024, 3, 9), "RVU24D", "33.2875", "128.16", "152.46"),
        (date(2024, 12, 31), "RVU24D", "33.2875", "128.16", "152.46"),
    ],
)
def test_2024_visits_take_the_conversion_factor_of_their_day_which_rose_on_9_march(
    day, release, factor, office, nursing
):
    schedule = fee_schedule_for(day)

    assert (schedule.release, schedule.conversion_factor, schedule.calendar_year) == (release, Decimal(factor), 2024)
    assert schedule.unit_amount("99214", "non_facility") == Decimal(office)
    assert schedule.unit_amount("99310", "facility") == Decimal(nursing)


def test_a_claim_estimate_for_2023_and_2024_notes_prices_g2211_only_once_medicare_paid_it():
    codes = parse_code_list("99214-25, G2211, I10").codes

    in_2023 = fee_schedule_for(date(2023, 11, 2)).estimate(codes, "non_facility")
    in_2024 = fee_schedule_for(date(2024, 5, 1)).estimate(codes, "non_facility")

    assert ([line.amount for line in in_2023.lines], in_2023.unpriced) == ([Decimal("128.43"), None], ("G2211",))
    assert [line.amount for line in in_2024.lines] == [Decimal("128.16"), Decimal("16.31")]
    assert (in_2024.release, in_2024.total) == ("RVU24D", Decimal("144.47"))


def test_the_2024_manifest_names_the_january_release_and_the_day_its_factor_ended():
    manifest = json.loads((DATA_DIR / "pfs_rvu_2024.meta.json").read_text(encoding="utf-8"))
    earlier = manifest["earlierConversionFactor"]

    assert (manifest["release"], manifest["conversionFactor"], manifest["conversionFactorFrom"]) == (
        "RVU24D",
        "33.2875",
        "2024-03-09",
    )
    assert (earlier["release"], earlier["conversionFactor"], earlier["servesThrough"]) == (
        "RVU24A",
        "32.7442",
        "2024-03-08",
    )
    assert len(earlier["sourceZipSha256"]) == 64 and len(earlier["sourceFileSha256"]) == 64


def test_an_earlier_factor_that_does_not_end_the_day_before_the_later_one_is_refused(tmp_path):
    for path in DATA_DIR.glob("pfs_rvu_2024*"):
        shutil.copy(path, tmp_path / path.name)
    manifest_path = tmp_path / "pfs_rvu_2024.meta.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    shifted = {**manifest["earlierConversionFactor"], "servesThrough": "2024-03-09"}
    manifest_path.write_text(json.dumps({**manifest, "earlierConversionFactor": shifted}), encoding="utf-8")

    with pytest.raises(FeeDataCorrupt, match="not the day before 2024-03-09"):
        load_fee_schedule("2024", data_dir=tmp_path)


@pytest.fixture(scope="module")
def schedule_2027():
    return load_fee_schedule("2027")


def test_the_2027_schedule_uses_the_final_rule_conversion_factor(schedule_2027):
    assert schedule_2027.conversion_factor == Decimal("32.6286")
    assert schedule_2027.unit_amount("99214", "non_facility") == Decimal("131.17")


@pytest.mark.parametrize("code", ["99304", "99306", "99309", "99310", "99315", "99316"])
def test_from_2027_nursing_facility_visits_pay_the_same_in_a_facility_and_outside_one(schedule_2027, code):
    assert schedule_2027.unit_amount(code, "facility") == schedule_2027.unit_amount(code, "non_facility")


def test_in_2026_the_skilled_nursing_rate_was_lower(schedule):
    assert schedule.unit_amount("99304", "facility") < schedule.unit_amount("99304", "non_facility")


def test_global_days_mark_the_minor_procedures(schedule, schedule_2027):
    assert schedule.is_zero_day_global("20610")
    assert schedule_2027.is_zero_day_global("69210")
    assert not schedule.is_zero_day_global("17110")
    assert not schedule_2027.is_zero_day_global("99214")


def test_from_2027_the_lower_service_beside_an_office_visit_and_a_zero_day_procedure_is_paid_at_80_percent(
    schedule, schedule_2027
):
    codes = parse_code_list("99214-25, 20610-RT, M17.11").codes
    estimate = schedule_2027.estimate(codes, "non_facility")
    assert [line.amount for line in estimate.lines] == [Decimal("131.17"), Decimal("51.94")]
    assert estimate.same_day_reduction
    assert not schedule.estimate(codes, "non_facility").same_day_reduction
    nursing = schedule_2027.estimate(parse_code_list("99309, 20610").codes, "facility")
    assert not nursing.same_day_reduction


def test_the_same_day_reduction_leaves_services_without_a_global_period_alone(schedule_2027):
    codes = parse_code_list("99214-25, 20610-RT, 96372, M17.11").codes
    estimate = schedule_2027.estimate(codes, "non_facility")
    assert [line.amount for line in estimate.lines] == [Decimal("131.17"), Decimal("51.94"), Decimal("14.68")]


def test_from_2027_b1_adds_16_percent_and_b2_32_percent_of_the_visit_rvus(schedule, schedule_2027):
    office = schedule_2027.estimate(parse_code_list("99214-B1, I10").codes, "non_facility")
    home = schedule_2027.estimate(parse_code_list("99349-B2, I10").codes, "non_facility")
    nursing = schedule_2027.estimate(parse_code_list("99309-B1, I10").codes, "facility")
    assert [line.amount for line in (*office.lines, *home.lines)] == [Decimal("152.15"), Decimal("167.11")]
    assert nursing.lines[0].amount == schedule_2027.unit_amount("99309", "facility")
    before = schedule.estimate(parse_code_list("99214-B1, I10").codes, "non_facility")
    assert before.lines[0].amount == schedule.unit_amount("99214", "non_facility")


def test_a_changed_artefact_is_refused(tmp_path):
    for path in DATA_DIR.glob("pfs_rvu_2026*"):
        shutil.copy(path, tmp_path / path.name)
    artefact = tmp_path / "pfs_rvu_2026.tsv.gz"
    artefact.write_bytes(artefact.read_bytes() + b"\0")

    with pytest.raises(FeeDataCorrupt, match="checksum"):
        load_fee_schedule("2026", data_dir=tmp_path)


def test_a_manifest_with_another_count_is_refused(tmp_path):
    for path in DATA_DIR.glob("pfs_rvu_2026*"):
        shutil.copy(path, tmp_path / path.name)
    manifest_path = tmp_path / "pfs_rvu_2026.meta.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_path.write_text(json.dumps({**manifest, "totalCodes": manifest["totalCodes"] + 1}), encoding="utf-8")

    with pytest.raises(FeeDataCorrupt, match="codes"):
        load_fee_schedule("2026", data_dir=tmp_path)
