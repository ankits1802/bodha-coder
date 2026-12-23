from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.adapters.demo_file_fields import DemoFileReader
from app.adapters.development_signer import DevelopmentRecordSigner
from app.adapters.fake_ocr import FakePageReader
from app.adapters.oidc_providers import PROVIDER_NAMES
from app.adapters.stripe_billing import STRIPE
from app.core.config import DEFAULT_GEMINI_MODEL, DEMO_MODEL, get_settings
from app.core.db import SessionFactory
from app.core.model_prices import ModelPrice
from app.main import app
from app.models import Base
from tests.api.email_intake_helpers import DOMAIN
from tests.builders import ADMIN_SITE, Harness, maintenance
from tests.drive_fakes import FakeDriveAuth
from tests.ehr_fakes import FakeEhr
from tests.fake_file_link import FakeFileLink
from tests.fakes import (
    FakeBillingProvider,
    FakeImageModel,
    FakeMessenger,
    FakeMetadataSource,
    FakeModelClient,
    FakeProvider,
    FakeStore,
    FakeTxtResolver,
)
from tests.file_fakes import FakeFileModel

BACKEND = Path(__file__).resolve().parents[2]
KEPT_TABLES = ("places_of_service",)
STEADY_PRICES = {
    DEFAULT_GEMINI_MODEL: ModelPrice(input=Decimal("0.50"), output=Decimal("3.00")),
    DEMO_MODEL: ModelPrice(input=Decimal(0), output=Decimal(0)),
}


@pytest.fixture(scope="session", autouse=True)
def schema() -> None:
    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")


@pytest.fixture(autouse=True)
async def clean_tables() -> None:
    names = ", ".join(table.name for table in Base.metadata.sorted_tables if table.name not in KEPT_TABLES)
    async with SessionFactory() as db:
        await maintenance(db)
        await db.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
        await db.commit()


@pytest.fixture(autouse=True)
def steady_prices(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "model_prices", STEADY_PRICES)


@pytest.fixture
def clearinghouse_key(monkeypatch) -> str:
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(get_settings(), "clearinghouse_encryption_key", key)
    return key


@pytest.fixture
def two_hosts(monkeypatch) -> str:
    monkeypatch.setattr(get_settings(), "admin_url", ADMIN_SITE)
    return ADMIN_SITE


@pytest.fixture
async def harness(icd_catalog) -> AsyncIterator[Harness]:
    store, messenger, image_model = FakeStore(), FakeMessenger(), FakeImageModel()
    providers = {name: FakeProvider(name) for name in PROVIDER_NAMES}
    app.state.store, app.state.messenger, app.state.icd = store, messenger, icd_catalog
    app.state.signer, app.state.image_model = DevelopmentRecordSigner(), image_model
    app.state.page_reader = FakePageReader()
    app.state.file_model = DemoFileReader()
    app.state.identity_providers = providers
    billing = {STRIPE: FakeBillingProvider(STRIPE)}
    app.state.billing_providers = billing
    dns, link, metadata = FakeTxtResolver(), FakeFileLink(), FakeMetadataSource()
    app.state.txt_resolver, app.state.file_link, app.state.metadata_source = dns, link, metadata
    app.state.drive_auth = FakeDriveAuth()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://app.test") as client:
        yield Harness(client, store, messenger, providers, billing, image_model, dns, link, metadata)


@pytest.fixture
def ehr_key(monkeypatch) -> str:
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(get_settings(), "ehr_key_encryption_key", key)
    return key


@pytest.fixture
def ehr(harness: Harness, ehr_key: str) -> FakeEhr:
    fake = FakeEhr()
    app.state.outbound = fake.outbound()
    return fake


@pytest.fixture
def intake_domain(monkeypatch) -> str:
    monkeypatch.setattr(get_settings(), "email_intake_domain", DOMAIN)
    return DOMAIN


@pytest.fixture
def file_model(harness: Harness) -> Iterator[FakeFileModel]:
    fake = FakeFileModel()
    app.state.file_model = fake
    yield fake
    app.state.file_model = DemoFileReader()


@pytest.fixture
def text_model() -> Iterator[FakeModelClient]:
    fake = FakeModelClient([])
    before = getattr(app.state, "text_model", None)
    app.state.text_model = fake
    yield fake
    app.state.text_model = before
