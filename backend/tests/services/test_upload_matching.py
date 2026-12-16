from datetime import date
from typing import Any

from app.ai.file_fields import FileFieldsAnswer, FileText, located
from app.codes.billing_codes import Code
from app.codes.note_codes import WrittenCode
from app.services.upload_matching import (
    CHECK_BELOW,
    LABELLED_PLACE,
    MODEL_ONLY,
    ProviderRef,
    SeenPatient,
    match_file,
    named_codes,
    named_codes_text,
    note_visit_code,
    seen_patient,
    stated_codes,
)

TODAY = date(2026, 11, 28)
VARGA = ProviderRef("p-varga", "Elena Varga", "1234567893", "11")
HADDAD = ProviderRef("p-haddad", "Omar Haddad", None, "31")
PROVIDERS = [VARGA, HADDAD]
PLACES = {"11": "Office", "31": "Skilled nursing facility", "02": "Telehealth, other than home"}
FILE_NAME = "2026-11-24 - QUILL ADA - 99214 - Progress.pdf"
PAGE = (
    "Patient: MARISOL REYES   DOB: 03/14/1959   Date of service: 11/24/2026   Place of service: 11\n"
    "Provider: Elena Varga, MD   NPI: 1234567893\n"
    "Assessment and plan: hypertension, continue lisinopril. CPT coded - 99213-25\n"
    "Electronically signed: Omar Haddad, DO"
)


def answered(fields: dict[str, Any], *, page: str = PAGE, name: str = FILE_NAME) -> FileFieldsAnswer:
    return located(FileFieldsAnswer.model_validate(fields), FileText(name, (page,)))


def matched(fields: dict[str, Any], **file: str):
    return match_file(answered(fields, **file), PROVIDERS, PLACES, today=TODAY)


def test_an_npi_quoted_from_the_page_names_its_listed_provider_with_the_highest_confidence():
    found = matched({"provider": {"id": "p-varga", "npi": "1234567893", "quote": "NPI: 1234567893"}})

    assert (found.provider.value, found.provider.confidence) == ("p-varga", 0.99)


def test_an_npi_quoted_from_the_page_is_enough_when_the_model_names_no_id():
    found = matched({"provider": {"npi": "1234567893", "quote": "NPI: 1234567893"}})

    assert (found.provider.value, found.provider.confidence) == ("p-varga", 0.99)


def test_a_listed_id_with_its_words_found_on_the_page_is_trusted():
    found = matched({"provider": {"id": "p-haddad", "name": "Omar Haddad", "quote": "signed: Omar Haddad, DO"}})

    assert (found.provider.value, found.provider.confidence) == ("p-haddad", 0.9)
    assert "provider" not in found.to_check


def test_a_listed_id_without_words_found_in_the_file_is_only_the_model_s_suggestion():
    found = matched({"provider": {"id": "p-haddad", "quote": "Attending: Dr. O. Haddad"}})

    assert (found.provider.value, found.provider.confidence) == ("p-haddad", MODEL_ONLY)
    assert "provider" in found.to_check


def test_an_npi_whose_quote_is_not_in_the_file_names_nobody_without_an_id():
    found = matched({"provider": {"npi": "1234567893", "quote": "NPI 1234567893 (from memory)"}})

    assert (found.provider.value, found.provider.confidence) == (None, 0.0)


def test_an_npi_that_is_not_inside_its_own_quote_is_not_matched_by_npi():
    found = matched({"provider": {"id": "p-varga", "npi": "1234567893", "quote": "Provider: Elena Varga, MD"}})

    assert (found.provider.value, found.provider.confidence) == ("p-varga", 0.9)


def test_an_id_outside_the_practice_list_names_nobody():
    found = matched({"provider": {"id": "p-elsewhere", "quote": "signed: Omar Haddad, DO"}})

    assert (found.provider.value, found.provider.confidence) == (None, 0.0)
    assert "provider" in found.to_check


def test_an_npi_of_one_provider_and_the_id_of_another_is_never_trusted():
    found = matched({"provider": {"id": "p-haddad", "npi": "1234567893", "quote": "NPI: 1234567893"}})

    assert found.provider.confidence == MODEL_ONLY
    assert "provider" in found.to_check


