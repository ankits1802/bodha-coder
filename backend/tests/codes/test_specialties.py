from __future__ import annotations

import pytest

from app.codes.em_benchmarks import default_em_benchmarks
from app.codes.specialties import SPECIALTIES, specialty_named


def test_every_specialty_has_its_own_key_and_name():
    assert len({specialty.key for specialty in SPECIALTIES}) == len(SPECIALTIES)
    assert len({specialty.name.casefold() for specialty in SPECIALTIES}) == len(SPECIALTIES)
    assert all(specialty.covers for specialty in SPECIALTIES)
    assert [specialty.name for specialty in SPECIALTIES] == sorted(specialty.name for specialty in SPECIALTIES)


def test_a_saved_specialty_is_found_whatever_its_case_or_spacing():
    podiatry = specialty_named("  podiatry ")
    assert podiatry is not None and podiatry.name == "Podiatry"
    assert specialty_named("Allergy  AND immunology") is specialty_named("Allergy and Immunology")
    assert specialty_named("Aerospace medicine") is None
    assert specialty_named(None) is None


@pytest.mark.parametrize(
    ("chosen", "cms"),
    [
        ("Ear, Nose and Throat", "OTOLARYNGOLOGY"),
        ("Colon and Rectal Surgery", "COLORECTAL SURGERY (FORMERLY PROCTOLOGY)"),
        ("Psychology", "CLINICAL PSYCHOLOGIST"),
        ("Family Medicine", "FAMILY PRACTICE"),
        ("Wound Care", None),
    ],
)
def test_a_chosen_specialty_finds_its_medicare_benchmark(chosen, cms):
    assert default_em_benchmarks().specialty_for(chosen) == cms
