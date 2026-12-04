from __future__ import annotations

from typing import Any

from app.ai.contracts import DataEvidence, EmReview, ProblemEvidence, RiskEvidence

__all__ = [
    "MARISOL_QUOTES",
    "MODERATE_EFFECT",
    "MODERATE_PLAN",
    "em_at",
    "marisol_visit",
    "time_statement",
    "timed_em",
]

MODERATE_PLAN = "start amlodipine 5 mg daily"
MODERATE_EFFECT = "BP 150/92"
MARISOL_QUOTES = (
    "Type 2 diabetes with hyperglycemia",
    "increase metformin",
    "Hypertension above goal",
    "add amlodipine",
    "A1c 8.4",
)

_PROBLEMS = {
    "Straightforward": ProblemEvidence(
        name="Cerumen impaction",
        category="self_limited",
        status="new",
        assessment_quote="Cerumen impaction of the left ear",
        plan_quote="carbamide peroxide drops for one week",
    ),
    "Low": ProblemEvidence(
        name="Osteoarthritis",
        category="stable_chronic",
        status="stable",
        assessment_quote="Osteoarthritis of the right knee, stable",
        plan_quote="acetaminophen 650 mg as needed",
    ),
    "Moderate": ProblemEvidence(
        name="Hypertension",
        category="chronic_progressing",
        status="above goal",
        assessment_quote="Hypertension above goal",
        plan_quote=MODERATE_PLAN,
    ),
    "High": ProblemEvidence(
        name="Chest pain",
        category="threat_to_life",
        status="new",
        assessment_quote="Chest pain concerning for acute coronary syndrome",
        plan_quote="send to the emergency department for admission",
    ),
}
_RISKS = {
    "Straightforward": [],
    "Low": [RiskEvidence(kind="otc_drug", quote="acetaminophen 650 mg as needed")],
    "Moderate": [
        RiskEvidence(
            kind="prescription_drug",
            drug="amlodipine",
            decision="start",
            effect_quote=MODERATE_EFFECT,
            quote=MODERATE_PLAN,
        )
    ],
    "High": [RiskEvidence(kind="hospitalization", quote="send to the emergency department for admission")],
}


def em_at(code: str, level: str, **fields: Any) -> EmReview:
    values: dict[str, Any] = {"code": code, "problems": [_PROBLEMS[level]], "risk": list(_RISKS[level])}
    return EmReview(**(values | fields))


def marisol_visit() -> EmReview:
    return EmReview(
        code="99214",
        problems=[
            ProblemEvidence(
                name="Type 2 diabetes",
                category="chronic_progressing",
                status="hyperglycemia",
                assessment_quote="Type 2 diabetes with hyperglycemia",
                plan_quote="increase metformin",
            ),
            ProblemEvidence(
                name="Hypertension",
                category="chronic_progressing",
                status="above goal",
                assessment_quote="Hypertension above goal",
                plan_quote="add amlodipine",
            ),
        ],
        data=[DataEvidence(kind="test_result", item="A1c", source="lab", quote="A1c 8.4")],
        risk=[
            RiskEvidence(
                kind="prescription_drug",
                drug="metformin",
                decision="change",
                effect_quote="A1c 8.4",
                quote="increase metformin",
            )
        ],
        justification="Moderate decision-making.",
        evidence=["increase metformin"],
    )


def time_statement(minutes: int) -> str:
    return f"Total time on the date of service: {minutes} minutes."


def timed_em(code: str, minutes: int, **fields: Any) -> EmReview:
    values: dict[str, Any] = {
        "code": code,
        "basis": "Time",
        "time_minutes": minutes,
        "time_quote": time_statement(minutes),
    }
    return EmReview(**(values | fields))
