import json
import re

from app.ai.contracts import EmReview, ProblemEvidence, RiskEvidence
from app.codes.billing_codes import Code
from app.services.audit_wording import aligned_audit, plain_words
from app.services.finding import Finding
from app.services.visit_level import em_finding

BANNED = re.compile(r"upcod|downcod|overcod|undercod", re.I)
OTC = RiskEvidence(kind="otc_drug", quote="acetaminophen 650 mg as needed")
STABLE = ProblemEvidence(
    name="Hypertension", category="stable_chronic", assessment_quote="Hypertension, stable", plan_quote=""
)
PLANNED = [
    ProblemEvidence(
        name="Hypothyroidism",
        category="stable_chronic",
        assessment_quote="Hypothyroidism, stable",
        plan_quote="continue levothyroxine 75 mcg daily",
    ),
    ProblemEvidence(
        name="Hyperlipidemia",
        category="stable_chronic",
        assessment_quote="Hyperlipidemia, stable",
        plan_quote="continue atorvastatin 40 mg nightly",
    ),
]


def _audit(**fields) -> dict:
    base = {
        "requiredElements": [{"element": "Signature", "present": True, "location": None, "deficiency": None}],
        "codingCompliance": [
            {"check": "E/M level support", "status": "Pass", "finding": "MDM only supports 99309."},
            {"check": "Code support", "status": "Pass", "finding": "Every billed diagnosis has MEAT."},
        ],
        "cmsCDICompliance": [{"standard": "Medical necessity", "compliant": True, "note": "Documented."}],
        "riskAreas": [
            {
                "risk": "Upcoding of the E/M level",
                "severity": "Critical",
                "recommendation": "Code 99309, or document data reviewed.",
                "targetSection": "plan",
                "suggestedText": "",
            }
        ],
        "overallComplianceScore": 80,
        "auditSummary": "MDM only supports 99309. The note is signed. Upcoding is a risk.",
        "findings": [{"title": "Upcoded visit", "detail": "The visit was upcoded.", "suggestedText": ""}],
    }
    return base | fields


def _billed_higher() -> Finding:
    visit = em_finding(EmReview(code="99308", problems=PLANNED, risk=[OTC]), (Code("99309", "CPT"),))
    assert (visit.action, visit.code_after, visit.detail["mdm_level"]) == ("lower", "99308", "Low")
    return visit


def _level_correct() -> Finding:
    visit = em_finding(EmReview(code="99309", problems=[STABLE], risk=[OTC]), (Code("99308", "CPT"),))
    assert (visit.action, visit.code_after) == ("keep", "99308")
    return visit


def test_the_words_upcoding_and_downcoding_never_reach_the_screen():
    assert plain_words("Upcoding risk; the visit was upcoded, not downcoded; over-coding") == (
        "Billing higher risk; the visit was billed higher, not billed lower; billing higher"
    )
    for visit in (_billed_higher(), _level_correct(), None):
        assert not BANNED.search(json.dumps(aligned_audit(_audit(), visit)))


def test_a_level_statement_that_contradicts_bodhas_level_is_dropped_and_the_level_check_is_bodhas():
    aligned = aligned_audit(_audit(), _level_correct())
    assert aligned["auditSummary"] == "The note is signed."
    level_check, other = aligned["codingCompliance"]
    assert (level_check["status"], level_check["finding"]) == (
        "Pass",
        "Level correct: the note supports the billed 99308 (Low decision making).",
    )
    assert other == _audit()["codingCompliance"][1]
    assert aligned["riskAreas"][0]["risk"] == "Level correct: the note supports the billed 99308 (Low decision making)."
    assert aligned["riskAreas"][0]["severity"] == "Critical"
    assert aligned["riskAreas"][0]["recommendation"] == ""
    assert aligned["findings"][0]["title"] == "Visit level"


def test_a_billed_higher_level_check_carries_the_coders_recommendation():
    visit = _billed_higher()
    aligned = aligned_audit(_audit(), visit)
    level_check = aligned["codingCompliance"][0]
    assert level_check["status"] == "Fail"
    assert level_check["finding"].startswith(
        "Billed higher: 99309 is billed. Documentation supports only Low MDM – 99308. To meet Moderate MDM, document: "
    )
    assert level_check["finding"] == f"Billed higher: 99309 is billed. {visit.detail['recommendation']}"
    assert aligned["auditSummary"] == "The note is signed. Billing higher is a risk."


def test_a_statement_that_agrees_with_bodha_is_kept():
    audit = _audit(auditSummary="Billed 99309 exceeds the documentation; MDM supports 99308. Signed.")
    assert aligned_audit(audit, _billed_higher())["auditSummary"] == audit["auditSummary"]


def test_without_a_confirmed_level_every_level_statement_is_dropped():
    unconfirmed = em_finding(EmReview(code="99309"), (Code("99309", "CPT"),))
    aligned = aligned_audit(_audit(), unconfirmed)
    assert aligned["auditSummary"] == "The note is signed."
    assert aligned["codingCompliance"][0]["finding"] == (
        "Could not confirm: Bodha could not confirm the visit level from the note."
    )
    assert aligned["codingCompliance"][0]["status"] == "Warning"


def test_without_a_visit_level_only_the_words_change():
    aligned = aligned_audit(_audit(), None)
    assert aligned["auditSummary"] == "MDM only supports 99309. The note is signed. Billing higher is a risk."
    assert aligned["codingCompliance"] == _audit()["codingCompliance"]
    assert aligned_audit(None, None) is None
