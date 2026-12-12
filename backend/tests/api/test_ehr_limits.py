from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.models import EhrPullRun
from app.services.ehr_views import run_view
from tests.api.ehr_helpers import API, NOW, connected, poll, visit
from tests.ehr_fakes import attachment, document

FIFTY_TWO_MB = 52 * 1024 * 1024


def _run(outcome: str, *, pages: int, accepted: int, duplicates: int = 0, refused: int = 0) -> EhrPullRun:
    return EhrPullRun(
        id="run-1",
        practice_id="practice-1",
        connection_id="connection-1",
        created_at=NOW,
        finished_at=NOW,
        outcome=outcome,
        pages=pages,
        accepted=accepted,
        duplicates=duplicates,
        refused=refused,
        skipped=0,
    )


@pytest.mark.parametrize(
    ("run", "stop"),
    [
        (_run("partial", pages=40, accepted=150, duplicates=30, refused=20), ("documents", 200)),
        (_run("partial", pages=200, accepted=120), ("pages", 200)),
        (_run("partial", pages=12, accepted=40), ("time", 600)),
        (_run("succeeded", pages=200, accepted=200), (None, None)),
    ],
)
def test_a_pull_that_continues_next_time_says_which_limit_stopped_it(run, stop):
    view = run_view(run, NOW)
    assert (view["stopped_by"], view["stop_limit"]) == stop


async def test_an_attachment_over_the_size_limit_keeps_the_size_it_offered(harness, ehr, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 40)
    practice = await connected(harness)
    visit(ehr)
    ehr.documents += [
        document("d-big", content=[attachment("Binary/b1", size=FIFTY_TWO_MB)]),
        document("d-huge", content=[attachment("Binary/b2", size=10**10)]),
    ]

    await poll(harness)

    page = (await harness.client.get(f"{API}/documents", headers=practice.admin)).json()
    rows = {row["document_id"]: (row["reason"], row["file_bytes"]) for row in page["items"]}
    assert rows == {"d-big": ("too_large", 54_525_952), "d-huge": ("too_large", None)}
    assert page["max_file_mb"] == 40
