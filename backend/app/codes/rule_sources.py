from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from types import MappingProxyType

from app.codes.em import MDM_LEVELS
from app.codes.mdm import ELEMENT_NAMES, ELEMENTS

__all__ = [
    "AMA_EM",
    "CMS_CLAIMS_CH12",
    "ICD_GUIDELINES",
    "MLN_EM_GUIDE",
    "NCCI_MANUAL",
    "RULE_SOURCES",
    "RuleSource",
    "UnknownRule",
    "mdm_rule",
    "rule_source",
]

AMA_EM = "AMA CPT Evaluation and Management (E/M) Services Guidelines, 2023"
ICD_GUIDELINES = "ICD-10-CM Official Guidelines for Coding and Reporting"
CMS_CLAIMS_CH12 = "Medicare Claims Processing Manual, Chapter 12"
NCCI_MANUAL = "Medicare NCCI Policy Manual"
MLN_EM_GUIDE = "MLN006764 Evaluation and Management Services Guide"
CDC_ICD = "CDC NCHS ICD-10-CM code files"
CMS_PFS = "CMS Physician Fee Schedule relative value files"
CMS_HCPCS = "CMS HCPCS quarterly update"
PRACTICE_SETUP = "The practice's coding rules in Setup"

AMA_EM_URL = "https://www.ama-assn.org/practice-management/cpt/cpt-evaluation-and-management"
ICD_GUIDELINES_URL = "https://www.cms.gov/medicare/coding-billing/icd-10-codes"
CDC_ICD_URL = "https://www.cdc.gov/nchs/icd/icd-10-cm/index.html"
CMS_CLAIMS_CH12_URL = "https://www.cms.gov/regulations-and-guidance/guidance/manuals/downloads/clm104c12.pdf"
NCCI_MANUAL_URL = "https://www.cms.gov/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/medicare-ncci-policy-manual"
MLN_EM_GUIDE_URL = "https://www.cms.gov/files/document/mln006764-evaluation-management-services.pdf"
CMS_PFS_URL = "https://www.cms.gov/medicare/payment/fee-schedules/physician/pfs-relative-value-files"
CMS_HCPCS_URL = "https://www.cms.gov/medicare/coding-billing/healthcare-common-procedure-system/quarterly-update"


class UnknownRule(KeyError):
    pass


@dataclass(frozen=True)
class RuleSource:
    id: str
    title: str
    source: str
    section: str
    url: str

    def as_json(self) -> dict[str, str]:
        return asdict(self)


def mdm_rule(element: str, level: str) -> str:
    return f"mdm.{element}.{level.lower()}"


def rule_source(rule_id: str) -> RuleSource:
    found = RULE_SOURCES.get(rule_id)
    if found is None:
        raise UnknownRule(rule_id)
    return found


def _mdm_rows() -> list[RuleSource]:
    return [
        RuleSource(
            mdm_rule(element, level),
            f"{ELEMENT_NAMES[element]}: {level}",
            AMA_EM,
            f"Table 1, Levels of Medical Decision Making: {ELEMENT_NAMES[element]}, {level}",
            AMA_EM_URL,
        )
        for element in ELEMENTS
        for level in MDM_LEVELS
    ]


_FIXED = (
    RuleSource("mdm.two_of_three", "The MDM level is met by 2 of its 3 elements", AMA_EM, "Levels of MDM", AMA_EM_URL),
    RuleSource("em.time", "Total time on the date of the encounter", AMA_EM, "Guidelines for time", AMA_EM_URL),
    RuleSource(
        "em.nursing_facility",
        "Nursing facility services by MDM or total time",
        CMS_CLAIMS_CH12,
        "§30.6.13 Nursing facility visits",
        CMS_CLAIMS_CH12_URL,
    ),
    RuleSource(
        "em.medical_necessity",
        "Medical necessity is the overarching criterion for the level billed",
        CMS_CLAIMS_CH12,
        "§30.6.1 Selection of level of E/M service",
        CMS_CLAIMS_CH12_URL,
    ),
    RuleSource("em.guide", "Documenting MDM and time", MLN_EM_GUIDE, "Medical decision making", MLN_EM_GUIDE_URL),
    RuleSource(
        "icd.coexisting",
        "Code documented conditions that coexist and affect care at the encounter",
        ICD_GUIDELINES,
        "Section IV.J",
        ICD_GUIDELINES_URL,
    ),
    RuleSource(
        "icd.chronic",
        "Chronic diseases treated on an ongoing basis",
        ICD_GUIDELINES,
        "Section IV.I",
        ICD_GUIDELINES_URL,
    ),
    RuleSource(
        "icd.uncertain", "Uncertain diagnoses are not coded", ICD_GUIDELINES, "Section IV.H", ICD_GUIDELINES_URL
    ),
    RuleSource(
        "icd.specificity", "Code to the highest level of detail", ICD_GUIDELINES, "Section I.B.2", ICD_GUIDELINES_URL
    ),
    RuleSource("icd.release", "Valid code for the date of service", CDC_ICD, "ICD-10-CM tabular list", CDC_ICD_URL),
    RuleSource(
        "modifier.25",
        "Significant, separately identifiable E/M service on the day of a procedure",
        CMS_CLAIMS_CH12,
        "§30.6.6 E/M services in the global period of surgery",
        CMS_CLAIMS_CH12_URL,
    ),
    RuleSource(
        "modifier.telehealth",
        "Telehealth visits carry the modifier of how they were held",
        CMS_CLAIMS_CH12,
        "§190 Medicare payment for telehealth services",
        CMS_CLAIMS_CH12_URL,
    ),
    RuleSource(
        "modifier.distinct",
        "A distinct procedural service on the same day",
        NCCI_MANUAL,
        "Chapter I, Section E: Modifiers and modifier indicators",
        NCCI_MANUAL_URL,
    ),
    RuleSource(
        "addon.prolonged", "Prolonged services by total time", MLN_EM_GUIDE, "Prolonged services", MLN_EM_GUIDE_URL
    ),
    RuleSource(
        "addon.complexity",
        "Visit complexity add-on (G2211)",
        MLN_EM_GUIDE,
        "Office and outpatient visit complexity add-on",
        MLN_EM_GUIDE_URL,
    ),
    RuleSource("addon.documented", "An add-on code needs its documented trigger", AMA_EM, "Add-on codes", AMA_EM_URL),
    RuleSource("cpt.fee_schedule", "Code on the CMS fee schedule list", CMS_PFS, "Relative value files", CMS_PFS_URL),
    RuleSource("cpt.code_set", "A CMS code for the date of service", CMS_HCPCS, "Alpha-numeric file", CMS_HCPCS_URL),
    RuleSource("cpt.bundling", "Correct coding of services billed together", NCCI_MANUAL, "Chapter I", NCCI_MANUAL_URL),
    RuleSource("practice.listed", "A code the practice lists for checking", PRACTICE_SETUP, "Common codes", ""),
)

RULE_SOURCES: Mapping[str, RuleSource] = MappingProxyType({rule.id: rule for rule in (*_mdm_rows(), *_FIXED)})
