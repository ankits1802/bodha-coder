from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.ai.mips import NO_SPECIFICATION_REASON
from app.codes.billing_codes import Code
from app.codes.cms_mips_2026 import PERFORMANCE_YEAR
from app.services.finding import Finding

__all__ = ["MIPS_DETAIL_KEYS", "audit_findings", "cdi_findings", "mips_findings", "section_data"]

MIPS_DETAIL_KEYS = (
    "macro",
    "status",
    "reportingCodes",
    "reportingCodesWithheld",
    "exceptionExclusion",
    "addedByOrganization",
    "practiceMeasure",
)


def cdi_findings(cdi: dict[str, Any] | None, billed: tuple[Code, ...] = ()) -> list[Finding]:
    if not cdi:
        return []
    billed_codes = {code.code.upper(): code.code for code in billed}
    gaps = [_gap_finding(gap, billed_codes) for gap in cdi.get("specificityGaps", [])]
    queries = [_query_finding(query, billed_codes) for query in cdi.get("queryRecommendations", [])]
    return gaps + queries


def _gap_finding(gap: dict[str, Any], billed_codes: dict[str, str]) -> Finding:
    detail = {
        "recommendation": gap.get("recommendation"),
        "suggested_text": gap.get("suggestedText"),
        "billed_code": _billed_code(gap, billed_codes),
    }
    return Finding(
        "cdi_gap",
        gap["id"],
        "info",
        gap["finding"],
        gap.get("rationale") or gap.get("recommendation", ""),
        gap.get("replacesIcdCode") or None,
        gap.get("suggestedIcdCode") or None,
        tuple(filter(None, [gap.get("currentDocumentation")])),
        gap.get("priority"),
        detail,
        "keep",
    )


def _query_finding(query: dict[str, Any], billed_codes: dict[str, str]) -> Finding:
    detail = {
        "options": query.get("options") or [],
        "section": query.get("targetSection") or None,
        "suggested_text": query.get("suggestedText"),
        "billed_code": _billed_code(query, billed_codes),
    }
    evidence = tuple(query.get("evidence") or [])
    return Finding(
        "cdi_query",
        query["id"],
        "ask",
        query["query"],
        query.get("reason", ""),
        None,
        None,
        evidence,
        None,
        detail,
        "ask",
    )


def _billed_code(item: dict[str, Any], billed_codes: dict[str, str]) -> str | None:
    named = str(item.get("billedCode") or "").strip().upper()
    return billed_codes.get(named)


def audit_findings(audit: dict[str, Any] | None) -> list[Finding]:
    if not audit:
        return []
    risks = [
        Finding(
            "audit_risk",
            risk["id"],
            "info",
            risk["risk"],
            risk.get("recommendation", ""),
            severity=risk.get("severity"),
            default_choice="keep",
        )
        for risk in audit.get("riskAreas", [])
    ]
    notes = [
        Finding(
            "audit_finding",
            finding.get("id") or f"finding:{index}",
            "info",
            finding.get("title", ""),
            finding.get("detail", ""),
            severity=finding.get("severity"),
            default_choice="keep",
        )
        for index, finding in enumerate(audit.get("findings", []))
    ]
    return risks + notes


def mips_findings(mips: dict[str, Any] | None) -> list[Finding]:
    if not mips:
        return []
    if mips.get("noSpecificationFor"):
        return [_no_specification(mips["noSpecificationFor"])]
    return [
        Finding(
            "mips",
            f"mips:{measure.get('mipsId')}",
            "info",
            measure.get("measureName", ""),
            measure.get("eligibilityRationale", ""),
            default_choice="keep",
            detail={key: measure.get(key) for key in MIPS_DETAIL_KEYS},
        )
        for measure in mips.get("eligibleMeasures", [])
    ]


def _no_specification(year: int) -> Finding:
    return Finding(
        "mips",
        "mips:no_specification",
        "info",
        f"No CMS specification loaded for {year}",
        NO_SPECIFICATION_REASON.format(loaded=PERFORMANCE_YEAR),
        default_choice="keep",
        detail={"no_specification_for": year},
    )


def section_data(section: BaseModel | dict[str, Any] | None) -> dict[str, Any] | None:
    if isinstance(section, BaseModel):
        return section.model_dump()
    return section
