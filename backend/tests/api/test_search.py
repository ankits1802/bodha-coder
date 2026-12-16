from tests.api.audit_helpers import project_id, read_audit_note
from tests.builders import DOCUMENTED, invite_member, practice_with_provider, reviewed_note, sign_in


async def _found(harness, headers, text: str) -> list[str]:
    response = await harness.client.post("/api/search", headers=headers, json={"q": text})
    assert response.status_code == 200, response.text
    return [item["id"] for item in response.json()["items"]]


async def test_search_finds_a_note_by_patient_provider_file_and_billed_code(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    for text in ("mariSOL", "varga", "REYES MARISOL - 99215", "99215", "e11.9", "E119", "n18.30"):
        assert await _found(harness, practice.admin, text) == [note_id], text
    for text in ("99213", "%%", "__", "Okafor"):
        assert await _found(harness, practice.admin, text) == [], text


async def test_search_reaches_approved_notes_and_their_final_codes(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    assert await _found(harness, practice.admin, "99214") == []
    await harness.client.put(
        f"/api/notes/{note_id}/decisions",
        headers=practice.admin,
        json={"choices": {"dx:I10": "keep"}, "reasons": {"dx:I10": DOCUMENTED}},
    )
    assert (await harness.client.post(f"/api/notes/{note_id}/approve", headers=practice.admin)).status_code == 200

    response = await harness.client.post("/api/search", headers=practice.admin, json={"q": "99214"})
    assert [(item["id"], item["status"]) for item in response.json()["items"]] == [(note_id, "approved")]


async def test_search_stays_in_the_practice_and_logs_only_the_count(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    assert await _found(harness, hillside.admin, "marisol") == []
    assert await _found(harness, practice.admin, "marisol") == [note_id]

    log = (await harness.client.get("/api/access-log", headers=practice.admin)).json()["items"]
    searched = [entry["detail"] for entry in log if entry["action"] == "searched"]
    assert searched == ["1 result"]


async def test_search_needs_two_characters_and_a_note_reading_role(harness, icd_catalog):
    practice, _ = await reviewed_note(harness, icd_catalog)
    await invite_member(harness, practice, name="Sam Okafor", email="sam@lakeside.example.com", role="viewer")
    viewer = await sign_in(harness.client, "sam@lakeside.example.com")

    short = await harness.client.post("/api/search", headers=practice.admin, json={"q": " m "})
    assert short.status_code == 422
    assert (await harness.client.post("/api/search", headers=viewer, json={"q": "marisol"})).status_code == 403


async def test_search_text_travels_in_the_request_body_and_never_in_the_address(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)

    in_address = await harness.client.get("/api/search", headers=practice.admin, params={"q": "marisol"})

    assert in_address.status_code == 405
    assert await _found(harness, practice.admin, "marisol") == [note_id]


async def test_search_finds_a_bulk_audit_note_only_for_the_roles_that_review_audits(harness, icd_catalog):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    note_id = await read_audit_note(harness, practice, icd_catalog, project, 1)
    for role in ("coder", "compliance", "cdi", "biller"):
        email = f"{role}@lakeside.example.com"
        await invite_member(harness, practice, name=f"Test {role.title()}", email=email, role=role)
    found = {
        role: await _found(harness, await sign_in(harness.client, f"{role}@lakeside.example.com"), "99215")
        for role in ("coder", "compliance", "cdi", "biller")
    }
    found["admin"] = await _found(harness, practice.admin, "99215")

    assert found == {"coder": [note_id], "compliance": [note_id], "cdi": [], "biller": [], "admin": [note_id]}
