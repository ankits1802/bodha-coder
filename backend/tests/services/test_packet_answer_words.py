from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from app.adapters.pdf_writer import PdfHeading
from app.services.defense_record_layout import PacketAttestation, PacketRecords, record_blocks

ZONE = ZoneInfo("America/Chicago")


def _records(answer: str) -> PacketRecords:
    statement = PacketAttestation(
        at=datetime(2026, 12, 1, 15, 0, tzinfo=UTC),
        provider="Elena Varga, MD",
        purpose="level_change",
        answer=answer,
        wording="The answer is mine.",
        shown="Visit of 25 Nov 2026",
        comment=None,
        ip=None,
    )
    return PacketRecords(
        texts=(),
        not_followed=(),
        earlier=(),
        compliance=(),
        snapshots=(),
        exports=(),
        attestations=(statement,),
        comments=(),
        flag_reason=None,
    )


@pytest.mark.parametrize(
    ("answer", "heading"),
    [
        ("accept", "Visit level change · Accepted the lower level"),
        ("addendum", "Visit level change · Added an addendum"),
        ("approve", "Visit level change · Approved the higher level"),
        ("keep", "Visit level change · Kept the billed level"),
        ("confirm", "Visit level change · Confirmed"),
        ("disagree", "Visit level change · Disagreed"),
    ],
)
def test_each_provider_answer_on_a_visit_level_reads_as_words(answer, heading):
    headings = [block.text for block in record_blocks(_records(answer), ZONE) if isinstance(block, PdfHeading)]

    assert heading in headings
