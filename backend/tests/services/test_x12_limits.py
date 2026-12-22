from __future__ import annotations

import threading

import pytest

from app.services import x12
from app.services.remittance_835 import parse_835
from app.services.x12 import X12Invalid, first_transaction_code, read_segments, read_x12
from tests.api.remittance_helpers import ISA, era


def test_a_file_with_more_segments_than_the_limit_is_refused_and_one_at_the_limit_is_read(monkeypatch):
    monkeypatch.setattr(x12, "MAX_SEGMENTS", 33)
    assert len(parse_835(era())[0].claims) == 4
    monkeypatch.setattr(x12, "MAX_SEGMENTS", 32)
    with pytest.raises(X12Invalid, match="more than 32 segments"):
        parse_835(era())


def test_a_segment_with_more_elements_than_any_standard_one_is_refused():
    assert len(read_segments(f"{ISA}AB{'*' * 100}~")[1].elements) == 100
    with pytest.raises(X12Invalid, match="segment 2 has more than 100 elements"):
        read_segments(f"{ISA}AB{'*' * 101}~")


def test_a_file_without_its_closing_segment_is_refused_before_its_segments_are_read(monkeypatch):
    def never(*args: object) -> None:
        raise AssertionError("the segments must not be read")

    monkeypatch.setattr(x12, "_segments", never)
    with pytest.raises(X12Invalid, match="end with IEA"):
        parse_835(era().split(b"IEA")[0])


def test_the_kind_of_file_is_known_from_its_first_transaction():
    assert first_transaction_code(era().decode()) == "835"


async def test_files_are_read_away_from_the_request_one_at_a_time():
    names = {await read_x12(lambda data: threading.current_thread().name, b"") for _ in range(3)}
    assert len(names) == 1
    assert threading.current_thread().name not in names
