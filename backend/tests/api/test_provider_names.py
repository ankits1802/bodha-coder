from tests.builders import practice_with_provider

PROVIDER = {"name": "Amara Okafor", "credential": "DO", "email": "okafor@clinic.example.com"}
NAMED = {**PROVIDER, "last_name": "Okafor", "first_name": "Amara", "name_suffix": "Jr"}
CSV_HEADER = "name,credential,email,last_name,first_name,name_suffix\n"


async def _names_of(harness, practice, name: str) -> tuple:
    providers = (await harness.client.get("/api/providers", headers=practice.admin)).json()
    row = next(provider for provider in providers if provider["name"] == name)
    return row["last_name"], row["first_name"], row["name_suffix"]


async def test_name_parts_are_stored_kept_when_left_out_and_cleared_when_empty(harness):
    practice = await practice_with_provider(harness)

    added = await harness.client.post("/api/providers", headers=practice.admin, json=NAMED)
    assert added.status_code == 200, added.text
    assert await _names_of(harness, practice, "Amara Okafor") == ("Okafor", "Amara", "Jr")
    assert await _names_of(harness, practice, "Elena Varga") == (None, None, None)

    path = f"/api/providers/{added.json()['id']}"
    assert (await harness.client.put(path, headers=practice.admin, json=PROVIDER)).status_code == 204
    assert await _names_of(harness, practice, "Amara Okafor") == ("Okafor", "Amara", "Jr")

    changed = {**PROVIDER, "first_name": " Amara Ngozi ", "name_suffix": ""}
    assert (await harness.client.put(path, headers=practice.admin, json=changed)).status_code == 204
    assert await _names_of(harness, practice, "Amara Okafor") == ("Okafor", "Amara Ngozi", None)


async def test_name_parts_longer_than_a_claim_allows_are_refused(harness):
    practice = await practice_with_provider(harness)

    refused = await harness.client.post(
        "/api/providers", headers=practice.admin, json={**PROVIDER, "last_name": "O" * 61}
    )

    assert refused.status_code == 422
    assert refused.json()["message"].startswith("last_name:")


async def test_imported_providers_carry_their_name_parts(harness):
    practice = await practice_with_provider(harness)
    rows = "Amara Okafor,DO,okafor@clinic.example.com,Okafor,Amara,Jr\n"

    imported = await harness.client.post(
        "/api/providers/import", headers=practice.admin, json={"csv": CSV_HEADER + rows}
    )

    assert imported.json() == {"imported": 1}
    assert await _names_of(harness, practice, "Amara Okafor") == ("Okafor", "Amara", "Jr")
    long_suffix = CSV_HEADER + "Liam Brandt,MD,brandt@clinic.example.com,Brandt,Liam,Seventeenth\n"
    refused = await harness.client.post("/api/providers/import", headers=practice.admin, json={"csv": long_suffix})
    assert (refused.status_code, refused.json()["message"]) == (422, "row 2: a suffix can be at most 10 characters")
