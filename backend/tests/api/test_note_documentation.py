from tests.api.review_helpers import note_detail
from tests.builders import practice_with_provider, read_next_note, upload_note
from tests.fakes import NOTE_TEXT

EXAM = "Physical exam: General: alert. Cardiovascular: BP 130/80, HR 72"


async def test_note_detail_measures_the_exam_of_the_text_bodha_read_and_nothing_before_it(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    assert (await upload_note(harness, practice, body=f"{NOTE_TEXT}\n{EXAM}", billed="99214")).status_code == 200
    note_id = (await harness.client.get("/api/notes", headers=practice.admin)).json()["items"][0]["id"]

    unread = await note_detail(harness, practice, note_id)
    await read_next_note(harness, icd_catalog)
    read = await note_detail(harness, practice, note_id)

    assert unread["documentation"] is None
    assert read["documentation"] == {
        "ros": None,
        "exam": {
            "systems": ["constitutional", "cardiovascular"],
            "count": 2,
            "vitals_only": ["cardiovascular"],
            "minimal": True,
        },
    }


async def test_note_detail_says_a_ros_that_names_no_system_is_minimal(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    assert (
        await upload_note(harness, practice, body=f"{NOTE_TEXT}\nROS: negative.", billed="99214")
    ).status_code == 200
    await read_next_note(harness, icd_catalog)
    note_id = (await harness.client.get("/api/notes", headers=practice.admin)).json()["items"][0]["id"]

    detail = await note_detail(harness, practice, note_id)

    assert detail["documentation"] == {"ros": {"systems": [], "count": 0, "minimal": True}, "exam": None}
