from __future__ import annotations

from collections.abc import Sequence
from io import BytesIO

from pypdf import PdfReader, PdfWriter

from app.adapters.demo_model import DemoModelClient
from app.ai.contracts import ModelClient
from app.core.config import get_settings
from app.services.analysis import AnalysisDeps
from app.worker import RateLimitPause, split_once
from tests.builders import Harness, analysis_deps
from tests.fakes import ScriptedReviewer, text_pdf

COVER = "Fax cover sheet from Lakeside Clinic, four pages follow this one."
ANA = (
    "Patient: Ana Cole DOB: 03/14/1959 Date of service: 11/20/2026 Place of service: 11 "
    "Provider: Elena Varga, MD NPI: 1234567893 Follow-up of hypertension, stable on lisinopril."
)
ANA_NEXT = "Plan: continue lisinopril 10 mg daily and return in three months for a blood pressure check."
BEN = (
    "Patient: Ben Hart DOB: 07/02/1948 Date of service: 11/21/2026 Place of service: 11 "
    "Provider: Elena Varga, MD NPI: 1234567893 Type 2 diabetes, A1c 7.9, metformin increased."
)
CLINIC_FILE = "2026-11-20 - COLE ANA - 99213 - Clinic.pdf"


def pages_pdf(texts: Sequence[str]) -> bytes:
    writer = PdfWriter()
    for text in texts:
        writer.append(PdfReader(BytesIO(text_pdf(text))))
    written = BytesIO()
    writer.write(written)
    return written.getvalue()


CLINIC_PDF = pages_pdf([COVER, ANA, ANA_NEXT, BEN])


def splitting_deps(harness: Harness, icd_catalog, client: ModelClient | None = None) -> AnalysisDeps:
    deps = analysis_deps(harness, icd_catalog, ScriptedReviewer(None))
    return AnalysisDeps(deps.review, client or DemoModelClient(None), deps.store, deps.icd, deps.prices)


async def split_next(harness: Harness, icd_catalog, client: ModelClient | None = None) -> bool:
    return await split_once(splitting_deps(harness, icd_catalog, client), get_settings(), RateLimitPause())


async def hold(harness: Harness, headers: dict, *, name: str = CLINIC_FILE, data: bytes = CLINIC_PDF, **form: str):
    files = {"file": (name, data, "application/pdf")}
    return await harness.client.post("/api/sources", headers=headers, files=files, data=form)


async def held_and_read(harness: Harness, icd_catalog, headers: dict, **sent) -> dict:
    held = await hold(harness, headers, **sent)
    assert held.status_code == 200, held.text
    assert await split_next(harness, icd_catalog) is True
    return await detail(harness, headers, held.json()["id"])


async def detail(harness: Harness, headers: dict, source_id: str) -> dict:
    found = await harness.client.get(f"/api/sources/{source_id}", headers=headers)
    assert found.status_code == 200, found.text
    return found.json()


async def split(harness: Harness, headers: dict, source: dict, notes: list[list[int]]):
    body = {"notes": notes, "revision": source["revision"]}
    return await harness.client.post(f"/api/sources/{source['id']}/split", headers=headers, json=body)


async def split_and_made(harness: Harness, icd_catalog, headers: dict, notes: list[list[int]], **sent) -> dict:
    source = await held_and_read(harness, icd_catalog, headers, **sent)
    asked = await split(harness, headers, source, notes)
    assert asked.status_code == 200, asked.text
    assert await split_next(harness, icd_catalog) is True
    return await detail(harness, headers, source["id"])


def placed(part: dict, provider_id: str | None, day: str, **more) -> dict:
    return {"part_id": part["id"], "provider_id": provider_id, "service_date": day, "place_code": "11", **more}


async def place(harness: Harness, headers: dict, source: dict, parts: list[dict]):
    body = {"parts": parts, "visit_type": "Established patient"}
    return await harness.client.post(f"/api/sources/{source['id']}/notes", headers=headers, json=body)
