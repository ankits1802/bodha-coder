from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.adapters.sftp import LinkRefused, RemoteFile, SftpTarget

FAKE_HOST_KEY = "SHA256:" + "Q" * 43


@dataclass
class FakeFileLink:
    fingerprint: str = FAKE_HOST_KEY
    refusal: str | None = None
    uploads: list[tuple[str, str, bytes]] = field(default_factory=list)
    inbound: dict[str, bytes] = field(default_factory=dict)
    checked: list[tuple[str, ...]] = field(default_factory=list)
    targets: list[SftpTarget] = field(default_factory=list)
    downloads: list[str] = field(default_factory=list)

    async def host_key(self, host: str, port: int) -> str:
        self._refuse()
        return self.fingerprint

    async def check(self, target: SftpTarget, folders: Sequence[str]) -> None:
        self.targets.append(target)
        self._refuse()
        self.checked.append(tuple(folders))

    async def upload(self, target: SftpTarget, folder: str, name: str, data: bytes) -> None:
        self.targets.append(target)
        self._refuse()
        self.uploads.append((folder, name, data))

    @asynccontextmanager
    async def inbox(self, target: SftpTarget, folder: str) -> AsyncIterator[FakeFileLink]:
        self._refuse()
        yield self

    async def listing(self) -> list[RemoteFile]:
        return [RemoteFile(name, len(data), datetime.now(UTC)) for name, data in self.inbound.items()]

    async def read(self, name: str, *, limit: int) -> bytes | None:
        self.downloads.append(name)
        data = self.inbound[name]
        return data if len(data) <= limit else None

    def _refuse(self) -> None:
        if self.refusal is not None:
            raise LinkRefused(self.refusal)
