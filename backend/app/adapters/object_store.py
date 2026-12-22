from __future__ import annotations

import asyncio
from collections.abc import AsyncIterable, AsyncIterator, Iterator
from contextlib import contextmanager, suppress
from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings
from app.core.errors import Unavailable

DOCUMENT_SUFFIX = ".pdf"
WORD_SUFFIX = ".docx"


class ObjectStore(Protocol):
    async def put(self, key: str, data: bytes, *, content_type: str) -> None: ...

    async def put_stream(self, key: str, chunks: AsyncIterable[bytes], *, content_type: str) -> None: ...

    async def get(self, key: str) -> bytes: ...

    async def signed_url(self, key: str, *, seconds: int) -> str: ...

    async def delete(self, keys: list[str]) -> None: ...

    async def delete_prefix(self, prefix: str) -> int: ...

    async def exists(self, key: str) -> bool: ...


def practice_prefix(practice_id: str) -> str:
    if not practice_id or "/" in practice_id:
        raise ValueError(f"not a practice id: {practice_id!r}")
    return f"practices/{practice_id}/"


def note_prefix(practice_id: str, note_id: str) -> str:
    if not note_id or "/" in note_id:
        raise ValueError(f"not a note id: {note_id!r}")
    return f"{practice_prefix(practice_id)}notes/{note_id}/"


def note_document_key(practice_id: str, note_id: str) -> str:
    return f"practices/{practice_id}/notes/{note_id}/document.pdf"


def note_document_revision_key(practice_id: str, note_id: str, revision: int) -> str:
    return f"practices/{practice_id}/notes/{note_id}/document-r{revision}.pdf"


def source_file_key(practice_id: str, source_id: str) -> str:
    return f"{practice_prefix(practice_id)}sources/{_object_id(source_id)}/original.pdf"


def source_note_key(practice_id: str, source_id: str, revision: int, position: int) -> str:
    return f"{practice_prefix(practice_id)}sources/{_object_id(source_id)}/r{revision}/note-{position}.pdf"


def word_original_key(document_key: str) -> str:
    if not document_key.endswith(DOCUMENT_SUFFIX):
        raise ValueError(f"not a note document key: {document_key!r}")
    return f"{document_key.removesuffix(DOCUMENT_SUFFIX)}{WORD_SUFFIX}"


def analysis_response_key(practice_id: str, note_id: str, revision: int) -> str:
    return f"practices/{practice_id}/notes/{note_id}/analyses/{revision}.json"


def analysis_prompt_key(practice_id: str, note_id: str, revision: int) -> str:
    return f"practices/{practice_id}/notes/{note_id}/analyses/{revision}.prompt.json"


def note_words_key(practice_id: str, note_id: str, run_id: str) -> str:
    return f"{note_prefix(practice_id, note_id)}words/{_object_id(run_id)}.json"


def access_log_archive_key(practice_id: str) -> str:
    if not practice_id or "/" in practice_id:
        raise ValueError(f"not a practice id: {practice_id!r}")
    return f"archives/practices/{practice_id}/access-log.csv"


def evaluation_response_key(practice_id: str, run_id: str, case_id: str, attempt: int) -> str:
    return f"practices/{practice_id}/evaluations/{run_id}/{case_id}-{attempt}.json"


def claim_export_key(practice_id: str, export_id: str, suffix: str) -> str:
    return f"{practice_prefix(practice_id)}exports/{export_id}.{suffix}"


def claim_file_key(practice_id: str, submission_id: str) -> str:
    return f"{practice_prefix(practice_id)}claim-files/{_object_id(submission_id)}.x12"


def claim_ack_key(practice_id: str, file_id: str) -> str:
    return f"{practice_prefix(practice_id)}claim-acks/{_object_id(file_id)}.x12"


def _object_id(value: str) -> str:
    if not value or "/" in value:
        raise ValueError(f"not an object id: {value!r}")
    return value


def audit_package_key(practice_id: str, note_id: str, package_id: str) -> str:
    return f"{note_prefix(practice_id, note_id)}audit-packages/{package_id}.zip"


def person_prefix(user_id: str) -> str:
    if not user_id or "/" in user_id:
        raise ValueError(f"not a user id: {user_id!r}")
    return f"people/{user_id}/"


def person_signature_key(user_id: str, signature_id: str) -> str:
    return f"{person_prefix(user_id)}signatures/{signature_id}.png"


def provider_signature_key(practice_id: str, signature_id: str) -> str:
    return f"{practice_prefix(practice_id)}signatures/{signature_id}.png"


DELETE_BATCH = 1000
PART_BYTES = 8 * 1024 * 1024
PART_SUM_PREFIX = "Checksum"
PART_SUM = "CRC32"
MISSING_OBJECT_CODES = ("404", "NoSuchKey", "NotFound")
MISSING_OR_REFUSED = frozenset({403, 404})
STORE_UNANSWERED = "the document store did not answer"
NOT_DELETED = "the document store did not delete {count} files"
NOT_CACHED = "no-store, private"


