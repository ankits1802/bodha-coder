import json
import shutil
from datetime import date

import pytest

from app.codes.icd import (
    DATA_DIR,
    RELEASES,
    IcdDataCorrupt,
    code_set_gap,
    load_catalog,
    load_release,
    release_for,
    release_name,
)
from app.codes.icd_conventions import IcdConventionsCorrupt, conventions_for, load_conventions

PARKINSONS_WITHOUT_DYSKINESIA = "Parkinson's disease without dyskinesia, without mention of fluctuations"
OLDER_RELEASES = [
    ("2023", 96745, 73639, "2022-10-01", "2023-03-31"),
    ("2023-04", 96795, 73674, "2023-04-01", "2023-09-30"),
    ("2024", 97296, 74044, "2023-10-01", "2024-09-30"),
]


@pytest.fixture(scope="module")
def icd():
    return load_catalog()


def _manifest(name: str) -> dict:
    return json.loads((DATA_DIR / f"{name}.meta.json").read_text(encoding="utf-8"))


def test_the_april_2023_update_serves_from_1_april_and_the_october_release_before_it():
    assert release_for(date(2022, 9, 30)) is None
    assert [release_for(date(2022, 10, 1)), release_for(date(2023, 3, 31))] == ["2023", "2023"]
    assert [release_for(date(2023, 4, 1)), release_for(date(2023, 9, 30))] == ["2023-04", "2023-04"]
    assert [release_for(date(2023, 10, 1)), release_for(date(2024, 9, 30))] == ["2024", "2024"]
    assert release_for(date(2024, 10, 1)) == "2025"


def test_a_fiscal_year_with_only_its_april_update_has_no_code_set_before_april():
    assert release_for(date(2023, 1, 15), ("2023-04", "2024")) is None
    april_only, october_missing = ("2023-04", "2024"), ("2022", "2023-04")
    assert code_set_gap(date(2023, 1, 15), april_only) == "No code set for dates of service before 1 Apr 2023"
    assert code_set_gap(date(2023, 1, 15), october_missing) == "No code set for dates of service in fiscal year 2023"


def test_z59_1_is_billable_until_the_april_2023_update_splits_it(icd):
    october, april = icd.for_service_date(date(2023, 3, 31)), icd.for_service_date(date(2023, 4, 1))
    assert (october.release, april.release) == ("2023", "2023-04")
    assert (october.get("Z59.1").billable, october.get("Z59.10")) == (True, None)
    assert april.get("Z59.1").billable is False
    assert april.get("Z59.10").description == "Inadequate housing, unspecified"
    assert [entry.code for entry in april.more_specific("Z59.1")] == ["Z59.10", "Z59.11", "Z59.12", "Z59.19"]
    assert october.get("Z59.87").description == "Material hardship"


def test_a_2024_visit_reads_the_fy2024_release_where_parkinsons_disease_needs_its_new_detail(icd):
    release = icd.for_service_date(date(2024, 6, 12))
    assert release.release == "2024"
    assert release.get("G20").billable is False
    assert release.get("G20.A1").description == PARKINSONS_WITHOUT_DYSKINESIA
    assert icd.for_service_date(date(2023, 9, 29)).get("G20").billable is True
    assert icd.for_service_date(date(2023, 9, 29)).get("G20.A1") is None
    assert release.get("I10").description == "Essential (primary) hypertension"


def test_the_defense_packet_names_an_update_apart_from_its_fiscal_year():
    assert release_name("2027") == "FY2027 release"
    assert release_name("2023-04") == "FY2023 April 1 update"


@pytest.mark.parametrize(("release", "codes", "billable", "first", "last"), OLDER_RELEASES)
def test_the_older_manifests_count_the_source_rows_and_name_the_days_they_serve(release, codes, billable, first, last):
    manifest = _manifest(f"icd10cm_{release}")
    assert (manifest["release"], manifest["totalCodes"], manifest["billableCodes"]) == (release, codes, billable)
    assert (manifest["servesFrom"], manifest["servesThrough"]) == (first, last)
    assert manifest["sourceUrl"].startswith(("https://www.cms.gov/files/zip/", "https://ftp.cdc.gov/pub/"))
    assert len(manifest["sourceZipSha256"]) == 64 and len(manifest["orderFileSha256"]) == 64


@pytest.mark.parametrize("release", RELEASES)
def test_every_release_has_codes_and_conventions_and_serves_the_days_its_manifest_names(release):
    manifest = _manifest(f"icd10cm_{release}")
    assert len(load_release(release).more_specific("E11")) > 0
    assert conventions_for(release) is not None
    if "servesFrom" in manifest:
        days = (date.fromisoformat(manifest["servesFrom"]), date.fromisoformat(manifest["servesThrough"]))
        assert [release_for(day) for day in days] == [release, release]


def test_a_changed_artefact_of_an_older_release_is_refused(tmp_path):
    for path in DATA_DIR.glob("icd10cm_2023-04.*"):
        shutil.copy(path, tmp_path / path.name)
    artefact = tmp_path / "icd10cm_2023-04.tsv.gz"
    artefact.write_bytes(artefact.read_bytes() + b"\0")

    with pytest.raises(IcdDataCorrupt, match="checksum"):
        load_release("2023-04", data_dir=tmp_path)


def test_an_older_manifest_with_another_count_is_refused(tmp_path):
    for path in DATA_DIR.glob("icd10cm_2024.*"):
        shutil.copy(path, tmp_path / path.name)
    manifest_path = tmp_path / "icd10cm_2024.meta.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_path.write_text(json.dumps({**manifest, "totalCodes": manifest["totalCodes"] + 1}), encoding="utf-8")

    with pytest.raises(IcdDataCorrupt, match="97296 codes, manifest says 97297"):
        load_release("2024", data_dir=tmp_path)


def test_changed_conventions_of_an_older_release_are_refused(tmp_path):
    for path in DATA_DIR.glob("icd10cm_conventions_2023.*"):
        shutil.copy(path, tmp_path / path.name)
    artefact = tmp_path / "icd10cm_conventions_2023.tsv.gz"
    artefact.write_bytes(artefact.read_bytes() + b"\0")

    with pytest.raises(IcdConventionsCorrupt, match="checksum"):
        load_conventions("2023", data_dir=tmp_path)
