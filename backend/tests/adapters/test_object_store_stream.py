from __future__ import annotations

from collections.abc import AsyncIterator

import pytest

from app.adapters.object_store import PART_BYTES, S3ObjectStore
from app.core.config import get_settings

KEY = "archives/practices/p-1/access-log.csv"


class MultipartS3:
    def __init__(self, *, fails_at: int | None = None) -> None:
        self.fails_at = fails_at
        self.parts: dict[int, bytes] = {}
        self.finished: list[dict] | None = None
        self.aborted = False

    def create_multipart_upload(self, **params) -> dict:
        self.algorithm = params["ChecksumAlgorithm"]
        return {"UploadId": "upload-1"}

    def upload_part(self, *, PartNumber: int, Body: bytes, **params) -> dict:
        if PartNumber == self.fails_at:
            raise RuntimeError("lost connection")
        self.parts[PartNumber] = Body
        return {"ETag": f"etag-{PartNumber}", "ChecksumCRC32": f"sum-{PartNumber}"}

    def complete_multipart_upload(self, *, MultipartUpload: dict, **params) -> None:
        self.finished = MultipartUpload["Parts"]

    def abort_multipart_upload(self, **params) -> None:
        self.aborted = True


def _store(client: MultipartS3) -> S3ObjectStore:
    return S3ObjectStore(get_settings().model_copy(update={"s3_bucket": "bodha-test"}), client=client)


async def _chunks(count: int, size: int) -> AsyncIterator[bytes]:
    for number in range(count):
        yield bytes([65 + number]) * size


async def test_a_stream_is_stored_in_parts_of_the_allowed_size_and_in_order():
    client, size = MultipartS3(), PART_BYTES // 2 + 1

    await _store(client).put_stream(KEY, _chunks(3, size), content_type="text/csv")

    assert [len(client.parts[number]) for number in (1, 2)] == [PART_BYTES, 3 * size - PART_BYTES]
    assert client.parts[1] + client.parts[2] == b"A" * size + b"B" * size + b"C" * size
    assert client.algorithm == "CRC32"
    assert client.finished == [
        {"PartNumber": 1, "ETag": "etag-1", "ChecksumCRC32": "sum-1"},
        {"PartNumber": 2, "ETag": "etag-2", "ChecksumCRC32": "sum-2"},
    ]


async def test_a_stream_that_breaks_off_leaves_no_file():
    client = MultipartS3(fails_at=2)

    with pytest.raises(RuntimeError):
        await _store(client).put_stream(KEY, _chunks(2, PART_BYTES), content_type="text/csv")

    assert (client.finished, client.aborted) == (None, True)
