from __future__ import annotations

from typing import Any, Literal, get_args

from pydantic import BaseModel, Field, TypeAdapter, field_validator
from pydantic.json_schema import SkipJsonSchema

from app.ai.choices import TEXT, matched_choice, object_or, valid_items, valid_or
from app.ai.item_ids import stamp_ids
from app.ai.outside_ai import OutsideAiTool
from app.ai.replacement_target import ReplacementTarget
from app.codes.organ_systems import ORGAN_SYSTEMS
from app.codes.project_rules import ANSWERS

__all__ = [
    "MEDICAL_NECESSITY",
    "NO_MEDICAL_NECESSITY",
    "RISK_AREA_ID_PREFIX",
    "AuditChecklistOutput",
    "AuditFinding",
    "AuditWithRuleChecks",
    "CMSCDICompliance",
    "CodingComplianceCheck",
    "Examination",
    "RequiredElement",
    "ReviewOfSystems",
    "RiskArea",
    "RuleCheck",
    "stamp_audit_ids",
    "with_medical_necessity_risk",
]

RISK_AREA_ID_PREFIX = "risk-"
RISK_AREA_DEFAULT_SECTION = "plan"
DEFAULT_FINDING_SEVERITY = "Medium"
MEDICAL_NECESSITY = "medical necessity"
NO_MEDICAL_NECESSITY = "No medical necessity"
NO_MEDICAL_NECESSITY_ADVICE = "Document medical necessity clearly or do not bill the service"
NO_MEDICAL_NECESSITY_SEVERITY = "Critical"

_STATUSES = ("Pass", "Fail", "Warning")
_SEVERITIES = ("Critical", "High", "Medium", "Low")
_KNOWN_FLAG = TypeAdapter(bool | None)


class RequiredElement(BaseModel):
    element: str
    present: bool
    location: str | None = None
    deficiency: str | None = None


class CodingComplianceCheck(BaseModel):
    check: str
    status: Literal["Pass", "Fail", "Warning"]
    finding: str = ""

    @field_validator("status", mode="before")
    @classmethod
    def _normalize_status(cls, value: Any) -> Any:
        return matched_choice(value, _STATUSES)


class CMSCDICompliance(BaseModel):
    standard: str
    compliant: bool
    note: str = ""


class RiskArea(ReplacementTarget):
    id: SkipJsonSchema[str] = ""
    risk: str
    severity: Literal["Critical", "High", "Medium", "Low"]
    recommendation: str = ""
    targetSection: str = ""
    suggestedText: str = ""

    @field_validator("severity", mode="before")
    @classmethod
    def _normalize_severity(cls, value: Any) -> Any:
        return matched_choice(value, _SEVERITIES)


class AuditFinding(ReplacementTarget):
    id: SkipJsonSchema[str] = ""
    severity: str = DEFAULT_FINDING_SEVERITY
    title: str = ""
    detail: str = ""
    targetSection: str = ""
    suggestedText: str = ""

    @field_validator("severity", mode="before")
    @classmethod
    def _normalize_severity(cls, value: Any) -> Any:
        snapped = matched_choice(value, _SEVERITIES)
        return snapped if isinstance(snapped, str) and snapped.strip() else DEFAULT_FINDING_SEVERITY


class RuleCheck(BaseModel):
    ruleId: str
    answer: Literal[ANSWERS]
    quote: str = ""

    @field_validator("ruleId", mode="before")
    @classmethod
    def _trim_id(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("answer", mode="before")
    @classmethod
    def _normalize_answer(cls, value: Any) -> Any:
        return matched_choice(value, ANSWERS)

    @field_validator("quote", mode="before")
    @classmethod
    def _text_or_no_quote(cls, value: Any) -> str:
        return valid_or(value, TEXT, "")


class _OrganSystems(BaseModel):
    systems: list[Literal[ORGAN_SYSTEMS]] = Field(default_factory=list)
    bySystem: bool | None = None

    @field_validator("systems", mode="before")
    @classmethod
    def _known_systems(cls, value: Any) -> Any:
        if not isinstance(value, list):
            return []
        named = {matched_choice(item, ORGAN_SYSTEMS) for item in value if isinstance(item, str)}
        return [system for system in ORGAN_SYSTEMS if system in named]

    @field_validator("bySystem", "minimal", "vitalsOnly", mode="before", check_fields=False)
    @classmethod
    def _flag_or_not_known(cls, value: Any) -> bool | None:
        return valid_or(value, _KNOWN_FLAG, None)


class ReviewOfSystems(_OrganSystems):
    minimal: bool | None = None


class Examination(_OrganSystems):
    vitalsOnly: bool | None = None


class AuditChecklistOutput(BaseModel):
    requiredElements: list[RequiredElement]
    codingCompliance: list[CodingComplianceCheck]
    cmsCDICompliance: list[CMSCDICompliance]
    riskAreas: list[RiskArea]
    overallComplianceScore: int | float
    auditSummary: str
    findings: list[AuditFinding] = Field(default_factory=list)
    reviewOfSystems: ReviewOfSystems | None = None
    examination: Examination | None = None
    outsideAiTool: OutsideAiTool = Field(default_factory=OutsideAiTool)
    ruleChecks: SkipJsonSchema[list[RuleCheck]] = Field(default_factory=list)

    @field_validator("reviewOfSystems", "examination", mode="before")
    @classmethod
    def _object_or_none(cls, value: Any) -> Any:
        return object_or(value, None)

    @field_validator("outsideAiTool", mode="before")
    @classmethod
    def _object_or_not_drafted(cls, value: Any) -> Any:
        return object_or(value, {})

    @field_validator("ruleChecks", mode="before")
    @classmethod
    def _valid_rule_checks(cls, value: Any) -> list[Any]:
        return valid_items(value, get_args(cls.model_fields["ruleChecks"].annotation)[0])


class AuditWithRuleChecks(AuditChecklistOutput):
    ruleChecks: list[RuleCheck] = Field(default_factory=list)


def with_medical_necessity_risk(audit: AuditChecklistOutput) -> AuditChecklistOutput:
    failed = any(
        MEDICAL_NECESSITY in item.standard.casefold() and not item.compliant for item in audit.cmsCDICompliance
    )
    reported = any(MEDICAL_NECESSITY in risk.risk.casefold() for risk in audit.riskAreas)
    if not failed or reported:
        return audit
    risk = RiskArea(
        risk=NO_MEDICAL_NECESSITY,
        severity=NO_MEDICAL_NECESSITY_SEVERITY,
        recommendation=NO_MEDICAL_NECESSITY_ADVICE,
        targetSection="assessment",
    )
    return audit.model_copy(update={"riskAreas": [*audit.riskAreas, risk]})


def stamp_audit_ids(audit: AuditChecklistOutput) -> AuditChecklistOutput:
    audit = with_medical_necessity_risk(audit)
    findings = stamp_ids(audit.findings, identity=lambda finding: finding.title)
    risks = stamp_ids(
        audit.riskAreas,
        identity=lambda risk: risk.risk,
        prefix=RISK_AREA_ID_PREFIX,
        default_section=RISK_AREA_DEFAULT_SECTION,
    )
    return audit.model_copy(update={"findings": findings, "riskAreas": risks})
