from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Any, Literal, Protocol, get_args

from pydantic import BaseModel, Field, WithJsonSchema, field_validator
from pydantic.json_schema import SkipJsonSchema

from app.ai.audit import AuditChecklistOutput
from app.ai.cdi import CDIGapScanOutput
from app.ai.choices import matched_choice
from app.ai.hcc import HccReview
from app.ai.mips import MipsReview
from app.codes.billing_codes import procedure_codes_named
from app.codes.mdm import DATA_KINDS, DRUG_DECISION_WORDS, DRUG_DECISIONS, PROBLEM_CATEGORIES, RISK_KINDS
from app.codes.mips_scope import MipsScope
from app.codes.payer_rules import Payer

Section = Literal["em", "diagnoses", "code_review", "cdi", "audit", "mips", "hcc"]
Setting = Literal["office", "nursing_facility", "inpatient", "emergency", "home", "telehealth"]
DiagnosisStatus = Literal["supported", "needs_specificity", "suspected", "unsupported"]
Verdict = Literal["keep", "lower", "raise", "replace", "remove"]
MdmLevel = Literal["Straightforward", "Low", "Moderate", "High"]
EvidenceElement = Literal["problems", "data", "risk", "time"]
MeatElementName = Literal["monitor", "evaluate", "assess", "treat"]
MeatState = Literal["met", "not_found", "no"]
VisitTypeSource = Literal["person", "billed_code", "setting"]
MEAT_ELEMENT_NAMES: tuple[MeatElementName, ...] = get_args(MeatElementName)
PERSON_SOURCE: VisitTypeSource = "person"
BILLED_SOURCE: VisitTypeSource = "billed_code"
SETTING_SOURCE: VisitTypeSource = "setting"


@dataclass(frozen=True)
class BilledCode:
    code: str
    type: Literal["CPT", "ICD-10"]
    modifiers: tuple[str, ...] = ()
    units: int = 1


@dataclass(frozen=True)
class PdfLayer:
    pages: tuple[str, ...]
    scanned: tuple[int, ...] = ()

    @property
    def text(self) -> str:
        return "\n".join(self.pages).strip()


@dataclass(frozen=True)
class PracticeRules:
    common_codes: str = ""
    modifier_rules: str = ""
    coding_preferences: str = ""
    documentation: tuple[tuple[str, str], ...] = ()
    specialty_codes: tuple[str, ...] = ()

    @property
    def listed_codes(self) -> frozenset[str]:
        return procedure_codes_named(self.common_codes) | frozenset(self.specialty_codes)


@dataclass(frozen=True)
class RuleQuestion:
    id: str
    question: str


@dataclass(frozen=True)
class ReviewInputs:
    sections: frozenset[Section]
    setting: Setting
    place_of_service: str
    visit_type: str
    service_date: date
    billed_codes: tuple[BilledCode, ...]
    visit_type_source: VisitTypeSource = SETTING_SOURCE
    note_text: str | None = None
    pdf: bytes | None = None
    mips_scope: MipsScope | None = None
    payer: Payer | None = None
    practice_rules: PracticeRules | None = None
    pdf_layer: PdfLayer | None = None
    rule_questions: tuple[RuleQuestion, ...] = ()


@dataclass(frozen=True)
class ModelReply:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    temperature: float | None = None
    schema_applied: bool | None = None
    seed: int | None = None
    thinking_budget: int | None = None
    max_output_tokens: int | None = None


@dataclass(frozen=True)
class ModelRequest:
    prompt: str
    schema: dict[str, Any] | None
    system: str | None


class ModelClient(Protocol):
    async def generate(
        self,
        prompt: str,
        *,
        schema: dict[str, Any] | None,
        pdf: bytes | None = None,
        system: str | None = None,
    ) -> ModelReply: ...


def _choice_of(options: tuple[str, ...]) -> Any:
    return Annotated[str, WithJsonSchema({"type": "string", "enum": list(options)})]


def _choice_or_null(options: tuple[str, ...]) -> Any:
    return Annotated[str, WithJsonSchema({"anyOf": [{"type": "string", "enum": list(options)}, {"type": "null"}]})]


def _without_default(schema: dict[str, Any]) -> None:
    schema.pop("default")


class ProblemEvidence(BaseModel):
    name: str = ""
    category: _choice_of(PROBLEM_CATEGORIES)
    status: str = ""
    assessment_quote: str = ""
    plan_quote: str = ""
    assessment_line: SkipJsonSchema[str | None] = None
    listed_only: SkipJsonSchema[bool] = False

    @field_validator("category", mode="before")
    @classmethod
    def _known_category(cls, value: Any) -> Any:
        return matched_choice(value, PROBLEM_CATEGORIES)


class DataEvidence(BaseModel):
    kind: _choice_of(DATA_KINDS)
    item: str = ""
    source: str = ""
    quote: str = ""
    reason_quote: str = ""

    @field_validator("kind", mode="before")
    @classmethod
    def _known_kind(cls, value: Any) -> Any:
        return matched_choice(value, DATA_KINDS)


