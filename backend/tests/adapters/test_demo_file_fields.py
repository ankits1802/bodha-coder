import json
import textwrap
from datetime import date

import pytest

from app.adapters.demo_file_fields import DemoFileReader
from app.ai.errors import ModelRequestRejected
from app.ai.file_fields import (
    IN_NAME,
    ON_PAGE,
    FieldLists,
    FileFieldsAnswer,
    FileText,
    ListedPayer,
    ListedPlace,
    ListedProvider,
    file_fields_request,
    read_file_fields,
)
from app.codes.billing_codes import Code
from app.services.upload_matching import ProviderRef, match_file, named_codes_text, note_visit_code, seen_patient

TODAY = date(2026, 12, 16)
VARGA = ListedProvider("p-varga", "Elena Varga", "1234567893")
HADDAD = ListedProvider("p-haddad", "Omar Haddad", None)
LISTS = FieldLists(
    (VARGA, HADDAD),
    (ListedPlace("11", "Office"), ListedPlace("31", "Skilled nursing facility")),
    (ListedPayer("p-medicare", "Medicare Part B", "medicare"),),
)
REFS = [ProviderRef("p-varga", "Elena Varga", "1234567893", "11"), ProviderRef("p-haddad", "Omar Haddad", None, "31")]
PLACES = {"11": "Office", "31": "Skilled nursing facility"}
LABELLED = (
    "Patient: Mara Lindqvist   DOB: 03/14/1959   Sex: Female   Date of service: 11/25/2026   "
    "Place of service: 11   Provider: Elena Varga, MD   NPI: 1234567893   Insurance: Medicare Part B   "
    "Assessment and plan: continue lisinopril. CPT coded - 99213-25. Electronically signed: Elena Varga, MD"
)


async def demo_answer(name: str, pages: tuple[str, ...], lists: FieldLists = LISTS) -> FileFieldsAnswer:
    file = FileText(name, pages)
    request = file_fields_request(file, lists)
    reply = await DemoFileReader().generate(request.prompt, schema=request.schema, system=request.system)
    answer = read_file_fields(reply.text, file)
    assert answer is not None
    return answer


def load_note(number: int, patient: str, birth: str) -> str:
    return (
        f"LOADTEST SYNTHETIC note {number}. Patient: {patient}   DOB: {birth}   Date of service: 11/24/2026   "
        "Place of service: 11   Provider: Omar Haddad, MD. Chief complaint: follow-up of chronic conditions. "
        "Electronically signed: Omar Haddad, MD"
    )


async def test_the_demo_reads_a_labelled_synthetic_note():
    answer = await demo_answer("2026-11-25 - MARA LINDQVIST - 99214 - Progress.pdf", (LABELLED,))

    assert (answer.provider.id, answer.provider.npi, answer.provider.found) == ("p-varga", "1234567893", ON_PAGE)
    assert (answer.serviceDate.date, answer.serviceDate.found) == ("2026-11-25", ON_PAGE)
    assert (answer.place.code, answer.place.found) == ("11", ON_PAGE)
    assert (answer.patient.name, answer.patient.birthDate, answer.patient.found) == (
        "Mara Lindqvist",
        "1959-03-14",
        ON_PAGE,
    )
    assert (answer.payer.id, answer.payer.found) == ("p-medicare", ON_PAGE)


async def test_the_demo_answer_passes_every_check_of_the_upload_row():
    answer = await demo_answer("2026-11-25 - MARA LINDQVIST - 99214 - Progress.pdf", (LABELLED,))
    found = match_file(answer, REFS, PLACES, today=TODAY)

    assert (found.provider.value, found.service_date.value, found.place.value) == ("p-varga", date(2026, 11, 25), "11")
    assert found.to_check == []
    assert found.place_read is True


async def test_the_demo_states_the_page_code_and_names_the_file_name_code():
    answer = await demo_answer("2026-11-25 - MARA LINDQVIST - 99214 - Progress.pdf", (LABELLED,))

    assert [(code.code, code.modifiers, code.found) for code in answer.billedCodes] == [
        ("99213", ["25"], ON_PAGE),
        ("99214", [], IN_NAME),
    ]
    assert answer.billedCodes[0].quote == "CPT coded - 99213-25"
    assert named_codes_text(answer) == "99214"
    assert note_visit_code(answer) == Code("99213", "CPT", ("25",))


async def test_the_demo_takes_the_date_patient_and_code_from_a_conventional_file_name_when_the_page_has_no_labels():
    answer = await demo_answer("2026-11-20 - REYES MARISOL - 99309 - Progress.pdf", ("Follow-up visit, stable.",))

    assert (answer.serviceDate.date, answer.serviceDate.found) == ("2026-11-20", IN_NAME)
    assert (answer.patient.name, answer.patient.found) == ("REYES MARISOL", IN_NAME)
    assert [(code.code, code.found) for code in answer.billedCodes] == [("99309", IN_NAME)]
    assert seen_patient(answer, on=TODAY).name == "Reyes Marisol"


