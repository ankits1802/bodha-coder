import io
import stat
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, rsa

from app.adapters import sftp
from app.adapters.sftp import (
    MAX_LISTED,
    TOO_SLOW,
    LinkRefused,
    ParamikoLink,
    RemoteFile,
    SftpTarget,
    check_private_key,
    host_key_fingerprint,
)
from app.core.errors import Invalid

ABC_SHA256_BASE64 = "ungWv48Bz+pBQUDeXa4iI7ADYaOWF3qctBD/YfIAFa0"
TARGET = SftpTarget("sftp.clearinghouse.example.com", 22, "user", "pw", None, f"SHA256:{ABC_SHA256_BASE64}")
ENDLESS, STALLED = "endless", "stalled"


def test_the_fingerprint_is_openssh_style_unpadded_base64_of_sha256():
    assert host_key_fingerprint(b"abc") == f"SHA256:{ABC_SHA256_BASE64}"


def test_openssh_and_pem_private_keys_are_read_and_anything_else_is_refused():
    modern = ed25519.Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH, serialization.NoEncryption()
    )
    legacy = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()
    )
    check_private_key(modern.decode())
    check_private_key(legacy.decode())
    with pytest.raises(Invalid):
        check_private_key("-----BEGIN OPENSSH PRIVATE KEY-----\nnot a key\n-----END OPENSSH PRIVATE KEY-----")


@pytest.mark.parametrize("host", ["127.0.0.1", "10.1.2.3", "192.168.0.10", "169.254.169.254", "::1", "100.64.0.1"])
async def test_private_and_internal_addresses_are_never_dialled(host):
    link = ParamikoLink(timeout_seconds=5)
    with pytest.raises(Invalid, match="public internet addresses only"):
        await link.host_key(host, 22)
    target = SftpTarget(host, 22, "user", "pw", None, f"SHA256:{ABC_SHA256_BASE64}")
    with pytest.raises(Invalid):
        await link.upload(target, "/outbound", "claims.txt", b"ISA")


def test_a_link_refusal_is_a_service_unavailable_error():
    assert LinkRefused("the clearinghouse did not answer in time").status_code == 503


class _Transport:
    def __init__(self, sock: object) -> None:
        self.closed = threading.Event()

    def start_client(self, timeout: float) -> None:
        return None

    def get_remote_server_key(self) -> SimpleNamespace:
        return SimpleNamespace(asbytes=lambda: b"abc")

    def auth_password(self, username: str, password: str) -> None:
        return None

    def close(self) -> None:
        self.closed.set()


class _Handle:
    def __init__(self, content: bytes | str, closed: threading.Event) -> None:
        self.content, self.closed = content, closed

    def __enter__(self) -> "_Handle":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def read(self, size: int) -> bytes:
        if self.content == STALLED:
            self.closed.wait(5)
            raise EOFError
        if self.content == ENDLESS:
            return b"x" * size
        chunk, self.content = self.content[:size], self.content[size:]
        return chunk


class _Client:
    def __init__(self, transport: _Transport, server: dict) -> None:
        self.transport, self.server = transport, server

    def get_channel(self) -> SimpleNamespace:
        return SimpleNamespace(settimeout=lambda seconds: None)

    def __enter__(self) -> "_Client":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def open(self, path: str, mode: str) -> _Handle:
        return _Handle(self.server["files"][path], self.transport.closed)

    def putfo(self, source: io.BytesIO, path: str, *, file_size: int, confirm: bool) -> None:
        self.server["files"][path] = source.read()

    def stat(self, path: str) -> SimpleNamespace:
        size = self.server["stored_size"]
        if size is None:
            raise FileNotFoundError(path)
        return SimpleNamespace(st_size=size)

    def listdir_iter(self, folder: str) -> Iterator[SimpleNamespace]:
        for name in self.server["names"]:
            yield SimpleNamespace(filename=name, st_size=7, st_mtime=0, st_mode=stat.S_IFREG)


@pytest.fixture
def server(monkeypatch) -> dict:
    built: dict = {"files": {}, "names": []}

    def transport(sock: object) -> _Transport:
        built["transport"] = _Transport(sock)
        return built["transport"]

    monkeypatch.setattr(sftp, "_public_address", lambda host, port: ("203.0.113.10", port))
    monkeypatch.setattr(sftp.socket, "create_connection", lambda address, timeout: object())
    monkeypatch.setattr(sftp.paramiko, "Transport", transport)
    monkeypatch.setattr(sftp.paramiko.SFTPClient, "from_transport", lambda opened: _Client(opened, built))
    return built


async def test_a_file_read_past_the_limit_is_left_out_whatever_size_the_server_reported(server):
    server.update(files={"/inbound/report.txt": ENDLESS, "/inbound/999.txt": b"ISA*00*"}, names=["999.txt"])

    async with ParamikoLink(timeout_seconds=5).inbox(TARGET, "/inbound") as inbox:
        assert await inbox.listing() == [RemoteFile("999.txt", 7, datetime(1970, 1, 1, tzinfo=UTC))]
        assert await inbox.read("report.txt", limit=10) is None
        assert await inbox.read("999.txt", limit=10) == b"ISA*00*"

    assert server["transport"].closed.is_set()


async def test_the_clearinghouse_is_reached_from_threads_of_its_own(server, monkeypatch):
    used: list[str] = []
    listed = sftp._list_files

    def watched(client, folder):
        used.append(threading.current_thread().name)
        return listed(client, folder)

    monkeypatch.setattr(sftp, "_list_files", watched)
    async with ParamikoLink(timeout_seconds=5).inbox(TARGET, "/inbound") as inbox:
        await inbox.listing()

    assert [name.startswith("sftp") for name in used] == [True]


async def test_a_session_still_open_at_its_deadline_is_closed_and_refused_as_too_slow(server):
    server.update(files={"/inbound/999.txt": STALLED})

    with pytest.raises(LinkRefused, match=TOO_SLOW):
        async with ParamikoLink(timeout_seconds=5, session_seconds=0.2).inbox(TARGET, "/inbound") as inbox:
            await inbox.read("999.txt", limit=10)

    assert server["transport"].closed.is_set()


async def test_a_response_folder_listing_more_files_than_the_cap_is_refused(server):
    server.update(names=[f"{number}.txt" for number in range(MAX_LISTED + 1)])

    with pytest.raises(LinkRefused, match=f"more than {MAX_LISTED} files"):
        async with ParamikoLink(timeout_seconds=5).inbox(TARGET, "/inbound") as inbox:
            await inbox.listing()


async def test_a_claim_file_that_arrives_short_is_refused(server):
    server["stored_size"] = 3
    with pytest.raises(LinkRefused, match="arrived incomplete"):
        await ParamikoLink(timeout_seconds=5).upload(TARGET, "/outbound", "claims.txt", b"ISA*00*")


@pytest.mark.parametrize("stored_size", [7, None])
async def test_a_whole_file_or_one_already_taken_away_counts_as_delivered(server, stored_size):
    server["stored_size"] = stored_size
    await ParamikoLink(timeout_seconds=5).upload(TARGET, "/outbound", "claims.txt", b"ISA*00*")
    assert server["files"]["/outbound/claims.txt"] == b"ISA*00*"
