from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import io
import ipaddress
import posixpath
import socket
import stat
import threading
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractAsyncContextManager, ExitStack, asynccontextmanager, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache, partial
from itertools import islice
from typing import Protocol

import paramiko

from app.core.errors import Invalid, Unavailable

__all__ = [
    "MAX_LISTED",
    "SESSION_SECONDS",
    "TOO_SLOW",
    "FileLink",
    "Inbox",
    "LinkRefused",
    "ParamikoLink",
    "RemoteFile",
    "SftpTarget",
    "check_private_key",
    "host_key_fingerprint",
]

FINGERPRINT_PREFIX = "SHA256:"
NOT_PUBLIC = "the clearinghouse host must resolve to public internet addresses only"
WRONG_HOST_KEY = "the clearinghouse host key does not match the one saved at setup; check it with the clearinghouse"
UNREADABLE_KEY = "the private key could not be read; paste an unencrypted OpenSSH or PEM private key"
KEY_CLASSES: tuple[type[paramiko.PKey], ...] = (paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.RSAKey)
SESSION_SECONDS = 120
LINK_THREADS = 4
READ_CHUNK = 32768
MAX_LISTED = 20000
TOO_SLOW = "the clearinghouse took too long to answer"
ARRIVED_SHORT = "the claim file arrived incomplete at the clearinghouse"
TOO_MANY = f"the response folder holds more than {MAX_LISTED} files"
CONNECTION_FAILED = "the connection to the clearinghouse failed"
FAILURES: tuple[tuple[type[BaseException], str], ...] = (
    (paramiko.AuthenticationException, "the clearinghouse refused the user name, password or key"),
    (PermissionError, "the clearinghouse refused access to a folder"),
    (FileNotFoundError, "a clearinghouse folder or file does not exist"),
    (TimeoutError, "the clearinghouse did not answer in time"),
)


class LinkRefused(Unavailable):
    pass


@dataclass(frozen=True)
class SftpTarget:
    host: str
    port: int
    username: str
    password: str | None
    private_key: str | None
    host_key_sha256: str


@dataclass(frozen=True)
class RemoteFile:
    name: str
    size: int
    modified: datetime


class Inbox(Protocol):
    async def listing(self) -> list[RemoteFile]: ...

    async def read(self, name: str, *, limit: int) -> bytes | None: ...


class FileLink(Protocol):
    async def host_key(self, host: str, port: int) -> str: ...

    async def check(self, target: SftpTarget, folders: Sequence[str]) -> None: ...

    async def upload(self, target: SftpTarget, folder: str, name: str, data: bytes) -> None: ...

    def inbox(self, target: SftpTarget, folder: str) -> AbstractAsyncContextManager[Inbox]: ...


@dataclass(frozen=True)
class _Session:
    client: paramiko.SFTPClient
    expired: threading.Event


@dataclass(frozen=True)
class _RemoteFolder:
    session: _Session
    folder: str

    async def listing(self) -> list[RemoteFile]:
        return await _in_own_thread(self._run, _list_files, self.folder)

    async def read(self, name: str, *, limit: int) -> bytes | None:
        return await _in_own_thread(self._run, _read_file, posixpath.join(self.folder, name), limit)

    def _run[T](self, action: Callable[..., T], *args: object) -> T:
        with _refused(self.session.expired):
            return action(self.session.client, *args)


@lru_cache
def _link_threads() -> ThreadPoolExecutor:
    return ThreadPoolExecutor(LINK_THREADS, "sftp")


async def _in_own_thread[T](action: Callable[..., T], *args: object) -> T:
    return await asyncio.get_running_loop().run_in_executor(_link_threads(), partial(action, *args))


def host_key_fingerprint(key_bytes: bytes) -> str:
    digest = base64.b64encode(hashlib.sha256(key_bytes).digest()).decode("ascii").rstrip("=")
    return FINGERPRINT_PREFIX + digest


def check_private_key(text: str) -> None:
    _private_key(text)


