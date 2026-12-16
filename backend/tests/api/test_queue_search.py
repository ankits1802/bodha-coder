from tests.builders import reviewed_note

ROWS = "/api/notes/search"
FOLDERS = "/api/notes/folders/search"
BATCHES = "/api/notes/batches/search"


async def _post(harness, headers, path: str, body: dict) -> dict | list:
    found = await harness.client.post(path, headers=headers, json=body)
    assert found.status_code == 200, found.text
    return found.json()


async def test_the_queue_finds_a_patient_from_text_in_the_body_of_a_post(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    wanted = {"search": "marisol", "sort": "due"}

    rows = await _post(harness, practice.admin, ROWS, {**wanted, "folder": "2026-11", "offset": 0})
    folders = await _post(harness, practice.admin, FOLDERS, {**wanted, "by": "month"})
    batches = await _post(harness, practice.admin, BATCHES, wanted)
    elsewhere = await _post(harness, practice.admin, ROWS, {"search": "okafor"})

    assert [row["id"] for row in rows["items"]] == [note_id]
    assert [(folder["id"], folder["total"]) for folder in folders["folders"]] == [("2026-11", 1)]
    assert [batch["total"] for batch in batches] == [1]
    assert (elsewhere["items"], elsewhere["total"]) == ([], 0)


async def test_the_queue_refuses_search_text_in_the_address(harness, icd_catalog):
    practice, _ = await reviewed_note(harness, icd_catalog)

    refused = {
        path: (await harness.client.get(path, headers=practice.admin, params={"search": "marisol"})).status_code
        for path in ("/api/notes", "/api/notes/folders", "/api/notes/batches")
    }

    assert refused == dict.fromkeys(refused, 422)
    assert (await harness.client.get("/api/notes", headers=practice.admin)).status_code == 200


async def test_a_queue_search_follows_the_assignee_and_project_rules_of_the_queue(harness, icd_catalog):
    practice, _ = await reviewed_note(harness, icd_catalog)

    for assigned in ("me", "none"):
        listed = await harness.client.get("/api/notes", headers=practice.admin, params={"assigned": assigned})
        searched = await _post(harness, practice.admin, ROWS, {"search": "marisol", "assigned": assigned})
        assert [row["id"] for row in searched["items"]] == [row["id"] for row in listed.json()["items"]], assigned
    unknown = await harness.client.post(ROWS, headers=practice.admin, json={"search": "marisol", "project_id": "none"})

    assert unknown.status_code == 404