class StoreUnavailable(Unavailable):
    pass


@contextmanager
def store_errors() -> Iterator[None]:
    try:
        yield
    except ClientError as error:
        if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") in MISSING_OR_REFUSED:
            raise
        raise StoreUnavailable(STORE_UNANSWERED) from error
    except BotoCoreError as error:
        raise StoreUnavailable(STORE_UNANSWERED) from error


async def parts_of(chunks: AsyncIterable[bytes], size: int) -> AsyncIterator[bytes]:
    held = bytearray()
    async for chunk in chunks:
        held += chunk
        while len(held) >= size:
            yield bytes(held[:size])
            del held[:size]
    if held:
        yield bytes(held)


class S3ObjectStore:
    def __init__(self, settings: Settings, *, client: Any = None, bucket: str | None = None) -> None:
        self._bucket = bucket or settings.s3_bucket
        self._encryption = settings.s3_server_side_encryption
        self._client: Any = client or boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key,
            config=Config(signature_version="s3v4", retries={"max_attempts": 5, "mode": "standard"}),
        )

    async def put(self, key: str, data: bytes, *, content_type: str) -> None:
        with store_errors():
            await asyncio.to_thread(
                self._client.put_object,
                Bucket=self._bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                **self._encrypted(),
            )

    async def put_stream(self, key: str, chunks: AsyncIterable[bytes], *, content_type: str) -> None:
        place = {"Bucket": self._bucket, "Key": key}
        with store_errors():
            started = await asyncio.to_thread(
                self._client.create_multipart_upload,
                **place,
                ContentType=content_type,
                ChecksumAlgorithm=PART_SUM,
                **self._encrypted(),
            )
            upload = {**place, "UploadId": started["UploadId"]}
            try:
                parts = await self._sent_parts(upload, chunks)
                await asyncio.to_thread(
                    self._client.complete_multipart_upload, **upload, MultipartUpload={"Parts": parts}
                )
            except BaseException:
                with suppress(ClientError, BotoCoreError):
                    await asyncio.to_thread(self._client.abort_multipart_upload, **upload)
                raise

    async def _sent_parts(self, upload: dict[str, str], chunks: AsyncIterable[bytes]) -> list[dict[str, Any]]:
        parts: list[dict[str, Any]] = []
        async for body in parts_of(chunks, PART_BYTES):
            number = len(parts) + 1
            sent = await asyncio.to_thread(
                self._client.upload_part, **upload, PartNumber=number, Body=body, ChecksumAlgorithm=PART_SUM
            )
            sums = {name: value for name, value in sent.items() if name.startswith(PART_SUM_PREFIX) and value}
            parts.append({"PartNumber": number, "ETag": sent["ETag"], **sums})
        return parts

    def _encrypted(self) -> dict[str, str]:
        return {"ServerSideEncryption": self._encryption} if self._encryption else {}

    async def get(self, key: str) -> bytes:
        with store_errors():
            response = await asyncio.to_thread(self._client.get_object, Bucket=self._bucket, Key=key)
            return await asyncio.to_thread(response["Body"].read)

    async def signed_url(self, key: str, *, seconds: int) -> str:
        return await asyncio.to_thread(
            self._client.generate_presigned_url,
            "get_object",
            Params={
                "Bucket": self._bucket,
                "Key": key,
                "ResponseContentDisposition": "inline",
                "ResponseCacheControl": NOT_CACHED,
            },
            ExpiresIn=seconds,
        )

    async def exists(self, key: str) -> bool:
        try:
            await asyncio.to_thread(self._client.head_object, Bucket=self._bucket, Key=key)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in MISSING_OBJECT_CODES:
                return False
            raise StoreUnavailable(STORE_UNANSWERED) from error
        except BotoCoreError as error:
            raise StoreUnavailable(STORE_UNANSWERED) from error
        return True

    async def check_bucket(self) -> None:
        await asyncio.to_thread(self._client.head_bucket, Bucket=self._bucket)

    async def delete(self, keys: list[str]) -> None:
        for start in range(0, len(keys), DELETE_BATCH):
            objects = [{"Key": key} for key in keys[start : start + DELETE_BATCH]]
            with store_errors():
                answer = await asyncio.to_thread(
                    self._client.delete_objects, Bucket=self._bucket, Delete={"Objects": objects, "Quiet": True}
                )
            if refused := answer.get("Errors"):
                raise StoreUnavailable(NOT_DELETED.format(count=len(refused)))

    async def delete_prefix(self, prefix: str) -> int:
        if not prefix.endswith("/") or prefix == "/":
            raise ValueError(f"refusing to delete under {prefix!r}: a prefix must name a folder")
        keys = await asyncio.to_thread(self._keys_under, prefix)
        await self.delete(keys)
        return len(keys)

    def _keys_under(self, prefix: str) -> list[str]:
        pages = self._client.get_paginator("list_objects_v2").paginate(Bucket=self._bucket, Prefix=prefix)
        return [item["Key"] for page in pages for item in page.get("Contents", [])]