class ParamikoLink:
    def __init__(self, *, timeout_seconds: int, session_seconds: float = SESSION_SECONDS) -> None:
        self._timeout = timeout_seconds
        self._session_seconds = session_seconds

    async def host_key(self, host: str, port: int) -> str:
        return await _in_own_thread(self._fingerprint, host, port)

    async def check(self, target: SftpTarget, folders: Sequence[str]) -> None:
        await _in_own_thread(self._check, target, tuple(folders))

    async def upload(self, target: SftpTarget, folder: str, name: str, data: bytes) -> None:
        await _in_own_thread(self._upload, target, posixpath.join(folder, name), data)

    @asynccontextmanager
    async def inbox(self, target: SftpTarget, folder: str) -> AsyncIterator[Inbox]:
        stack = ExitStack()
        session = await _in_own_thread(stack.enter_context, self._session(target))
        try:
            yield _RemoteFolder(session, folder)
        finally:
            await _in_own_thread(stack.close)

    def _fingerprint(self, host: str, port: int) -> str:
        expired = threading.Event()
        with _refused(expired), self._transport(host, port, expired) as transport:
            return host_key_fingerprint(transport.get_remote_server_key().asbytes())

    def _check(self, target: SftpTarget, folders: tuple[str, ...]) -> None:
        with self._session(target) as session:
            for folder in folders:
                session.client.listdir(folder)

    def _upload(self, target: SftpTarget, path: str, data: bytes) -> None:
        with self._session(target) as session:
            session.client.putfo(io.BytesIO(data), path, file_size=len(data), confirm=False)
            _refuse_short(session.client, path, len(data))

    @contextmanager
    def _session(self, target: SftpTarget) -> Iterator[_Session]:
        expired = threading.Event()
        with _refused(expired), self._transport(target.host, target.port, expired) as transport:
            seen = host_key_fingerprint(transport.get_remote_server_key().asbytes())
            if not hmac.compare_digest(seen, target.host_key_sha256):
                raise LinkRefused(WRONG_HOST_KEY)
            _authenticate(transport, target)
            client = paramiko.SFTPClient.from_transport(transport)
            if client is None:
                raise LinkRefused("the clearinghouse did not open a file session")
            client.get_channel().settimeout(self._timeout)
            with client:
                yield _Session(client, expired)

    @contextmanager
    def _transport(self, host: str, port: int, expired: threading.Event) -> Iterator[paramiko.Transport]:
        address = _public_address(host, port)
        sock = socket.create_connection(address, timeout=self._timeout)
        transport = paramiko.Transport(sock)
        transport.banner_timeout = transport.handshake_timeout = transport.auth_timeout = self._timeout
        deadline = threading.Timer(self._session_seconds, _expire, (transport, expired))
        deadline.daemon = True
        deadline.start()
        try:
            transport.start_client(timeout=self._timeout)
            yield transport
        finally:
            deadline.cancel()
            transport.close()


def _refuse_short(client: paramiko.SFTPClient, path: str, sent: int) -> None:
    try:
        stored = client.stat(path).st_size
    except (OSError, EOFError, paramiko.SSHException):
        return
    if stored is not None and stored != sent:
        raise LinkRefused(ARRIVED_SHORT)


def _expire(transport: paramiko.Transport, expired: threading.Event) -> None:
    expired.set()
    transport.close()


def _list_files(client: paramiko.SFTPClient, folder: str) -> list[RemoteFile]:
    entries = list(islice(client.listdir_iter(folder), MAX_LISTED + 1))
    if len(entries) > MAX_LISTED:
        raise LinkRefused(TOO_MANY)
    return [
        RemoteFile(entry.filename, entry.st_size or 0, datetime.fromtimestamp(entry.st_mtime or 0, UTC))
        for entry in entries
        if entry.st_mode is not None and stat.S_ISREG(entry.st_mode)
    ]


def _read_file(client: paramiko.SFTPClient, path: str, limit: int) -> bytes | None:
    received = bytearray()
    with client.open(path, "rb") as handle:
        while chunk := handle.read(READ_CHUNK):
            received += chunk
            if len(received) > limit:
                return None
    return bytes(received)


def _authenticate(transport: paramiko.Transport, target: SftpTarget) -> None:
    if target.private_key:
        transport.auth_publickey(target.username, _private_key(target.private_key))
    elif target.password:
        transport.auth_password(target.username, target.password)
    else:
        raise LinkRefused("the clearinghouse connection has no password or key")


def _private_key(text: str) -> paramiko.PKey:
    for key_class in KEY_CLASSES:
        try:
            return key_class.from_private_key(io.StringIO(text.strip() + "\n"))
        except (paramiko.SSHException, ValueError, TypeError, IndexError):
            continue
    raise Invalid(UNREADABLE_KEY)


def _public_address(host: str, port: int) -> tuple[str, int]:
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise LinkRefused("the clearinghouse host name does not resolve") from error
    addresses = [str(entry[4][0]) for entry in found]
    if not addresses or not all(ipaddress.ip_address(item.split("%")[0]).is_global for item in addresses):
        raise Invalid(NOT_PUBLIC)
    return addresses[0], port


@contextmanager
def _refused(expired: threading.Event) -> Iterator[None]:
    try:
        yield
    except (paramiko.SSHException, EOFError, OSError) as error:
        raise LinkRefused(_reason(error, expired)) from error


def _reason(error: BaseException, expired: threading.Event) -> str:
    if expired.is_set():
        return TOO_SLOW
    return next((text for kind, text in FAILURES if isinstance(error, kind)), CONNECTION_FAILED)
