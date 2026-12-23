from typing import Literal

from app.api.responses.auth import Checks
from app.api.responses.base import Channel, PlanType, PracticeRole, View
from app.api.responses.review_records import ReviewSettings
from app.codes.x12_codes import CLAIM_FILING_CODES
from app.services.practice_setup import ACCESS_LOG_YEARS, IDLE_MINUTES_CHOICES
from app.services.provider_details import BILLS_UNDER

__all__ = [
    "AccessLogEntry",
    "AccessLogPage",
    "AccessLogPerson",
    "CoderOption",
    "FirstRun",
    "ImportedProviders",
    "IntakeView",
    "MipsChoice",
    "MipsMeasure",
    "MipsOverview",
    "Payer",
    "PayerOption",
    "Place",
    "PracticeMeasureView",
    "PracticeSetup",
    "Provider",
    "ProviderDetails",
    "SecuritySettings",
    "SetupSection",
    "SetupSections",
    "SignInStatus",
    "SpecialtyOption",
]

SignInStatus = Literal["invited", "active", "blocked"]


class SetupSection(View):
    fields: list[str]
    optional: list[str]
    values: dict[str, str]
    complete: bool


class SetupSections(View):
    practice_details: SetupSection
    payers: SetupSection
    payments: SetupSection
    coding_rules: SetupSection
    charge_capture: SetupSection
    documentation_rules: SetupSection
    compliance: SetupSection
    reports: SetupSection
    contacts: SetupSection
    patient_registration: SetupSection
    software: SetupSection
    providers: SetupSection


class SecuritySettings(View):
    mfa_roles: list[PracticeRole]
    idle_minutes: Literal[IDLE_MINUTES_CHOICES]
    access_log_years: Literal[tuple(ACCESS_LOG_YEARS)]


class Payer(View):
    id: str
    name: str
    payer_id: str | None
    plan_type: PlanType
    claim_filing: Literal[CLAIM_FILING_CODES] | None = None
    active: bool


class FirstRun(View):
    checks: bool
    security: bool
    dismissed: bool


class CoderOption(View):
    id: str
    name: str


class PracticeSetup(View):
    sections: SetupSections
    complete: int
    total: int
    checks: Checks
    missing_npi: int
    payers: list[Payer]
    security: SecuritySettings
    review: ReviewSettings
    coders: list[CoderOption]
    first_run: FirstRun
    specialty_lists: bool


class PayerOption(View):
    id: str
    name: str
    plan_type: PlanType | None


class ProviderDetails(View):
    taxonomy_code: str | None
    license_number: str | None
    license_state: str | None
    dea_number: str | None
    bills_under: Literal[BILLS_UNDER] | None
    group_npi: str | None
    supervising_physician: str | None
    signature_on_file: bool


class Provider(View):
    id: str
    name: str
    last_name: str | None
    first_name: str | None
    name_suffix: str | None
    credential: str
    specialty: str | None
    npi: str | None
    place_code: str | None
    email: str | None
    phone: str | None
    channel: Channel
    active: bool
    details: ProviderDetails
    payer: str | None
    sign_in: SignInStatus | None
    sign_in_email: str | None


class ImportedProviders(View):
    imported: int


class ProviderRemoval(View):
    outcome: Literal["removed", "deactivated"]


class Place(View):
    code: str
    name: str


class SpecialtyOption(View):
    name: str
    covers: str


class MipsMeasure(View):
    id: str
    title: str


class PracticeMeasureView(View):
    key: str
    version: int
    name: str
    identifier: str | None
    in_scope: str
    out_of_scope: str | None
    to_meet: str
    met_codes: list[str]
    not_met_codes: list[str]
    changed_at: str


class MipsOverview(View):
    standard: list[MipsMeasure]
    addable: list[MipsMeasure]
    practice: list[PracticeMeasureView]
    measure_ids: list[str]
    uses_standard: bool


class MipsChoice(View):
    measure_ids: list[str]


class AccessLogEntry(View):
    at: str
    actor: str
    actor_kind: Literal["user", "provider", "system"]
    action: str
    note_id: str | None
    detail: str | None
    ip: str | None
    user_agent: str | None


class AccessLogPerson(View):
    id: str
    name: str


class AccessLogPage(View):
    items: list[AccessLogEntry]
    total: int
    offset: int
    page_size: int
    actions: list[str]
    people: list[AccessLogPerson]


class IntakeView(View):
    enabled: bool
    prefix: str
    provider_by_folder: dict[str, str]
    place_code: str | None
    visit_type: str