def test_a_date_quoted_from_the_page_is_trusted_more_than_one_from_the_file_name():
    on_page = matched({"serviceDate": {"date": "2026-11-24", "quote": "Date of service: 11/24/2026"}})
    in_name = matched({"serviceDate": {"date": "2026-11-24", "quote": "2026-11-24"}}, page="Assessment and plan.")

    assert (on_page.service_date.value, on_page.service_date.confidence) == (date(2026, 11, 24), 0.95)
    assert (in_name.service_date.value, in_name.service_date.confidence) == (date(2026, 11, 24), 0.85)


def test_a_date_without_a_found_quote_is_only_a_suggestion():
    found = matched({"serviceDate": {"date": "2026-11-24", "quote": "Seen on the 24th"}})

    assert (found.service_date.value, found.service_date.confidence) == (date(2026, 11, 24), MODEL_ONLY)
    assert "service_date" in found.to_check


def test_a_date_that_does_not_parse_is_no_date():
    found = matched({"serviceDate": {"date": "24 November 2026", "quote": "Date of service: 11/24/2026"}})

    assert (found.service_date.value, found.service_date.confidence) == (None, 0.0)


def test_a_date_after_today_is_refused():
    found = matched({"serviceDate": {"date": "2026-11-29", "quote": "Date of service: 11/24/2026"}})

    assert (found.service_date.value, found.service_date.confidence) == (None, 0.0)
    assert "service_date" in found.to_check


def test_a_listed_place_quoted_from_the_page_is_read_from_the_note():
    found = matched({"place": {"code": "11", "quote": "Place of service: 11"}})

    assert (found.place.value, found.place.confidence) == ("11", LABELLED_PLACE)
    assert found.place_read is True


def test_a_place_outside_the_list_is_no_place():
    found = matched({"place": {"code": "99", "quote": "Place of service: 11"}})

    assert (found.place.value, found.place.confidence, found.place_read) == (None, 0.0, False)


def test_without_a_read_place_the_provider_s_usual_place_is_used():
    found = matched({"provider": {"id": "p-haddad", "quote": "signed: Omar Haddad, DO"}})

    assert (found.place.value, found.place.confidence, found.place_read) == ("31", 0.8, False)
    assert "place" not in found.to_check


def test_a_listed_place_without_a_found_quote_and_no_provider_is_only_a_suggestion():
    found = matched({"place": {"code": "02", "quote": "Telehealth visit by video"}})

    assert (found.place.value, found.place.confidence) == ("02", MODEL_ONLY)


def test_a_patient_written_in_capitals_is_shown_in_title_case_and_trusted_when_quoted():
    found = matched({"patient": {"name": "MARISOL REYES", "quote": "Patient: MARISOL REYES"}})

    assert (found.patient.value, found.patient.confidence) == ("Marisol Reyes", 0.9)


def test_a_patient_in_mixed_case_keeps_its_spelling_and_without_a_quote_is_a_suggestion():
    found = matched({"patient": {"name": "Ada  McQuill", "quote": "Resident: Ada McQuill"}})

    assert (found.patient.value, found.patient.confidence) == ("Ada McQuill", MODEL_ONLY)


def test_the_birth_date_counts_only_when_the_patient_is_quoted_and_it_is_not_after_today():
    quoted = matched({"patient": {"name": "Marisol Reyes", "birthDate": "1959-03-14", "quote": "MARISOL REYES"}})
    unquoted = matched({"patient": {"name": "Marisol Reyes", "birthDate": "1959-03-14", "quote": "Ms Reyes"}})
    future = matched({"patient": {"name": "Marisol Reyes", "birthDate": "2027-01-01", "quote": "MARISOL REYES"}})

    assert (quoted.birth_date, unquoted.birth_date, future.birth_date) == (date(1959, 3, 14), None, None)


def test_a_file_that_could_not_be_read_leaves_every_field_empty_and_to_check():
    found = match_file(None, PROVIDERS, PLACES, today=TODAY)

    assert (found.provider.value, found.service_date.value, found.place.value, found.patient.value) == (
        None,
        None,
        None,
        None,
    )
    assert found.to_check == ["provider", "service_date", "place"]
    assert found.confidence == 0.0


