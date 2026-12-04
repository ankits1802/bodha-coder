import json
import shutil

import pytest

from app.codes.billing_codes import parse_code_list
from app.codes.icd_conventions import (
    DATA_DIR,
    IcdConventionsCorrupt,
    conventions_for,
    first_listed_order,
    icd_flags,
    is_manifestation,
    load_conventions,
)


@pytest.fixture(scope="module")
def fy2027():
    found = conventions_for("2027")
    assert found is not None
    return found


@pytest.mark.parametrize("code", ["F02.80", "F02.B0", "G63", "M14.671", "D63.8"])
def test_codes_titled_in_diseases_classified_elsewhere_and_their_children_are_manifestations(fy2027, code):
    assert fy2027.is_manifestation(code)


@pytest.mark.parametrize("code", ["G30.1", "E11.42", "I10", "B97.29", "E08.42"])
def test_etiology_and_other_codes_are_not_manifestations(fy2027, code):
    assert not fy2027.is_manifestation(code)


def test_type_1_and_type_2_diabetes_exclude_each_other(fy2027):
    assert fy2027.excludes1_pairs(["E11.9", "E10.9", "I10"]) == [("E119", "E109")]
    assert fy2027.excludes1_pairs(["E11.65", "Z79.84", "I10"]) == []


def test_a_claim_that_lists_a_manifestation_first_or_an_excludes1_pair_is_flagged(fy2027):
    flags = icd_flags(parse_code_list("99305, F02.B0, G30.1").codes, fy2027)
    assert [flag.as_json() for flag in flags] == [
        {"rule": "manifestation_first", "severity": "denial", "codes": ["F02.B0"]}
    ]
    flags = icd_flags(parse_code_list("99214, E11.9, E10.9").codes, fy2027)
    assert [flag.as_json() for flag in flags] == [
        {"rule": "excludes1_pair", "severity": "risk", "codes": ["E11.9", "E10.9"]}
    ]
    assert icd_flags(parse_code_list("99305, G30.1, F02.B0").codes, fy2027) == []


def test_the_first_listed_pointer_skips_a_manifestation_code():
    assert first_listed_order(["F02.B0", "G30.1", "I10"]) == ("G30.1", "F02.B0", "I10")
    assert first_listed_order(["G30.1", "F02.B0"]) == ("G30.1", "F02.B0")
    assert first_listed_order(["F02.B0"]) == ("F02.B0",)
    assert first_listed_order([]) == ()
    assert is_manifestation("G63") and not is_manifestation("E11.42")


def test_the_vendored_manifests_name_their_cdc_sources():
    for release in ("2026", "2027"):
        manifest = json.loads((DATA_DIR / f"icd10cm_conventions_{release}.meta.json").read_text(encoding="utf-8"))
        assert manifest["sourceUrl"].startswith("https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/")
        assert len(manifest["sourceZipSha256"]) == 64 and len(manifest["artefactSha256"]) == 64


def test_a_changed_artefact_is_refused(tmp_path):
    for path in DATA_DIR.glob("icd10cm_conventions_2027*"):
        shutil.copy(path, tmp_path / path.name)
    artefact = tmp_path / "icd10cm_conventions_2027.tsv.gz"
    artefact.write_bytes(artefact.read_bytes() + b"\0")
    with pytest.raises(IcdConventionsCorrupt, match="checksum"):
        load_conventions("2027", data_dir=tmp_path)
