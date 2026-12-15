from datetime import date

import pytest

from app.codes.billing_codes import FilenameFacts, parse_note_filename
from app.services.upload_matching import (
    CHECK_BELOW,
    ProviderRef,
    SeenPatient,
    birth_date_in,
    conventional_patient,
    file_name_patient,
    match_file,
    patient_in,
    place_in,
    provider_in,
    seen_patient,
    service_date_in,
)

TODAY = date(2026, 11, 28)
VARGA = ProviderRef("p-varga", "Elena Varga", "1234567893", "11")
HADDAD = ProviderRef("p-haddad", "Omar Haddad", None, "31")
ELENA_RUIZ = ProviderRef("p-ruiz", "Elena Ruiz", None, None)
PROVIDERS = [VARGA, HADDAD]
PLACES = {
    "11": "Office",
    "31": "Skilled nursing facility",
    "32": "Nursing facility",
    "02": "Telehealth, other than home",
}
NO_FACTS = FilenameFacts(None, None, None)


def test_an_npi_on_the_page_names_the_provider_with_the_highest_confidence():
    found = provider_in("Signed by Dr. E. V. NPI: 1234567893", PROVIDERS)
    assert (found.value, found.confidence) == ("p-varga", 0.99)


def test_an_npi_with_a_wrong_check_digit_is_not_trusted():
    assert provider_in("NPI 1234567890", PROVIDERS).value is None


def test_a_full_name_matches_and_a_surname_alone_needs_a_check():
    full = provider_in("Rendering provider: Omar Haddad, DO", PROVIDERS)
    surname = provider_in("Seen by Dr. Haddad today", PROVIDERS)
    assert (full.value, full.confidence) == ("p-haddad", 0.9)
    assert (surname.value, surname.confidence) == ("p-haddad", 0.6)
    assert surname.confidence < CHECK_BELOW


def test_two_providers_whose_names_both_appear_are_not_trusted():
    found = provider_in("Elena Varga and Omar Haddad co-signed", PROVIDERS)
    assert found.confidence == 0.6


def test_a_shared_first_name_alone_names_nobody():
    assert provider_in("Elena called back", [VARGA, ELENA_RUIZ]).value is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Date of service: 11/24/2026", date(2026, 11, 24)),
        ("DOS 2026-11-23", date(2026, 11, 23)),
        ("Visit date: November 22, 2026", date(2026, 11, 22)),
        ("Encounter date: 21 Nov 2026", date(2026, 11, 21)),
        ("Service date: 11/20/26", date(2026, 11, 20)),
    ],
)
def test_a_labelled_date_of_service_is_read_in_the_usual_formats(text, expected):
    found = service_date_in(text, None, today=TODAY)
    assert (found.value, found.confidence) == (expected, 0.95)


def test_the_page_and_the_file_name_agreeing_raise_confidence_and_disagreeing_ask_for_a_check():
    agree = service_date_in("DOS: 11/24/2026", date(2026, 11, 24), today=TODAY)
    disagree = service_date_in("DOS: 11/24/2026", date(2026, 11, 21), today=TODAY)
    assert (agree.value, agree.confidence) == (date(2026, 11, 24), 0.99)
    assert (disagree.value, disagree.confidence) == (date(2026, 11, 24), 0.6)


def test_a_birth_date_and_a_future_date_are_never_the_date_of_service():
    text = "DOB: 03/14/1959 Next visit 12/30/2026 Seen 11/19/2026"
    found = service_date_in(text, None, today=TODAY)
    assert (found.value, found.confidence) == (date(2026, 11, 19), 0.5)


def test_without_any_date_the_file_name_date_is_used():
    found = service_date_in("Follow up visit", date(2026, 11, 18), today=TODAY)
    assert (found.value, found.confidence) == (date(2026, 11, 18), 0.85)


def test_a_labelled_place_wins_over_the_providers_usual_place():
    by_code = place_in("POS: 31", PLACES, VARGA)
    by_name = place_in("Place of service: Skilled nursing facility", PLACES, VARGA)
    usual = place_in("Office visit", PLACES, VARGA)
    assert (by_code.value, by_code.confidence) == ("31", 0.95)
    assert (by_name.value, by_name.confidence) == ("31", 0.95)
    assert (usual.value, usual.confidence) == ("11", 0.8)


def test_an_inactive_or_unknown_place_is_not_chosen():
    assert place_in("POS: 99", PLACES, ELENA_RUIZ).value is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Patient: REYES, MARISOL DOB: 03/14/1959", "Marisol Reyes"),
        ("Patient name: Jonah Pike Age: 41", "Jonah Pike"),
        ("Patient: anna gray MRN 5512", "Anna Gray"),
    ],
)
def test_the_patient_name_is_read_after_its_label_and_stops_at_the_next_label(text, expected):
    found = patient_in(text, None)
    assert (found.value, found.confidence) == (expected, 0.9)


def test_without_a_labelled_patient_the_file_name_patient_is_used():
    found = patient_in("Patient with diabetes", "Reyes Marisol")
    assert (found.value, found.confidence) == ("Reyes Marisol", 0.85)


def test_a_whole_page_is_matched_and_its_confidence_is_the_weakest_of_provider_date_and_place():
    text = "Patient: Jonah Pike\nDate of service: 11/24/2026\nSeen by Dr. Haddad"
    found = match_file([text], NO_FACTS, PROVIDERS, PLACES, today=TODAY)
    assert (found.provider.value, found.service_date.value, found.place.value, found.patient.value) == (
        "p-haddad",
        date(2026, 11, 24),
        "31",
        "Jonah Pike",
    )
    assert (found.confidence, found.to_check, found.place_read) == (0.6, ["provider"], False)


