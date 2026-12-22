from __future__ import annotations

from datetime import date

import pytest

from app.ai.file_fields import ON_PAGE, FileFieldsAnswer
from app.services.payer_matching import PayerRef, confident_payer, payer_of
from app.services.quoted_names import only_named
from app.services.upload_matching import MODEL_ONLY, ProviderRef, match_file

VARGA = ProviderRef("varga", "Elena Varga", "1234567893", "22")
OKAFOR = ProviderRef("okafor", "Chidi Okafor Jr.", None, None)
JOSE = ProviderRef("munoz", "José Muñoz", None, None)
OTHER_VARGA = ProviderRef("varga-2", "Tomas Varga", None, None)
PLACES = {
    "11": "Office",
    "21": "Inpatient Hospital",
    "22": "On Campus-Outpatient Hospital",
    "31": "Skilled Nursing Facility",
}
BLUE = PayerRef("blue", "Blue Cross Blue Shield", "commercial")
MEDICARE = PayerRef("medicare", "Medicare Part B", "medicare")


def _answer(**fields) -> FileFieldsAnswer:
    return FileFieldsAnswer.model_validate({name: {**value, "found": ON_PAGE} for name, value in fields.items()})


def _provider(provider_id: str, quote: str, providers=(VARGA, OKAFOR, JOSE)):
    answer = _answer(provider={"id": provider_id, "quote": quote})
    return match_file(only_named(answer, providers, PLACES, ()), providers, PLACES, today=date(2026, 11, 27)).provider


@pytest.mark.parametrize(
    ("provider_id", "quote"),
    [
        ("varga", "Rendering: E. VARGA, MD"),
        ("varga", "NPI: 1234567893"),
        ("okafor", "Signed by Dr Okafor"),
        ("munoz", "Jose Munoz MD"),
    ],
)
def test_a_provider_whose_surname_or_npi_the_quote_holds_is_taken(provider_id, quote):
    assert (_provider(provider_id, quote).value, _provider(provider_id, quote).confidence) == (provider_id, 0.9)


@pytest.mark.parametrize("quote", ["Office Visit", "Referring: Chidi Okafor", "Elena, RN"])
def test_a_quote_that_names_nobody_or_somebody_else_leaves_the_provider_to_check(quote):
    assert _provider("varga", quote).confidence == MODEL_ONLY


def test_a_surname_two_providers_share_needs_the_first_name_too():
    both = (VARGA, OTHER_VARGA)
    assert _provider("varga-2", "Dr Varga", both).confidence == MODEL_ONLY
    assert _provider("varga-2", "Dr Tomas Varga", both).confidence == 0.9


@pytest.mark.parametrize(
    ("code", "quote", "placed"),
    [
        ("31", "Place of service: 31", "31"),
        ("31", "Seen at the SNF", "31"),
        ("31", "Location: Sunrise Nursing Home", "31"),
        ("21", "Hospital rounds", "21"),
        ("21", "Office Visit", "22"),
        ("31", "Follow-up of the patient", "22"),
    ],
)
def test_a_place_the_quote_does_not_name_gives_way_to_the_providers_own(code, quote, placed):
    answer = _answer(provider={"id": "varga", "quote": "Dr Varga"}, place={"code": code, "quote": quote})
    found = match_file(only_named(answer, (VARGA,), PLACES, ()), (VARGA,), PLACES, today=date(2026, 11, 27))
    assert found.place.value == placed


@pytest.mark.parametrize(
    ("payer_id", "quote", "taken"),
    [
        ("blue", "Insurance: BCBS of Texas", "blue"),
        ("blue", "Blue Cross PPO", "blue"),
        ("medicare", "MEDICARE", "medicare"),
        ("medicare", "Insurance: Aetna PPO", None),
        ("blue", "Part of the plan", None),
    ],
)
def test_a_payer_is_taken_only_when_the_quote_names_it(payer_id, quote, taken):
    payers = (BLUE, MEDICARE)
    answer = only_named(_answer(payer={"id": payer_id, "quote": quote}), (), {}, payers)
    assert confident_payer(payer_of(answer, payers)) == taken


def test_a_file_that_was_not_read_stays_unread():
    assert only_named(None, (VARGA,), PLACES, (BLUE,)) is None
