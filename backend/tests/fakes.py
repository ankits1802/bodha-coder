from __future__ import annotations

import base64
import json
import re
import struct
import zlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.adapters.billing_contract import (
    CHARGE_COMPLETED,
    BillingUnavailable,
    ChargeRequest,
    ChargeResult,
    ChartPrice,
    ChartRead,
    CheckoutRequest,
    PriceNotReady,
    ProcessorEvent,
    ProcessorSubscription,
    SubscriptionRef,
    VaultedPayment,
    WebhookRefused,
)
from app.adapters.mail_headers import MailSender
from app.adapters.oidc import ProviderIdentity
from app.adapters.oidc_providers import IdentityRefused, provider_label
from app.adapters.sftp import LinkRefused, RemoteFile, SftpTarget
from app.ai.contracts import ModelClient, ModelReply, ModelRequest, ReviewInputs, ReviewOutcome, ReviewReport
from app.ai.file_fields import requested_file

PNG_MAGIC = bytes([137, 80, 78, 71, 13, 10, 26, 10])
INK = bytes([0, 0, 0])
PAPER = bytes([255, 255, 255])
HELVETICA = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
SIGNATURE_ANSWER = {
    "is_signature": True,
    "contains_other_text": False,
    "multiple_signatures": False,
    "image_issues": [],
}
NOTE_TEXT = (
    "Follow-up of diabetes and blood pressure. 67-year-old woman with type 2 diabetes, hypertension and chronic kidney "
    "disease. A1c 8.4. eGFR 38. Assessment and plan: Type 2 diabetes with hyperglycemia, increase metformin. "
    "Hypertension above goal, add amlodipine. CKD, stable. Occasional tingling in both feet."
)


@dataclass(frozen=True)
class SentCall:
    prompt: str
    schema: dict[str, Any] | None
    pdf: bytes | None
    system: str | None

    def requested_parts(self) -> set[str]:
        return set((self.schema or {}).get("properties", {}))


@dataclass
class FakeModelClient:
    answers: list[str | Exception]
    calls: list[SentCall] = field(default_factory=list)

    async def generate(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None,
        pdf: bytes | None = None,
        system: str | None = None,
    ) -> ModelReply:
        self.calls.append(SentCall(prompt, schema, pdf, system))
        if not self.answers:
            raise AssertionError("the fake model has no scripted answer left")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return ModelReply(text=answer, model="fake-gemini", input_tokens=100, output_tokens=50)


@dataclass
class FakeFileModel:
    answers: dict[str, dict[str, Any] | str | Exception] = field(default_factory=dict)
    asked: list[dict[str, Any]] = field(default_factory=list)
    model: str = "fake-gemini"

    async def generate(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None,
        pdf: bytes | None = None,
        system: str | None = None,
    ) -> ModelReply:
        file = requested_file(prompt)
        self.asked.append(file)
        answer = self.answers.get(file["fileName"], {})
        if isinstance(answer, Exception):
            raise answer
        text = answer if isinstance(answer, str) else json.dumps(answer)
        return ModelReply(text=text, model=self.model, input_tokens=3000, output_tokens=300)

    async def aclose(self) -> None:
        return None

    @property
    def names(self) -> list[str]:
        return [file["fileName"] for file in self.asked]


class FakeStore:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def put(self, key: str, data: bytes, *, content_type: str) -> None:
        self.objects[key] = data

    async def get(self, key: str) -> bytes:
        return self.objects[key]

    async def exists(self, key: str) -> bool:
        return key in self.objects

    async def signed_url(self, key: str, *, seconds: int) -> str:
        return f"https://storage.test/{key}?expires={seconds}"

    async def delete(self, keys: list[str]) -> None:
        for key in keys:
            self.objects.pop(key, None)

    async def delete_prefix(self, prefix: str) -> int:
        if not prefix.endswith("/") or prefix == "/":
            raise ValueError(f"refusing to delete under {prefix!r}")
        doomed = [key for key in self.objects if key.startswith(prefix)]
        await self.delete(doomed)
        return len(doomed)


class FakeListingStore(FakeStore):
    async def list_keys(self, prefix: str) -> list[str]:
        return sorted(key for key in self.objects if key.startswith(prefix))


