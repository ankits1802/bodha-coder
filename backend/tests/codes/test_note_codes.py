import pytest

from app.codes.billing_codes import Code
from app.codes.note_codes import stated_visit_codes, visit_code_in_note, written_visit_codes

BODY = "\n".join(
    (
        "Chief complaint: follow-up of heart failure.",
        "History of present illness: seen on the unit today.",
        "Weight stable, no new edema.",
        "Breathing comfortably on room air.",
        "Appetite fair, eating half of meals.",
        "Medications reviewed with nursing.",
        "Physical exam: lungs clear, heart regular.",
        "Assessment: chronic heart failure, stable.",
        "Plan: continue furosemide 20 mg daily.",
        "Daily weights, call for gain over 2 lb.",
        "Hypertension: continue lisinopril 10 mg.",
        "Diabetes: A1c 7.2, continue metformin.",
        "Follow up in one week.",
        "Discussed with the charge nurse.",
    )
)


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("CPT: 99306", Code("99306", "CPT")),
        ("CPT code - 99306", Code("99306", "CPT")),
        ("E/M 99306", Code("99306", "CPT")),
        ("Billing: 99306-25", Code("99306", "CPT", ("25",))),
        ("Level of service: 99306", Code("99306", "CPT")),
        ("CPT coded: 99214", Code("99214", "CPT")),
        ("CPT codes code 99214", Code("99214", "CPT")),
        ("cpt CODED - 99309", Code("99309", "CPT")),
    ],
)
def test_a_labelled_visit_code_in_the_note_is_the_billed_visit_code(text, code):
    assert visit_code_in_note(f"{BODY}\n{text}\n{BODY}") == code


def test_a_bare_code_in_the_signature_block_at_the_end_is_the_billed_visit_code():
    assert visit_code_in_note(f"{BODY}\nElectronically signed by Jane Roe, MD\n99306") == Code("99306", "CPT")
    assert visit_code_in_note(f"{BODY}\nJane Roe, MD 99310") == Code("99310", "CPT")
    assert visit_code_in_note(f"{BODY}\n99305 Initial nursing facility care") == Code("99305", "CPT")


def test_a_code_on_the_line_under_its_label_is_stated():
    assert visit_code_in_note(f"CPT coded\n99214\n{BODY}") == Code("99214", "CPT")


def test_the_same_code_at_the_top_and_the_bottom_is_one_code():
    assert visit_code_in_note(f"CPT coded: 99214\n{BODY}\nCPT codes code 99214") == Code("99214", "CPT")
    assert visit_code_in_note(f"CPT: 99306\n{BODY}\nBilling: 99306-25") == Code("99306", "CPT", ("25",))


def test_two_different_visit_codes_are_never_guessed_between():
    assert visit_code_in_note(f"CPT: 99306\n{BODY}\nCPT: 99309") is None
    assert visit_code_in_note(f"{BODY}\nCPT: 99309, 99310") is None
    assert visit_code_in_note(f"{BODY}\nCPT: 99304-99306") is None
    assert visit_code_in_note(f"Seen on 1 October, 99306 that day.\n{BODY}\nCPT: 99309") is None


def test_a_note_without_a_stated_visit_code_gives_none():
    assert visit_code_in_note(BODY) is None
    assert visit_code_in_note("") is None
    assert visit_code_in_note(f"Seen on 1 October, 99306 that day.\n{BODY}") is None
    assert visit_code_in_note(f"{BODY}\nCPT: 99497, 1036F") is None


def test_dates_phone_numbers_record_numbers_and_addresses_are_not_visit_codes():
    noise = "\n".join(
        (
            "MRN: 99306",
            "Patient ID: 99213",
            "Phone: 509-993-0612",
            "Date of birth: 09/30/1945",
            "Account 993061234",
            "Spokane, WA 99204-1234",
            "Spokane, WA 99205",
            "Zip code: 99212",
            "Date of service: 2026-11-05",
        )
    )
    assert written_visit_codes(f"{noise}\n{BODY}") == ()
    assert visit_code_in_note(f"{noise}\n{BODY}\nCPT: 99309") == Code("99309", "CPT")


def test_an_unlabelled_number_closing_a_line_that_is_not_a_signature_is_not_a_visit_code():
    assert visit_code_in_note(f"{BODY}\nNorthside Clinic, Spokane 99205") is None
    assert visit_code_in_note(f"{BODY}\nEncounter: 99214") is None
    assert visit_code_in_note(f"{BODY}\nElectronically signed: 99309") == Code("99309", "CPT")
    assert visit_code_in_note(f"{BODY}\nSigned by Jane Roe 99309") is None
    assert visit_code_in_note(f"{BODY}\nJane Roe, NP 99308") == Code("99308", "CPT")


def test_only_visit_modifiers_written_with_the_code_are_kept():
    assert visit_code_in_note(f"{BODY}\nBilling: 99306-25-59") == Code("99306", "CPT", ("25",))
    assert visit_code_in_note(f"{BODY}\nCPT: 99306-AI") == Code("99306", "CPT", ("AI",))
    assert visit_code_in_note(f"CPT: 99306-25\n{BODY}\nCPT: 99306-AI") == Code("99306", "CPT")


def test_stated_codes_carry_their_quote_from_the_label():
    found = stated_visit_codes(f"{BODY}\nLevel of service: CPT 99310, high complexity.")
    assert [(item.code, item.quote) for item in found] == [("99310", "Level of service: CPT 99310")]
