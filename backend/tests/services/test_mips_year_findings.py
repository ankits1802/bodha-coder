from __future__ import annotations

from app.services.section_findings import mips_findings


def test_a_visit_without_a_loaded_cms_specification_shows_one_finding_saying_so():
    stored = {
        "eligibleMeasures": [],
        "fallbackMessage": "MIPS: no CMS specification is loaded for 2025, so no measure was checked.",
        "noSpecificationFor": 2025,
    }

    [finding] = mips_findings(stored)

    assert (finding.kind, finding.key, finding.action, finding.title) == (
        "mips",
        "mips:no_specification",
        "info",
        "No CMS specification loaded for 2025",
    )
    assert finding.reasoning.startswith("Bodha holds the CMS quality measure specifications for 2026 only")