def test_a_fully_read_file_needs_no_check():
    found = matched(
        {
            "provider": {"id": "p-varga", "npi": "1234567893", "quote": "NPI: 1234567893"},
            "serviceDate": {"date": "2026-11-24", "quote": "Date of service: 11/24/2026"},
            "place": {"code": "11", "quote": "Place of service: 11"},
        }
    )

    assert found.to_check == []
    assert found.confidence == 0.95
    assert found.confidence >= CHECK_BELOW


def test_the_patient_seen_is_the_quoted_name_with_its_birth_date():
    quoted = answered({"patient": {"name": "MARISOL REYES", "birthDate": "1959-03-14", "quote": "MARISOL REYES"}})
    unquoted = answered({"patient": {"name": "Marisol Reyes", "quote": "Ms Reyes"}})

    assert seen_patient(quoted, on=TODAY) == SeenPatient("Marisol Reyes", date(1959, 3, 14))
    assert seen_patient(unquoted, on=TODAY) == SeenPatient(None, None)
    assert seen_patient(None, on=TODAY) == SeenPatient(None, None)


def test_codes_on_a_page_are_stated_and_codes_in_the_file_name_are_named():
    answer = answered(
        {
            "billedCodes": [
                {"code": "99213", "modifiers": ["25"], "quote": "CPT coded - 99213-25"},
                {"code": "99214", "quote": "99214"},
                {"code": "99215", "quote": "Billing: 99215"},
            ]
        }
    )

    assert stated_codes(answer) == (WrittenCode("99213", ("25",), "CPT coded - 99213-25"),)
    assert named_codes(answer) == (WrittenCode("99214", (), "99214"),)


def test_a_code_outside_the_cpt_catalogue_and_a_procedure_modifier_are_dropped():
    answer = answered(
        {
            "billedCodes": [
                {"code": "99999", "quote": "CPT coded - 99213-25"},
                {"code": "93000", "modifiers": ["59"], "quote": "CPT coded - 99213-25"},
            ]
        }
    )

    assert stated_codes(answer) == (WrittenCode("93000", (), "CPT coded - 99213-25"),)


def test_the_codes_in_the_file_name_are_joined_once_each():
    answer = answered(
        {
            "billedCodes": [
                {"code": "99214", "modifiers": ["25"], "quote": "99214"},
                {"code": "99214", "modifiers": ["25"], "quote": "QUILL ADA - 99214"},
                {"code": "93000", "quote": "93000"},
                {"code": "96127", "quote": "Progress"},
            ]
        },
        name="2026-11-24 - QUILL ADA - 99214 - 93000 - Progress.pdf",
    )

    assert named_codes_text(answer) == "99214-25, 93000"
    assert named_codes_text(answered({})) is None
    assert named_codes_text(None) is None


def test_a_page_date_the_model_says_the_file_name_contradicts_is_kept_to_check():
    found = matched({"serviceDate": {"date": "2026-11-24", "disagrees": True, "quote": "Date of service: 11/24/2026"}})

    assert (found.service_date.value, found.service_date.confidence) == (date(2026, 11, 24), 0.6)
    assert "service_date" in found.to_check


def test_a_code_written_in_the_file_name_is_billed_even_when_its_quote_is_on_a_page():
    page = f"{PAGE}\nCPT coded - 99214"
    answer = answered({"billedCodes": [{"code": "99214", "quote": "CPT coded - 99214"}]}, page=page)

    assert named_codes_text(answer) == "99214"
    assert stated_codes(answer) == (WrittenCode("99214", (), "CPT coded - 99214"),)
    assert note_visit_code(answer) == Code("99214", "CPT")


def test_the_visit_code_of_the_note_comes_only_from_its_pages():
    one = answered({"billedCodes": [{"code": "99213", "modifiers": ["25"], "quote": "CPT coded - 99213-25"}]})
    named_only = answered({"billedCodes": [{"code": "99214", "quote": "99214"}]})

    assert note_visit_code(one) == Code("99213", "CPT", ("25",))
    assert note_visit_code(named_only) is None
    assert note_visit_code(None) is None


def test_two_different_visit_codes_on_the_pages_give_no_visit_code():
    page = f"{PAGE}\nLevel of service: 99214"
    answer = answered(
        {
            "billedCodes": [
                {"code": "99213", "quote": "CPT coded - 99213-25"},
                {"code": "99214", "quote": "Level of service: 99214"},
            ]
        },
        page=page,
    )

    assert note_visit_code(answer) is None