async def test_the_demo_never_takes_a_listed_provider_in_the_file_name_as_the_patient():
    answer = await demo_answer("2026-11-20 - Omar Haddad - 99309.pdf", ("Follow-up visit, stable.",))
    turned = await demo_answer("2026-11-20 - VARGA ELENA - 99309.pdf", ("Follow-up visit, stable.",))

    titled = await demo_answer("2026-11-20 - Office Visit - 99309.pdf", ("Follow-up visit, stable.",))

    assert answer.patient.name == ""
    assert turned.patient.name == ""
    assert titled.patient.name == ""


async def test_the_demo_says_when_the_file_name_date_differs_from_the_page_and_stops_the_patient_at_the_next_label():
    page = "Patient: REYES, MARISOL Date of service: 11/25/2026 Place of service: 11"
    differs = await demo_answer("2026-11-21 - REYES MARISOL - 99214.pdf", (page,))
    agrees = await demo_answer("2026-11-25 - REYES MARISOL - 99214.pdf", (page,))

    assert (differs.serviceDate.date, differs.serviceDate.disagrees) == ("2026-11-25", True)
    assert agrees.serviceDate.disagrees is False
    assert differs.patient.name == "REYES, MARISOL"


async def test_the_demo_takes_no_patient_from_a_file_name_outside_the_convention():
    first = await demo_answer("REYES MARISOL - 2026-11-20 - 99309.pdf", ("Follow-up visit, stable.",))
    second = await demo_answer("scan_0042.pdf", ("Follow-up visit, stable.",))

    assert (first.patient.name, second.patient.name) == ("", "")
    assert (second.serviceDate.date, second.billedCodes) == ("", [])


async def test_each_load_test_note_gets_its_own_patient_and_birth_date_even_across_line_breaks():
    names = ("Bodi Kalamuno", "Zeta Morivano")
    births = ("03/14/1959", "07/01/1944")
    answers = [
        await demo_answer(
            f"2026-11-24 - {name.upper()} - 99213 - LOADTEST SYNTHETIC.pdf",
            ("\n".join(textwrap.wrap(load_note(number, name, birth), 40)),),
        )
        for number, name, birth in zip((17, 18), names, births, strict=True)
    ]

    assert [(answer.patient.name, answer.patient.birthDate) for answer in answers] == [
        ("Bodi Kalamuno", "1959-03-14"),
        ("Zeta Morivano", "1944-07-01"),
    ]
    assert [seen_patient(answer, on=TODAY).name for answer in answers] == list(names)
    assert {answer.provider.id for answer in answers} == {"p-haddad"}


async def test_the_patient_ends_with_its_line_so_short_names_never_take_the_next_line():
    first = await demo_answer("visit c.pdf", ("Lakeside progress note\nPatient: Quiet C\nVisit marker C.\nHistory:",))
    second = await demo_answer("visit d.pdf", ("Lakeside progress note\nPatient: Quiet D\nVisit marker D.\nHistory:",))

    assert [(answer.patient.name, answer.patient.quote) for answer in (first, second)] == [
        ("Quiet C", "Patient: Quiet C"),
        ("Quiet D", "Patient: Quiet D"),
    ]


async def test_a_conventional_file_name_names_its_patient_without_a_code():
    answer = await demo_answer("2026-11-21 - OKAFOR JAMES - Visit.pdf", ("2026-11-21 - OKAFOR JAMES - Visit.pdf",))

    assert (answer.patient.name, answer.patient.found) == ("OKAFOR JAMES", ON_PAGE)
    assert answer.billedCodes == []
    assert seen_patient(answer, on=TODAY).name == "Okafor James"


async def test_the_demo_names_no_provider_place_or_payer_outside_the_lists():
    answer = await demo_answer("note.pdf", (LABELLED,), FieldLists())

    assert (answer.provider.id, answer.place.code, answer.payer.id) == ("", "", "")


async def test_the_demo_counts_tokens_and_answers_plain_json():
    request = file_fields_request(FileText("note.pdf", (LABELLED,)), LISTS)
    reply = await DemoFileReader().generate(request.prompt, schema=request.schema, system=request.system)

    assert reply.model == "bodha-demo"
    assert reply.input_tokens == len(request.prompt) // 4
    assert isinstance(json.loads(reply.text), dict)


async def test_a_prompt_without_a_file_is_refused():
    with pytest.raises(ModelRequestRejected):
        await DemoFileReader().generate("Read the attached note.", schema=None)
