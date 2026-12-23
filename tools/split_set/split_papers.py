from __future__ import annotations

from collections.abc import Sequence
from io import BytesIO
from random import Random

from gold_cases import GoldCase, GoldSet
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen.canvas import Canvas

__all__ = ["cover_sheet", "lab_report"]

LEFT, TOP, LINE = 54, 730, 18
LAB_TESTS = (
    ("Hemoglobin A1c", "%", 5.2, 9.8),
    ("Creatinine", "mg/dL", 0.6, 1.9),
    ("Potassium", "mmol/L", 3.4, 5.3),
    ("Hemoglobin", "g/dL", 10.1, 15.8),
    ("TSH", "mIU/L", 0.4, 6.2),
    ("LDL cholesterol", "mg/dL", 62, 171),
)


def lab_report(case: GoldCase, gold: GoldSet, random: Random) -> bytes:
    day = f"{case.visit.service_date:%m/%d/%Y}"
    results = [f"{name}: {random.uniform(low, high):.1f} {unit}" for name, unit, low, high in LAB_TESTS]
    return _page(
        [
            "Lakeshore Reference Laboratory",
            "Final report",
            "",
            f"Patient: {case.patient_label}    MRN: {case.mrn}",
            f"Collected: {day}    Ordered by: {gold.providers[case.visit.provider].signature}",
            "",
            *results,
            "",
            "Synthetic record for software evaluation. Not a real patient.",
        ]
    )


def cover_sheet(gold: GoldSet, notes: int) -> bytes:
    return _page(
        [
            "FAX",
            "",
            f"From: {gold.letterhead.name}, {gold.letterhead.phone}",
            "To: Billing office",
            f"Visit notes enclosed: {notes}",
            "This fax holds confidential health information. If it reached you by mistake, call the sender.",
        ]
    )


def _page(lines: Sequence[str]) -> bytes:
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=letter, invariant=1)
    for number, line in enumerate(lines):
        canvas.drawString(LEFT, TOP - number * LINE, line)
    canvas.save()
    return buffer.getvalue()
