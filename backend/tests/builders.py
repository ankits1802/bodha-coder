from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pyotp
from httpx import AsyncClient
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.file_readers import file_reader_model
from app.ai.contracts import DiagnosisFinding, ModelClient, PatientFacts, ReviewReport
from app.core.config import get_settings
from app.core.db import SessionFactory
from app.core.model_prices import PriceBook
from app.core.security import hash_password
from app.models import Practice as PracticeRow
from app.models import PracticeMembership, User
from app.services.analysis import AnalysisDeps, Reviewer
from app.services.file_reads import FieldReader
from app.worker import process_one
from tests.em_reports import marisol_visit
from tests.fake_file_link import FakeFileLink
from tests.fakes import (
    NOTE_TEXT,
    FakeBillingProvider,
    FakeImageModel,
    FakeMessenger,
    FakeMetadataSource,
    FakeProvider,
    FakeStore,
    FakeTxtResolver,
    ScriptedReviewer,
    signature_data_url,
    text_pdf,
)
from tests.verified_meat import verified_meat

FILE_NAME = "2026-11-25 - REYES MARISOL - 99215 - Progress.pdf"
BILLED = "99215, I10, E11.9, N18.30"
SERVICE_DAY = "2026-11-25"
PATIENTS = (
    "REYES MARISOL",
    "PIKE JONAH",
    "VALE ODA",
    "GRANT THOMAS",
    "CHEN LIAN",
    "OKAFOR ADA",
    "MOREAU ELISE",
    "TANAKA HUGO",
    "OLSEN FREYA",
    "EKBERG TOMAS",
)
PASSWORD = "correct-horse-staple"
DOCUMENTED = {"reason": "documentation", "note": None}
ADMIN_SITE = "https://admin.test"


@dataclass
class Harness:
    client: AsyncClient
    store: FakeStore
    messenger: FakeMessenger
    providers: dict[str, FakeProvider]
    billing: dict[str, FakeBillingProvider]
    image_model: FakeImageModel
    dns: FakeTxtResolver = field(default_factory=FakeTxtResolver)
    link: FakeFileLink = field(default_factory=FakeFileLink)
    metadata: FakeMetadataSource = field(default_factory=FakeMetadataSource)

    @property
    def google(self) -> FakeProvider:
        return self.providers["google"]


