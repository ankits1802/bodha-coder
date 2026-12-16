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


def test_a_listed_provider_whose_stated_npi_is_not_the_one_on_file_is_only_a_suggestion():
    other_npi = matched(
        {"provider": {"id": "p-varga", "npi": "1003000126", "quote": "Provider: Elena Varga, MD"}},
        page=f"{PAGE}\nNPI 1003000126",
    )
    none_on_file = matched({"provider": {"id": "p-haddad", "npi": "1003000126", "quote": "signed: Omar Haddad, DO"}})

    assert (other_npi.provider.value, other_npi.provider.confidence) == ("p-varga", MODEL_ONLY)
    assert (none_on_file.provider.value, none_on_file.provider.confidence) == ("p-haddad", MODEL_ONLY)
    assert "provider" in other_npi.to_check and "provider" in none_on_file.to_check


def test_a_date_quoted_from_the_page_is_trusted_more_than_one_from_the_file_name():
    on_page = matched({"serviceDate": {"date": "2026-11-24", "quote": "Date of service: 11/24/2026"}})
    in_name = matched({"serviceDate": {"date": "2026-11-24", "quote": "2026-11-24"}}, page="Assessment and plan.")

    assert (on_page.service_date.value, on_page.service_date.confidence) == (date(2026, 11, 24), 0.95)
    assert (in_name.service_date.value, in_name.service_date.confidence) == (date(2026, 11, 24), 0.85)


def test_a_date_without_a_found_quote_is_only_a_suggestion():
    found = matched({"serviceDate": {"date": "2026-11-24", "quote": "Seen on the 24th"}})

    assert (found.service_date.value, found.service_date.confidence) == (date(2026, 11, 24), MODEL_ONLY)
    assert "service_date" in found.to_check


def test_a_date_whose_quote_lacks_its_year_or_its_day_is_only_a_suggestion():
    page = f"{PAGE}\nFollow-up: 11/25/2026\nVisit date: November 24th, 2026\nSeen 11/24"
    other_day = matched({"serviceDate": {"date": "2026-11-24", "quote": "Follow-up: 11/25/2026"}}, page=page)
    no_year = matched({"serviceDate": {"date": "2026-11-24", "quote": "Seen 11/24"}}, page=page)
    written_out = matched(
        {"serviceDate": {"date": "2026-11-24", "quote": "Visit date: November 24th, 2026"}}, page=page
    )

    assert (other_day.service_date.value, other_day.service_date.confidence) == (date(2026, 11, 24), MODEL_ONLY)
    assert (no_year.service_date.value, no_year.service_date.confidence) == (date(2026, 11, 24), MODEL_ONLY)
    assert "service_date" in other_day.to_check and "service_date" in no_year.to_check
    assert (written_out.service_date.value, written_out.service_date.confidence) == (date(2026, 11, 24), 0.95)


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
                {"code": "99999", "quote": "Code 99999"},
                {"code": "93000", "modifiers": ["59"], "quote": "EKG 93000-59"},
            ]
        },
        page=f"{PAGE}\nCode 99999\nEKG 93000-59",
    )

    assert stated_codes(answer) == (WrittenCode("93000", (), "EKG 93000-59"),)


def test_a_vaccine_code_on_a_page_and_a_lab_code_in_the_file_name_are_kept():
    answer = answered(
        {
            "serviceDate": {"date": "2026-11-24", "quote": "Date of service: 11/24/2026"},
            "billedCodes": [
                {"code": "90686", "quote": "Influenza vaccine 90686 given"},
                {"code": "87635", "quote": "87635"},
            ],
        },
        page=f"{PAGE}\nInfluenza vaccine 90686 given",
        name="2026-11-24 - QUILL ADA - 87635 - Progress.pdf",
    )

    assert stated_codes(answer) == (WrittenCode("90686", (), "Influenza vaccine 90686 given"),)
    assert named_codes_text(answer) == "87635"


def test_vaccine_lines_on_the_page_leave_its_one_visit_code():
    line = "CPT coded - 99214, G0008, 90686"
    fields = {
        "serviceDate": {"date": "2026-11-24", "quote": "Date of service: 11/24/2026"},
        "billedCodes": [{"code": code, "quote": line} for code in ("99214", "G0008", "90686")],
    }
    answer = answered(fields, page=f"{PAGE}\n{line}")

    assert [item.code for item in stated_codes(answer)] == ["99214", "G0008", "90686"]
    assert note_visit_code(answer) == Code("99214", "CPT")


def test_a_code_the_file_states_counts_only_within_its_cms_dates_on_the_file_s_date_of_service():
    def read_on(day: str) -> FileFieldsAnswer:
        fields = {"serviceDate": {"date": day, "quote": day}, "billedCodes": [{"code": "J1030", "quote": "J1030"}]}
        return answered(fields, name=f"{day} - QUILL ADA - J1030 - Progress.pdf")

    assert named_codes_text(read_on("2024-03-29")) == "J1030"
    assert named_codes_text(read_on("2024-04-02")) is None


def test_a_code_whose_quote_does_not_hold_it_is_neither_stated_nor_named():
    answer = answered(
        {
            "billedCodes": [
                {"code": "99215", "quote": "CPT coded - 99213-25"},
                {"code": "99212", "quote": "QUILL ADA"},
                {"code": "99213", "quote": "CPT coded - 99213-25"},
            ]
        },
        name="2026-11-24 - QUILL ADA - 99212 - Progress.pdf",
    )

    assert stated_codes(answer) == (WrittenCode("99213", (), "CPT coded - 99213-25"),)
    assert named_codes(answer) == ()
    assert note_visit_code(answer) == Code("99213", "CPT")


def test_a_code_inside_a_longer_number_of_the_file_name_is_not_named():
    answer = answered({"billedCodes": [{"code": "99214", "quote": "992145"}]}, name="2026-11-24 - 992145 - Visit.pdf")

    assert (answer.billedCodes[0].found, named_codes(answer)) == ("name", ())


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
