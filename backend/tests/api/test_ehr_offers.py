from __future__ import annotations

from datetime import datetime, timedelta
from urllib.parse import parse_qs

from tests.api.ehr_helpers import (
    API,
    NOTE_PDF,
    NOW,
    connected,
    documents,
    one_note,
    pull_again,
    runs,
    settings_body,
    visit,
)
from tests.api.intake_helpers import turn_on
from tests.ehr_fakes import FakeEhr, attachment, document

SECOND_NPI = "1245319599"


def _outcomes(rows: list[dict]) -> list[tuple[str, str | None]]:
    return [(row["outcome"], row["reason"]) for row in sorted(rows, key=lambda row: row["fetched_at"])]


async def _add_provider(harness, practice, npi: str) -> None:
    saved = await harness.client.post(
        "/api/providers",
        headers=practice.admin,
        json={
            "name": "Dana Okafor",
            "credential": "MD",
            "npi": npi,
            "place_code": "11",
            "email": "dana@lakeside.example.com",
            "active": True,
        },
    )
    assert saved.status_code == 200, saved.text


async def test_a_note_refused_for_want_of_its_provider_is_taken_once_the_provider_is_added(harness, ehr):
    practice = await connected(harness)
    visit(ehr, npi=SECOND_NPI)
    ehr.binaries["Binary/b1"] = (NOTE_PDF, "application/pdf")
    ehr.documents.append(document("d1"))
    assert await pull_again(harness, practice, NOW) == 0

    asked = len(ehr.requests)
    assert await pull_again(harness, practice, NOW + timedelta(minutes=20)) == 0
    assert not any("DocumentReference/d1" in request.url.path for request in ehr.requests[asked:])

    await _add_provider(harness, practice, SECOND_NPI)
    ehr.resources["DocumentReference/d1"] = ehr.documents[0]
    assert await pull_again(harness, practice, NOW + timedelta(minutes=40)) == 1

    assert _outcomes(await documents(harness, practice)) == [("refused", "no_provider"), ("accepted", None)]


async def test_a_document_still_refused_is_not_offered_again_until_the_setup_changes_once_more(harness, ehr):
    practice = await connected(harness)
    visit(ehr)
    ehr.documents.append(document("d1", content=[attachment("Binary/b1")]))
    ehr.resources["DocumentReference/d1"] = ehr.documents[0]
    assert await pull_again(harness, practice, NOW) == 0

    saved = await harness.client.put(API, headers=practice.admin, json=settings_body())
    assert saved.status_code == 200, saved.text
    for later in (20, 40):
        assert await pull_again(harness, practice, NOW + timedelta(minutes=later)) == 0
    unavailable = ("refused", "attachment_unavailable")
    assert _outcomes(await documents(harness, practice)) == [unavailable, unavailable]

    ehr.binaries["Binary/b1"] = (NOTE_PDF, "application/pdf")
    assert (await turn_on(harness, practice)).status_code == 200
    assert await pull_again(harness, practice, NOW + timedelta(minutes=60)) == 1


async def test_a_note_refused_for_what_it_is_stays_refused_when_the_setup_changes(harness, ehr):
    practice = await connected(harness)
    one_note(ehr, doc_status="preliminary")
    ehr.resources["DocumentReference/d1"] = ehr.documents[0]
    assert await pull_again(harness, practice, NOW) == 0

    await _add_provider(harness, practice, SECOND_NPI)
    assert await pull_again(harness, practice, NOW + timedelta(minutes=20)) == 0

    assert _outcomes(await documents(harness, practice)) == [("refused", "not_final")]


class CrowdedEhr(FakeEhr):
    def _search(self, request):
        query = parse_qs(request.url.query.decode())
        since, until = (datetime.fromisoformat(value[2:]) for value in query["_lastUpdated"])
        everything = self.documents
        self.documents = [
            item for item in everything if since <= datetime.fromisoformat(item["meta"]["lastUpdated"]) < until
        ]
        try:
            return super()._search(request)
        finally:
            self.documents = everything


async def test_a_period_with_more_pages_than_a_window_reads_is_read_in_narrower_windows(harness, ehr):
    practice = await connected(harness)
    ehr.__class__ = CrowdedEhr
    ehr.page_size, ehr.honours_type = 1, False
    first = NOW - timedelta(days=2)
    for number in range(40):
        moved = document(f"d{number}", code="11488-4")
        moved["meta"]["lastUpdated"] = (first + timedelta(minutes=30 * number)).isoformat()
        ehr.documents.append(moved)

    assert await pull_again(harness, practice, NOW) == 0

    [run] = await runs(harness, practice)
    assert (run["outcome"], run["skipped"], run["pages"] < 200) == ("succeeded", 40, True)
