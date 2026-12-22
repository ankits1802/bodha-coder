from __future__ import annotations

import json
import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, BinaryIO

__all__ = ["BrokenFrame", "Frame", "read_frame", "write_frame"]

LENGTH = struct.Struct(">Q")


class BrokenFrame(EOFError):
    pass


@dataclass(frozen=True)
class Frame:
    message: dict[str, Any]
    blobs: tuple[bytes, ...] = ()


def write_frame(stream: BinaryIO, message: Mapping[str, Any], blobs: Sequence[bytes] = ()) -> None:
    head = json.dumps({"message": message, "sizes": [len(blob) for blob in blobs]}).encode("ascii")
    stream.write(LENGTH.pack(len(head)))
    stream.write(head)
    for blob in blobs:
        stream.write(blob)
    stream.flush()


def read_frame(stream: BinaryIO) -> Frame | None:
    start = stream.read(LENGTH.size)
    if not start:
        return None
    if len(start) < LENGTH.size:
        raise BrokenFrame("a frame ended before its length")
    head = json.loads(_exactly(stream, LENGTH.unpack(start)[0]))
    return Frame(head["message"], tuple(_exactly(stream, size) for size in head["sizes"]))


def _exactly(stream: BinaryIO, size: int) -> bytes:
    data = stream.read(size)
    if len(data) < size:
        raise BrokenFrame(f"a frame ended after {len(data)} of {size} bytes")
    return data