def test_only_a_place_the_page_labels_counts_as_read():
    labelled = match_file(["Seen by Dr. Haddad. POS: 11"], NO_FACTS, PROVIDERS, PLACES, today=TODAY)
    usual = match_file(["Seen by Dr. Haddad"], NO_FACTS, PROVIDERS, PLACES, today=TODAY)
    blank = match_file(["Scanned page"], NO_FACTS, PROVIDERS, PLACES, today=TODAY)
    assert [(found.place.value, found.place_read) for found in (labelled, usual, blank)] == [
        ("11", True),
        ("31", False),
        (None, False),
    ]
    assert blank.to_check == ["provider", "service_date", "place"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Patient: REYES, MARISOL DOB: 03/14/1959 Date of service: 11/24/2026", date(1959, 3, 14)),
        ("Date of birth: March 4, 1950", date(1950, 3, 4)),
        ("D.O.B. 1960-02-01 Sex: F", date(1960, 2, 1)),
        ("Date of service: 11/24/2026", None),
        ("DOB: unknown", None),
        ("DOB: 03/14/59", None),
    ],
)
def test_the_birth_date_is_read_only_after_its_label(text, expected):
    assert birth_date_in(text) == expected


def test_the_patient_seen_is_the_labelled_name_with_its_birth_date_else_the_file_name_patient():
    page = "Patient: REYES, MARISOL\nDOB: 03/14/1959\nDate of service: 11/24/2026"
    assert seen_patient(page, "Pike Jonah") == SeenPatient("Marisol Reyes", date(1959, 3, 14))
    assert seen_patient("Scanned page", "Pike Jonah") == SeenPatient("Pike Jonah", None)
    assert seen_patient("", None) == SeenPatient(None, None)


@pytest.mark.parametrize(
    ("file_name", "named", "conventional"),
    [
        ("2026-11-25 - REYES MARISOL - 99215.pdf", "Reyes Marisol", "Reyes Marisol"),
        ("2026-11-25 - REYES MARISOL - 99215 - Faxed.pdf", "Reyes Marisol", "Reyes Marisol"),
        ("REYES MARISOL - 2026-11-25 - 99215.pdf", "Reyes Marisol", None),
        ("2026-11-25 - 99215 - REYES MARISOL.pdf", "Reyes Marisol", None),
        ("2026-11-25 - Office Visit - 99213.pdf", None, None),
        ("2026-11-25 - PROGRESS NOTE - 99213.pdf", None, None),
        ("2026-11-25 - Follow-up - 99213.pdf", None, None),
        ("2026-11-25 - VARGA ELENA - 99213.pdf", None, None),
        ("2026-11-25 - Elena Varga MD - 99213.pdf", None, None),
        ("2026-11-25 - VARGA - 99213.pdf", None, None),
        ("2026-11-25 - VARGA PETER - 99213.pdf", "Varga Peter", "Varga Peter"),
        ("scan-0042.pdf", None, None),
    ],
)
def test_a_file_name_names_a_patient_only_when_its_name_is_no_document_word_or_provider(file_name, named, conventional):
    facts = parse_note_filename(file_name)
    names = [VARGA.name, HADDAD.name]
    assert (file_name_patient(facts, names), conventional_patient(facts, names)) == (named, conventional)


def test_the_page_names_no_patient_from_a_file_named_for_the_document():
    facts = parse_note_filename("2026-11-25 - Office Visit - 99213.pdf")
    assert match_file(["Seen by Dr. Haddad"], facts, PROVIDERS, PLACES, today=TODAY).patient.value is None


def test_later_pages_fill_only_what_page_one_leaves_empty_and_only_from_labels():
    pages = [
        "Progress note. Seen 11/02/2026 for a cough.",
        "Vitals Date: 11/10/2026 Pulse 72",
        "Patient: Jonah Pike\nDate of service: 11/24/2026\nElectronically signed by Omar Haddad, DO",
    ]
    found = match_file(pages, NO_FACTS, PROVIDERS, PLACES, today=TODAY)
    assert (found.provider.value, found.service_date.value, found.place.value, found.patient.value) == (
        "p-haddad",
        date(2026, 11, 24),
        "31",
        "Jonah Pike",
    )
    assert (found.provider.confidence, found.service_date.confidence, found.to_check) == (0.6, 0.95, ["provider"])


def test_page_one_wins_and_a_later_page_gives_a_provider_by_npi_but_never_an_unlabelled_date():
    told = match_file(
        [
            "Date of service: 11/20/2026 Seen by Elena Varga, MD",
            "Date of service: 11/24/2026 Omar Haddad, DO co-signed",
        ],
        NO_FACTS,
        PROVIDERS,
        PLACES,
        today=TODAY,
    )
    by_npi = match_file(
        ["Office visit", "Labs drawn 11/10/2026. NPI 1234567893"], NO_FACTS, PROVIDERS, PLACES, today=TODAY
    )
    assert (told.provider.value, told.provider.confidence, told.service_date.value) == (
        "p-varga",
        0.9,
        date(2026, 11, 20),
    )
    assert (by_npi.provider.value, by_npi.provider.confidence, by_npi.service_date.value, by_npi.place.value) == (
        "p-varga",
        0.99,
        None,
        "11",
    )
