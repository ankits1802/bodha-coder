import pytest

from app.ai.file_fields import FileFieldsAnswer
from app.services.several_notes import needs_split, read_whole

FULL = "Follow-up of hypertension, stable on lisinopril. " * 4
SIGNED = "Signed by Elena Varga, MD"


@pytest.mark.parametrize(
    ("notes", "texts", "expected"),
    [
        ("one", [FULL], False),
        ("several", [FULL], True),
        ("unsure", [FULL, FULL], True),
        ("unsure", ["", ""], False),
        ("", [FULL, FULL], False),
    ],
)
def test_a_file_needs_a_split_when_the_reader_cannot_call_it_one_note(notes, texts, expected):
    assert needs_split(FileFieldsAnswer(notes=notes), texts) is expected


def test_a_file_without_an_answer_needs_no_split_when_all_of_it_was_read():
    assert needs_split(None, [FULL, SIGNED]) is False


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        ([FULL, SIGNED], True),
        ([""] * 6, True),
        ([FULL] * 5 + ["", FULL], False),
        (["a" * 15_000, "b" * 15_000], True),
        (["a" * 15_000, "b" * 15_001], False),
    ],
)
def test_a_file_is_read_whole_unless_a_middle_page_or_the_end_of_a_long_text_went_unread(texts, expected):
    assert read_whole(texts) is expected
