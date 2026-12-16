from typing import Literal

from app.adapters.oidc_providers import PROVIDER_NAMES
from app.api.responses.base import Omittable, PracticeRole, SessionRole, View
from app.models import MOTION_CHOICES, ORGANIZATION_ROLES, TEXT_SIZES, THEMES
from app.models.service_tiers import PRACTICE_TIERS

__all__ = [
    "Appearance",
    "CheckTiers",
    "Checks",
    "Invitation",
    "InvitationList",
    "MfaChallenge",
    "MfaEnrolment",
    "OrganizationChoice",
    "PracticeChoice",
    "PracticeSummary",
    "Preferences",
    "RecoveryCodeStatus",
    "RecoveryCodes",
    "IdentityProviderName",
    "SignInProviders",
    "SignUpOptions",
    "SignedIn",
    "SignedInDevice",
    "ServiceTier",
    "User",
]

ServiceTier = Literal[PRACTICE_TIERS]


class Checks(View):
    em: bool
    icd: bool
    cdi: bool
    audit: bool
    mips: bool
    hcc: bool


class CheckTiers(View):
    em: ServiceTier
    icd: ServiceTier
    cdi: ServiceTier
    audit: ServiceTier
    mips: ServiceTier
    hcc: ServiceTier


class PracticeSummary(View):
    id: str
    name: str
    checks: Checks
    service_tier: ServiceTier
    entitled_checks: Checks
    check_tiers: CheckTiers
    can_ask_providers: bool
    can_send_texts: bool
    idle_minutes: int
    time_zone: str
    ask_lower_acceptance: bool
    ask_raise_approval: bool


class PracticeChoice(View):
    id: str
    name: str
    role: PracticeRole


class OrganizationChoice(View):
    id: str
    name: str
    role: Literal[ORGANIZATION_ROLES]


class Invitation(View):
    practice_id: str
    practice_name: str
    role: PracticeRole


class InvitationList(View):
    invitations: list[Invitation]


class User(View):
    id: str
    name: str
    email: str
    role: SessionRole
    billing_only: bool
    practice: PracticeSummary | None
    practices: list[PracticeChoice]
    organizations: Omittable[list[OrganizationChoice]] = None


class SignedIn(View):
    access_token: str
    user: User
    recovery_codes: Omittable[list[str]] = None


class MfaChallenge(View):
    mfa: Literal["setup", "verify"]
    mfa_token: str


class MfaEnrolment(View):
    secret: str
    uri: str
    qr_image: str


IdentityProviderName = Literal[PROVIDER_NAMES]


class SignUpOptions(View):
    enabled: bool
    terms_url: str | None
    baa_url: str | None
    privacy_url: str | None
    test_data_only: bool


class SignInProviders(View):
    providers: list[IdentityProviderName]
    signup: SignUpOptions


class SignedInDevice(View):
    id: str
    created_at: str
    last_used_at: str
    ip: str | None
    user_agent: str | None
    current: bool


class RecoveryCodeStatus(View):
    enabled: bool
    remaining: int


class RecoveryCodes(View):
    codes: list[str]


class Preferences(View):
    notify_digest: bool
    notify_request_updates: bool


class Appearance(View):
    theme: Literal[THEMES]
    text_size: Literal[TEXT_SIZES]
    reduce_motion: Literal[MOTION_CHOICES]