class RiskEvidence(BaseModel):
    kind: _choice_of(RISK_KINDS)
    drug: str = ""
    decision: _choice_or_null(DRUG_DECISIONS) = Field("", json_schema_extra=_without_default)
    effect_quote: str = ""
    quote: str = ""

    @field_validator("kind", mode="before")
    @classmethod
    def _known_kind(cls, value: Any) -> Any:
        return matched_choice(value, RISK_KINDS)

    @field_validator("decision", mode="before")
    @classmethod
    def _known_decision(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return "" if value is None else value
        return DRUG_DECISION_WORDS.get(value.strip().casefold(), value.strip())


class UnverifiedQuote(BaseModel):
    element: EvidenceElement
    item: str = ""
    field: str = ""
    quote: str = ""


class ModifierSuggestion(BaseModel):
    modifier: str
    code: str = ""
    reason: str = ""
    evidence: list[str] = Field(default_factory=list)
    found: SkipJsonSchema[list[str] | None] = None


class AddOnSuggestion(BaseModel):
    code: str
    name: str = ""
    units: int = 1
    reason: str = ""
    evidence: list[str] = Field(default_factory=list)


def _bare_codes_as(field: str, value: Any) -> Any:
    if not isinstance(value, list):
        return value
    return [{field: item} if isinstance(item, str) else item for item in value]


class EmReview(BaseModel):
    code: str
    basis: Literal["MDM", "Time"] = "MDM"
    problems: list[ProblemEvidence] = Field(default_factory=list)
    data: list[DataEvidence] = Field(default_factory=list)
    risk: list[RiskEvidence] = Field(default_factory=list)
    time_minutes: int | None = None
    time_quote: str = ""
    principal_physician_quote: str = ""
    justification: str = ""
    evidence: list[str] = Field(default_factory=list)
    next_level_needs: list[str] = Field(default_factory=list)
    alternative_code: str | None = None
    alternative_reason: str | None = None
    modifiers: list[ModifierSuggestion] = Field(default_factory=list)
    add_on_codes: list[AddOnSuggestion] = Field(default_factory=list)
    unverified: SkipJsonSchema[list[UnverifiedQuote]] = Field(default_factory=list)

    @field_validator("modifiers", mode="before")
    @classmethod
    def _bare_modifiers(cls, value: Any) -> Any:
        return _bare_codes_as("modifier", value)

    @field_validator("principal_physician_quote", mode="before")
    @classmethod
    def _quote_or_blank(cls, value: Any) -> Any:
        return value if isinstance(value, str) else ""

    @field_validator("add_on_codes", mode="before")
    @classmethod
    def _bare_add_ons(cls, value: Any) -> Any:
        return _bare_codes_as("code", value)


class MeatElement(BaseModel):
    present: bool = False
    quote: str = ""
    state: SkipJsonSchema[MeatState | None] = None


class MeatElements(BaseModel):
    monitor: MeatElement = Field(default_factory=MeatElement)
    evaluate: MeatElement = Field(default_factory=MeatElement)
    assess: MeatElement = Field(default_factory=MeatElement)
    treat: MeatElement = Field(default_factory=MeatElement)

    def by_name(self) -> dict[MeatElementName, MeatElement]:
        return {name: getattr(self, name) for name in MEAT_ELEMENT_NAMES}


class DiagnosisFinding(BaseModel):
    name: str
    icd10: str
    meat_elements: MeatElements | SkipJsonSchema[None] = None
    status: DiagnosisStatus
    meat: str = ""
    evidence: list[str] = Field(default_factory=list)
    suggestion: str = ""
    found: SkipJsonSchema[list[str] | None] = None


class CodeVerdict(BaseModel):
    code: str
    verdict: Verdict
    suggested_code: str | None = None
    reason: str
    evidence: list[str] = Field(default_factory=list)


class CodeOpportunity(BaseModel):
    code: str
    name: str = ""
    reason: str = ""
    evidence: list[str] = Field(default_factory=list)


class CodeReview(BaseModel):
    em_reason: str = ""
    items: list[CodeVerdict] = Field(default_factory=list)
    opportunities: list[CodeOpportunity] = Field(default_factory=list)


class PatientFacts(BaseModel):
    name: str | None = None
    age: int | None = None
    sex: str | None = None
    birth_date: Annotated[date | None, WithJsonSchema({"anyOf": [{"type": "string"}, {"type": "null"}]})] = None


class ReviewReport(BaseModel):
    patient: PatientFacts = Field(default_factory=PatientFacts)
    extracted_text: str | None = None
    em: EmReview | None = None
    diagnoses: list[DiagnosisFinding] | None = None
    code_review: CodeReview | None = None
    cdi: CDIGapScanOutput | None = None
    audit: AuditChecklistOutput | None = None
    mips: MipsReview | None = None
    hcc: HccReview | None = None


@dataclass(frozen=True)
class ReviewOutcome:
    report: ReviewReport
    prompt_version: str
    replies: tuple[ModelReply, ...] = field(default_factory=tuple)
    failed_sections: frozenset[Section] = frozenset()
    requests: tuple[ModelRequest, ...] = field(default_factory=tuple)
    pages_not_read: tuple[int, ...] = ()
