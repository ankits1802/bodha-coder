from app.ai.cdi import CDIGapScanOutput
from app.codes.billing_codes import Code
from app.services.section_findings import cdi_findings


def test_a_cdi_item_keeps_the_billed_code_it_bears_on_only_when_that_code_was_billed():
    scan = CDIGapScanOutput.model_validate(
        {
            "specificityGaps": [
                {
                    "id": "cdigap-1",
                    "finding": "Diabetes without complications named",
                    "priority": "Medium",
                    "billedCode": "e11.9",
                },
            ],
            "codeLinkingOpportunities": [],
            "queryRecommendations": [
                {
                    "id": "cdiq-1",
                    "query": "Please clarify which medications were managed.",
                    "reason": "Plan.",
                    "options": ["Other"],
                    "billedCode": "99309",
                },
                {
                    "id": "cdiq-2",
                    "query": "Please clarify the CKD stage.",
                    "reason": "Stage.",
                    "options": ["Other"],
                    "billedCode": "99310",
                },
            ],
            "overallCDIScore": 60,
            "summaryGuidance": "Name the medications managed.",
        }
    )
    billed = (Code("99309", "CPT"), Code("E11.9", "ICD-10"))
    found = {item.key: item.detail["billed_code"] for item in cdi_findings(scan.model_dump(), billed)}
    assert found == {"cdigap-1": "E11.9", "cdiq-1": "99309", "cdiq-2": None}
