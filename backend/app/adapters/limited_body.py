from __future__ import annotations

import zlib

import httpx

__all__ = ["PLAIN_BODY", "BodyTooLarge", "UnknownEncoding", "limited_body"]

PLAIN_BODY = {"Accept-Encoding": "identity"}
IDENTITY = "identity"
GZIP = "gzip"
GZIP_WINDOW = 16 + zlib.MAX_WBITS


class BodyTooLarge(Exception):
    pass


class UnknownEncoding(Exception):
    pass


async def limited_body(response: httpx.Response, max_bytes: int) -> bytes:
    declared = response.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > max_bytes:
        raise BodyTooLarge
    unpack = _unpacker(response.headers.get("content-encoding", IDENTITY).strip().lower())
    received = 0
    body = bytearray()
    async for chunk in response.aiter_raw():
        received += len(chunk)
        body += unpack.decompress(chunk, max_bytes + 1 - len(body)) if unpack else chunk
        if max(received, len(body)) > max_bytes:
            raise BodyTooLarge
    if unpack and not unpack.eof:
        raise UnknownEncoding
    return bytes(body)


def _unpacker(encoding: str) -> _GzipReader | None:
    if encoding in ("", IDENTITY):
        return None
    if encoding != GZIP:
        raise UnknownEncoding
    return _GzipReader()


class _GzipReader:
    def __init__(self) -> None:
        self._stream = zlib.decompressobj(GZIP_WINDOW)

    @property
    def eof(self) -> bool:
        return self._stream.eof

    def decompress(self, chunk: bytes, most: int) -> bytes:
        try:
            return self._stream.decompress(chunk, most)
        except zlib.error as error:
            raise UnknownEncoding from error