@dataclass
class FakeMessenger:
    sent: list[tuple[str, str]] = field(default_factory=list)
    subjects: list[str] = field(default_factory=list)
    senders: list[MailSender | None] = field(default_factory=list)

    async def email(self, to: str, *, subject: str, body: str, sender: MailSender | None = None) -> None:
        self.sent.append((to, body))
        self.subjects.append(subject)
        self.senders.append(sender)

    async def sms(self, to: str, *, body: str) -> None:
        self.sent.append((to, body))

    def last_fragment(self) -> str:
        found = re.search(r"#([A-Za-z0-9_-]+)", self.sent[-1][1])
        assert found, "no link in the last message"
        return found.group(1)

    def last_code(self) -> str:
        found = re.search(r"\b(\d{6})\b", self.sent[-1][1])
        assert found, "no code in the last message"
        return found.group(1)


@dataclass(frozen=True)
class ProviderExchange:
    code: str
    verifier: str
    nonce: str
    redirect_uri: str


@dataclass
class FakeProvider:
    name: str = "google"
    enabled: bool = True
    identities: dict[str, ProviderIdentity] = field(default_factory=dict)
    refusals: dict[str, IdentityRefused] = field(default_factory=dict)
    exchanges: list[ProviderExchange] = field(default_factory=list)
    redirects: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return provider_label(self.name)

    async def authorization_url(self, *, state: str, nonce: str, verifier: str, redirect_uri: str) -> str:
        self.redirects.append(redirect_uri)
        return f"https://accounts.example.com/{self.name}/auth?state={state}"

    async def identity(self, code: str, *, verifier: str, nonce: str, redirect_uri: str) -> ProviderIdentity:
        self.exchanges.append(ProviderExchange(code, verifier, nonce, redirect_uri))
        if code in self.refusals:
            raise self.refusals[code]
        if code not in self.identities:
            raise IdentityRefused(f"{self.label} did not accept the sign-in")
        return self.identities[code]

    def returns(self, code: str, *, subject: str, email: str, name: str = "") -> None:
        self.identities[code] = ProviderIdentity(self.name, subject, email, name)


@dataclass
class FakeBillingProvider:
    name: str
    keeps_state: bool = True
    checkouts: list[CheckoutRequest] = field(default_factory=list)
    cancelled: list[str] = field(default_factory=list)
    covered: list[tuple[str, ChartPrice]] = field(default_factory=list)
    reads: list[ChartRead] = field(default_factory=list)
    subscriptions: dict[str, ProcessorSubscription] = field(default_factory=dict)
    unavailable: bool = False
    not_ready: set[ChartPrice] = field(default_factory=set)

    async def checkout_url(self, request: CheckoutRequest) -> str:
        self.checkouts.append(request)
        return f"https://pay.example.com/{self.name}/checkout"

    async def manage_url(self, ref: SubscriptionRef, *, return_url: str) -> str:
        return f"https://pay.example.com/{self.name}/manage/{ref.subscription_id}"

    async def cancel_at_period_end(self, ref: SubscriptionRef) -> None:
        self.cancelled.append(ref.subscription_id)

    async def cover_price(self, subscription_id: str, price: ChartPrice) -> None:
        if self.unavailable:
            raise BillingUnavailable()
        if price in self.not_ready:
            raise PriceNotReady()
        self.covered.append((subscription_id, price))

    async def report_read(self, read: ChartRead) -> None:
        if self.unavailable:
            raise BillingUnavailable()
        self.reads.append(read)

    async def read_event(self, body: bytes, headers: Mapping[str, str]) -> ProcessorEvent:
        if headers.get("x-test-signature") != "valid":
            raise WebhookRefused()
        sent = json.loads(body)
        return ProcessorEvent(sent["id"], sent["type"], sent.get("subscription"), sent.get("payment"))

    async def subscription(self, subscription_id: str) -> ProcessorSubscription:
        return self.subscriptions[subscription_id]


