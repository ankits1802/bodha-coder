from app.ai.audit import AuditChecklistOutput, stamp_audit_ids


def _audit(necessary: bool, risks: list[dict]) -> AuditChecklistOutput:
    return AuditChecklistOutput.model_validate(
        {
            "requiredElements": [],
            "codingCompliance": [],
            "cmsCDICompliance": [{"standard": "Medical Necessity", "compliant": necessary, "note": "Plan lists only."}],
            "riskAreas": risks,
            "overallComplianceScore": 60,
            "auditSummary": "Poor compliance.",
        }
    )


def test_a_failed_medical_necessity_standard_always_raises_the_critical_risk():
    audit = stamp_audit_ids(_audit(False, []))
    assert [(risk.risk, risk.severity, risk.targetSection) for risk in audit.riskAreas] == [
        ("No medical necessity", "Critical", "assessment")
    ]
    assert audit.riskAreas[0].id.startswith("risk-")


def test_the_risk_is_not_added_twice_or_when_the_standard_is_met():
    reported = {"risk": "No medical necessity", "severity": "Critical", "recommendation": "Document it."}
    assert len(stamp_audit_ids(_audit(False, [reported])).riskAreas) == 1
    assert stamp_audit_ids(_audit(True, [])).riskAreas == []