async def sign_in(
    client: AsyncClient, email: str, *, secret_box: dict[str, str] | None = None, site: str = ""
) -> dict[str, str]:
    response = await client.post(f"{site}/api/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    body = response.json()
    if "mfa" in body:
        box = secret_box if secret_box is not None else {}
        if body["mfa"] == "setup":
            setup = await client.post(f"{site}/api/auth/mfa/setup", json={"mfa_token": body["mfa_token"]})
            box[email] = setup.json()["secret"]
        body = await pass_two_step(client, email, body["mfa_token"], box[email], site=site)
    return {"Authorization": f"Bearer {body['access_token']}"}


async def adopt_signature(client: AsyncClient, headers: dict[str, str], *, name: str = "Practice Admin") -> str:
    body = {"source": "typed", "typed_name": name, "image": signature_data_url()}
    drafted = await client.post("/api/signature/drafts", headers=headers, json=body)
    assert drafted.status_code == 200, drafted.text
    signature_id = drafted.json()["id"]
    adopted = await client.post(f"/api/signature/drafts/{signature_id}/adopt", headers=headers)
    assert adopted.status_code == 200, adopted.text
    return signature_id


async def pass_two_step(client: AsyncClient, email: str, mfa_token: str, secret: str, *, site: str = "") -> dict:
    await forget_last_code(email)
    code = pyotp.TOTP(secret).now()
    response = await client.post(f"{site}/api/auth/mfa/verify", json={"mfa_token": mfa_token, "code": code})
    assert response.status_code == 200, response.text
    return response.json()


async def maintenance(db: AsyncSession) -> None:
    await db.execute(text("SET LOCAL bodha.maintenance = 'on'"))


async def backdate_closure(practice_id: str, days: int) -> None:
    async with SessionFactory() as db:
        await maintenance(db)
        moment = func.clock_timestamp() - timedelta(days=days)
        await db.execute(update(PracticeRow).where(PracticeRow.id == practice_id).values(closed_at=moment))
        await db.commit()


async def forget_last_code(email: str) -> None:
    async with SessionFactory() as db:
        await db.execute(update(User).where(User.email == email).values(mfa_last_step=None))
        await db.commit()


async def create_hq_user(email: str = "hq@bodha.example.com") -> None:
    async with SessionFactory() as db:
        db.add(User(email=email, name="Bodha Admin", role="hq", status="active", password_hash=hash_password(PASSWORD)))
        await db.commit()


async def accept_invite(harness: Harness, *, site: str = "") -> None:
    token = harness.messenger.last_fragment()
    response = await harness.client.post(f"{site}/api/auth/password", json={"token": token, "password": PASSWORD})
    assert response.status_code == 200, response.text


async def new_practice(
    harness: Harness, *, name: str, admin_email: str, hq_headers: dict[str, str], hq_site: str = ""
) -> str:
    response = await harness.client.post(
        f"{hq_site}/api/hq/practices",
        headers=hq_headers,
        json={
            "name": name,
            "admin_name": "Practice Admin",
            "admin_email": admin_email,
            "plan": "per_chart",
            "seats": 10,
        },
    )
    assert response.status_code == 200, response.text
    await accept_invite(harness)
    await without_level_steps(response.json()["id"])
    return response.json()["id"]


async def without_level_steps(practice_id: str) -> None:
    async with SessionFactory() as db:
        await db.execute(update(PracticeRow).where(PracticeRow.id == practice_id).values(ask_lower_acceptance=False))
        await db.commit()


async def kept_on_coding(practice_id: str, *, rate_cents: int | None = None) -> None:
    async with SessionFactory() as db:
        practice = await db.get_one(PracticeRow, practice_id)
        practice.service_tier, practice.chart_rate_cents = "coding", rate_cents
        practice.checks = {**practice.checks, "cdi": False, "mips": False, "hcc": False}
        await db.commit()


async def practice_people() -> list[tuple[PracticeRow, User, PracticeMembership]]:
    async with SessionFactory() as db:
        rows = await db.execute(
            select(PracticeRow, User, PracticeMembership)
            .join(PracticeMembership, PracticeMembership.practice_id == PracticeRow.id)
            .join(User, User.id == PracticeMembership.user_id)
            .order_by(PracticeRow.created_at, PracticeMembership.created_at)
        )
        return list(rows.tuples().all())


def marisol_report() -> ReviewReport:
    return ReviewReport(
        patient=PatientFacts(name="Marisol Reyes", age=67, sex="female"),
        em=marisol_visit(),
        diagnoses=[
            DiagnosisFinding(
                name="Type 2 diabetes with hyperglycemia",
                icd10="E11.65",
                status="supported",
                evidence=["A1c 8.4"],
                meat_elements=verified_meat("Type 2 diabetes with hyperglycemia", evaluate="A1c 8.4"),
            ),
            DiagnosisFinding(
                name="Hypertensive CKD",
                icd10="I12.9",
                status="supported",
                evidence=["Hypertension above goal"],
                meat_elements=verified_meat("Hypertension above goal", evaluate="eGFR 38"),
            ),
            DiagnosisFinding(
                name="CKD, stable",
                icd10="N18.30",
                status="needs_specificity",
                evidence=["CKD, stable"],
                suggestion="Stage not documented",
            ),
            DiagnosisFinding(
                name="Tingling in both feet",
                icd10="R20.2",
                status="supported",
                evidence=["tingling in both feet"],
                meat_elements=verified_meat("Occasional tingling in both feet", monitor="tingling in both feet"),
            ),
        ],
    )


@dataclass
class Practice:
    id: str
    admin: dict[str, str]
    provider_id: str
    secrets: dict[str, str]


async def practice_with_provider(
    harness: Harness, *, name: str = "Lakeside", admin_email: str = "admin@lakeside.example.com"
) -> Practice:
    secrets: dict[str, str] = {}
    await create_hq_user(f"hq-{admin_email}")
    hq = await sign_in(harness.client, f"hq-{admin_email}", secret_box=secrets)
    practice_id = await new_practice(harness, name=name, admin_email=admin_email, hq_headers=hq)
    admin = await sign_in(harness.client, admin_email, secret_box=secrets)
    await adopt_signature(harness.client, admin)
    provider = await harness.client.post(
        "/api/providers",
        headers=admin,
        json={
            "name": "Elena Varga",
            "credential": "MD",
            "specialty": "Internal medicine",
            "npi": "1234567893",
            "place_code": "11",
            "email": "varga@clinic.example.com",
        },
    )
    assert provider.status_code == 200, provider.text
    return Practice(practice_id, admin, provider.json()["id"], secrets)


async def practice_with_member(harness: Harness, *, name: str, email: str, role: str) -> Practice:
    practice = await practice_with_provider(harness)
    await invite_member(harness, practice, name=name, email=email, role=role)
    return practice


async def invite_member(harness: Harness, practice: Practice, *, name: str, email: str, role: str) -> str:
    invited = await harness.client.post(
        "/api/team", headers=practice.admin, json={"name": name, "email": email, "role": role}
    )
    assert invited.status_code == 200, invited.text
    await accept_invite(harness)
    return invited.json()["id"]


async def back_from_google(harness: Harness, code: str):
    return await back_from(harness, "google", code)


async def back_from(harness: Harness, provider: str, code: str, *, site: str = "", **query: str | None):
    start = await harness.client.get(
        f"{site}/api/auth/{provider}/start", params={key: value for key, value in query.items() if value}
    )
    assert start.status_code == 302, start.text
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    return await harness.client.get(f"{site}/api/auth/{provider}/callback", params={"code": code, "state": state})


def sign_in_page(fragment: str) -> str:
    return f"{get_settings().app_url}/sign-in#{fragment}"


def patient_named(index: int) -> str:
    if not 1 <= index <= len(PATIENTS):
        raise ValueError(f"patient {index} would repeat one of the {len(PATIENTS)} patients, a same visit on one day")
    return PATIENTS[index - 1]


def report_for(patient: str) -> ReviewReport:
    return marisol_report().model_copy(update={"patient": PatientFacts(name=patient, age=67, sex="female")})


async def upload_note(
    harness: Harness,
    practice: Practice,
    *,
    file_name: str = FILE_NAME,
    body: str = NOTE_TEXT,
    billed: str | None = BILLED,
    day: str = SERVICE_DAY,
):
    return await harness.client.post(
        "/api/uploads",
        headers=practice.admin,
        data={
            "provider_id": practice.provider_id,
            "service_date": day,
            "place_code": "11",
            "visit_type": "Established patient",
            "details": json.dumps([{"billed": billed}]),
        },
        files=[("files", (file_name, text_pdf(body), "application/pdf"))],
    )


def analysis_deps(
    harness: Harness,
    icd_catalog,
    reviewer: Reviewer,
    *,
    prices: PriceBook | None = None,
    fields: ModelClient | None = None,
) -> AnalysisDeps:
    book = prices if prices is not None else PriceBook(get_settings().model_prices)
    reader = FieldReader(fields, book, file_reader_model(get_settings())) if fields is not None else None
    return AnalysisDeps(reviewer, None, harness.store, icd_catalog, book, fields=reader)


async def read_next_note(harness: Harness, icd_catalog, report: ReviewReport | None = None) -> ScriptedReviewer:
    reviewer = ScriptedReviewer(report or marisol_report())
    deps = analysis_deps(harness, icd_catalog, reviewer)
    assert await process_one(deps, get_settings()) is True
    return reviewer


async def reviewed_note(harness: Harness, icd_catalog, report: ReviewReport | None = None) -> tuple[Practice, str]:
    practice = await practice_with_provider(harness)
    upload = await upload_note(harness, practice)
    assert upload.status_code == 200, upload.text
    await read_next_note(harness, icd_catalog, report)
    listing = await harness.client.get("/api/notes", headers=practice.admin)
    return practice, listing.json()["items"][0]["id"]