@dataclass
class FakeVaultBilling(FakeBillingProvider):
    keeps_state: bool = False
    vaulted: list[str] = field(default_factory=list)
    charges: list[ChargeRequest] = field(default_factory=list)
    outcomes: list[str] = field(default_factory=list)
    forgotten: list[str] = field(default_factory=list)

    async def vault_payment(self, setup_token: str) -> VaultedPayment:
        if self.unavailable:
            raise BillingUnavailable()
        self.vaulted.append(setup_token)
        return VaultedPayment(f"token-{setup_token}", "payer-1")

    async def charge(self, request: ChargeRequest) -> ChargeResult:
        self.charges.append(request)
        if self.unavailable:
            raise BillingUnavailable()
        outcome = self.outcomes.pop(0) if self.outcomes else CHARGE_COMPLETED
        return ChargeResult(outcome, f"order-{len(self.charges)}", None if outcome == CHARGE_COMPLETED else outcome)

    async def forget(self, payment_token: str) -> None:
        self.forgotten.append(payment_token)

    async def read_event(self, body: bytes, headers: Mapping[str, str]) -> ProcessorEvent:
        if headers.get("x-test-signature") != "valid":
            raise WebhookRefused()
        sent = json.loads(body)
        return ProcessorEvent(sent["id"], sent["type"], sent.get("token"), sent.get("payment"), sent.get("charge"))


@dataclass
class FakeTxtResolver:
    records: dict[str, list[str]] = field(default_factory=dict)
    lookups: list[str] = field(default_factory=list)

    async def txt_records(self, domain: str) -> list[str]:
        self.lookups.append(domain)
        return list(self.records.get(domain, []))


@dataclass
class FakeMetadataSource:
    documents: dict[str, bytes] = field(default_factory=dict)
    fetched: list[str] = field(default_factory=list)

    async def fetch(self, url: str) -> bytes:
        self.fetched.append(url)
        return self.documents[url]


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

    async def listing(self, target: SftpTarget, folder: str) -> list[RemoteFile]:
        self._refuse()
        return [RemoteFile(name, len(data), datetime.now(UTC)) for name, data in self.inbound.items()]

    async def download(
        self, target: SftpTarget, folder: str, names: Sequence[str], *, limit: int
    ) -> list[tuple[str, bytes]]:
        self.downloads += names
        return [(name, self.inbound[name]) for name in names]

    def _refuse(self) -> None:
        if self.refusal is not None:
            raise LinkRefused(self.refusal)


@dataclass
class ScriptedReviewer:
    report: ReviewReport
    calls: list[ReviewInputs] = field(default_factory=list)
    requests: tuple[ModelRequest, ...] = ()
    replies: tuple[ModelReply, ...] = ()

    async def __call__(self, client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
        self.calls.append(inputs)
        return ReviewOutcome(report=self.report, prompt_version="test", replies=self.replies, requests=self.requests)


def text_pdf(text: str, *, font: bytes = HELVETICA, more: Sequence[bytes] = ()) -> bytes:
    stream = f"BT /F1 10 Tf 40 760 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        stream_object(stream),
        font,
        *more,
    ]
    body, offsets = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n".encode() + content + b"\nendobj\n"
    xref = len(body)
    body += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    body += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    body += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return body


def stream_object(data: bytes) -> bytes:
    return b"<< /Length " + str(len(data)).encode() + b" >>\nstream\n" + data + b"\nendstream"


@dataclass
class FailingReviewer:
    error: Exception

    async def __call__(self, client: ModelClient, inputs: ReviewInputs) -> ReviewOutcome:
        raise self.error


def signature_png(width: int = 120, height: int = 48) -> bytes:
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            inked = abs(y - height // 2) <= 1 and 10 <= x < width - 10
            rows += INK if inked else PAPER
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunks = _chunk(b"IHDR", header) + _chunk(b"IDAT", zlib.compress(bytes(rows))) + _chunk(b"IEND", b"")
    return PNG_MAGIC + chunks


def signature_data_url(png: bytes | None = None) -> str:
    return "data:image/png;base64," + base64.b64encode(png or signature_png()).decode("ascii")


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


@dataclass
class FakeImageModel:
    answer: dict[str, Any] = field(default_factory=lambda: dict(SIGNATURE_ANSWER))
    failure: Exception | None = None
    images: list[bytes] = field(default_factory=list)

    async def inspect_image(self, prompt: str, *, schema: dict[str, Any], image: bytes, mime_type: str) -> ModelReply:
        self.images.append(image)
        if self.failure is not None:
            raise self.failure
        return ModelReply(text=json.dumps(self.answer), model="fake-gemini", input_tokens=10, output_tokens=5)

    async def aclose(self) -> None:
        return None
