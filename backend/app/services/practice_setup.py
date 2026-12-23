from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.messenger import Messenger
from app.codes.npi import is_valid_npi
from app.core.deps import Actor
from app.core.errors import Invalid, NotFound
from app.core.plurals import counted
from app.core.roles import PRACTICE_ROLES
from app.models import (
    ACCESS_LOG_MAX_YEARS,
    ACCESS_LOG_MIN_YEARS,
    DEFAULT_CHECKS,
    PlaceOfService,
    Practice,
    Provider,
)
from app.models.tables import FIRST_NAME_LENGTH, LAST_NAME_LENGTH, NAME_SUFFIX_LENGTH
from app.services.audit_log import record_access, record_activity
from app.services.auto_assignment import SETUP_KEY as AUTO_ASSIGN_KEY
from app.services.auto_assignment import (
    auto_assign_detail,
    auto_assign_settings,
    checked_auto_assign,
    stored_auto_assign,
)
from app.services.billing_profile import (
    OPTIONAL_DETAIL_FIELDS,
    PRACTICE_DETAIL_FIELDS,
    PRACTICE_DETAILS,
    validated_practice_details,
)
from app.services.coding_conventions import counts_practice_coders, set_practice_coders
from app.services.first_run import CHECKS_REVIEWED, SECURITY_REVIEWED, first_run_view, mark_first_run
from app.services.payers import has_active_payer, payer_list, require_active_payer
from app.services.plan_limits import ensure_provider_room
from app.services.preset_copies import sync_presets
from app.services.provider_channels import CHANNELS, CONTACT_FIELDS, EMAIL, TEXT, usable_channel
from app.services.provider_contacts import ContactChange, apply_contact_change, contact_change, tell_old_contacts
from app.services.provider_details import DETAIL_FIELDS, validated_details
from app.services.provider_messages import lock_provider
from app.services.provider_removal import end_provider_access
from app.services.service_tiers import refuse_out_of_tier
from app.services.specialty_rules import lists_on

SECURITY_CHANGED = "security changed"
SETUP_SECTIONS: dict[str, tuple[str, ...]] = {
    PRACTICE_DETAILS: PRACTICE_DETAIL_FIELDS,
    "payers": ("clearinghouse", "eft_era_status"),
    "payments": ("fee_schedule", "payment_posting", "write_off_rules"),
    "coding_rules": ("common_codes", "modifier_rules", "coding_preferences"),
    "charge_capture": ("charge_route", "turnaround", "reconciliation"),
    "documentation_rules": ("signature_policy", "time_documentation", "medical_necessity"),
    "compliance": ("baa_on_file", "addendum_policy", "audit_response", "compliance_contact"),
    "reports": ("kpis", "report_recipients"),
    "contacts": ("front_desk", "clinical_lead", "escalation_contact"),
    "patient_registration": ("eligibility_checks", "consent_forms"),
    "software": ("ehr", "practice_management"),
}
PROVIDER_FIELDS = ("name", "credential", "specialty", "npi", "place_code", "email", "phone", "channel")
NAME_PARTS = {
    "last_name": ("last name", LAST_NAME_LENGTH),
    "first_name": ("first name", FIRST_NAME_LENGTH),
    "name_suffix": ("suffix", NAME_SUFFIX_LENGTH),
}
CREDENTIALS = ("MD", "DO", "NP", "PA", "CNS", "CNM")
IDLE_MINUTES_CHOICES = (15, 30, 60, 240, 480, 1440, 10_080)
ACCESS_LOG_YEARS = range(ACCESS_LOG_MIN_YEARS, ACCESS_LOG_MAX_YEARS + 1)
NO_CONTACT = "questions need an email or phone to be sent to"
OPTIONAL_FIELDS = {PRACTICE_DETAILS: OPTIONAL_DETAIL_FIELDS}


def section_complete(values: dict[str, Any], fields: tuple[str, ...]) -> bool:
    return all(str(values.get(field, "")).strip() for field in fields)


async def setup_overview(db: AsyncSession, practice: Practice) -> dict[str, Any]:
    providers = (
        await db.scalars(select(Provider).where(Provider.practice_id == practice.id, Provider.active.is_(True)))
    ).all()
    sections = {key: _section_view(practice, key, fields) for key, fields in SETUP_SECTIONS.items()}
    sections["providers"] = {
        "fields": [],
        "optional": [],
        "values": {},
        "complete": bool(providers) and all(p.npi for p in providers),
    }
    return {
        "sections": sections,
        "complete": sum(1 for item in sections.values() if item["complete"]),
        "total": len(sections),
        "checks": practice_checks(practice),
        "missing_npi": sum(1 for p in providers if not p.npi),
        "payers": payer_list(practice),
        "specialty_lists": lists_on(practice.id),
        "first_run": first_run_view(practice),
    }


def _section_view(practice: Practice, key: str, fields: tuple[str, ...]) -> dict[str, Any]:
    stored = practice.setup.get(key, {})
    required = tuple(field for field in fields if field not in OPTIONAL_FIELDS.get(key, ()))
    complete = section_complete(stored, required) and (key != "payers" or has_active_payer(practice))
    return {
        "fields": list(fields),
        "optional": list(OPTIONAL_FIELDS.get(key, ())),
        "values": {field: stored.get(field, "") for field in fields},
        "complete": complete,
    }


async def save_section(db: AsyncSession, actor: Actor, key: str, values: dict[str, str]) -> None:
    fields = SETUP_SECTIONS.get(key)
    if fields is None:
        raise NotFound("setup section not found")
    unknown = set(values) - set(fields)
    if unknown:
        raise Invalid(f"unknown fields: {', '.join(sorted(unknown))}")
    practice = actor.practice
    if practice is None:
        raise NotFound("practice not found")
    kept = practice.setup.get(key, {})
    cleaned = validated_practice_details(values) if key == PRACTICE_DETAILS else values
    practice.setup = {**practice.setup, key: {**kept, **{field: cleaned.get(field, "").strip() for field in fields}}}
    record_activity(db, actor, "setup saved", practice_id=practice.id, detail=key)
    await db.commit()


def practice_checks(practice: Practice) -> dict[str, bool]:
    return {**DEFAULT_CHECKS, **practice.checks}


def checked_checks(practice: Practice, checks: dict[str, bool]) -> dict[str, bool]:
    if set(checks) != set(DEFAULT_CHECKS):
        raise Invalid(f"checks must be exactly: {', '.join(DEFAULT_CHECKS)}")
    if checks["hcc"] and not checks["icd"]:
        raise Invalid("risk adjustment needs the diagnosis check")
    refuse_out_of_tier(practice, checks)
    return dict(checks)


async def save_checks(db: AsyncSession, actor: Actor, checks: dict[str, bool]) -> None:
    practice = actor.practice
    if practice is None:
        raise NotFound("practice not found")
    practice.checks = checked_checks(practice, checks)
    mark_first_run(practice, CHECKS_REVIEWED)
    record_activity(
        db, actor, "checks changed", practice_id=practice.id, detail=", ".join(k for k, on in checks.items() if on)
    )
    await db.commit()


async def save_security(
    db: AsyncSession, actor: Actor, *, mfa_roles: list[str], idle_minutes: int, access_log_years: int | None
) -> None:
    if not set(mfa_roles) <= set(PRACTICE_ROLES) or idle_minutes not in IDLE_MINUTES_CHOICES:
        raise Invalid("choose roles and an inactivity limit from the list")
    if access_log_years is not None and access_log_years not in ACCESS_LOG_YEARS:
        raise Invalid(f"keep the access log for {ACCESS_LOG_MIN_YEARS} to {ACCESS_LOG_MAX_YEARS} years")
    practice = actor.practice
    if practice is None:
        raise NotFound("practice not found")
    practice.mfa_roles, practice.idle_minutes = sorted(set(mfa_roles)), idle_minutes
    practice.access_log_years = access_log_years or practice.access_log_years
    mark_first_run(practice, SECURITY_REVIEWED)
    detail = (
        f"two-step: {', '.join(practice.mfa_roles) or 'none'}; sign-out {idle_minutes} min; "
        f"access log kept {practice.access_log_years} years"
    )
    record_activity(db, actor, SECURITY_CHANGED, practice_id=practice.id, detail=detail)
    record_access(db, actor, SECURITY_CHANGED, detail=detail)
    await db.commit()


@dataclass(frozen=True)
class ReviewSettingValues:
    ask_raise_approval: bool
    ask_lower_acceptance: bool
    sample_percent_correct: int
    sample_percent_lower: int
    sample_pass_percent: int
    auto_assign: bool
    auto_assign_coders: list[str]
    practice_coder_conventions: bool = True


def review_settings(practice: Practice) -> dict[str, Any]:
    assigning = auto_assign_settings(practice)
    return {
        "ask_raise_approval": practice.ask_raise_approval,
        "ask_lower_acceptance": practice.ask_lower_acceptance,
        "sample_percent_correct": practice.sample_percent_correct,
        "sample_percent_lower": practice.sample_percent_lower,
        "sample_pass_percent": practice.sample_pass_percent,
        "practice_coder_conventions": counts_practice_coders(practice),
        "auto_assign": assigning.on,
        "auto_assign_coders": list(assigning.coders),
    }


async def save_review_settings(db: AsyncSession, actor: Actor, values: ReviewSettingValues) -> dict[str, Any]:
    practice = actor.own_practice
    assigning = await checked_auto_assign(db, practice.id, on=values.auto_assign, coders=values.auto_assign_coders)
    practice.ask_raise_approval = values.ask_raise_approval
    practice.ask_lower_acceptance = values.ask_lower_acceptance
    practice.sample_percent_correct = values.sample_percent_correct
    practice.sample_percent_lower = values.sample_percent_lower
    practice.sample_pass_percent = values.sample_pass_percent
    set_practice_coders(practice, values.practice_coder_conventions)
    practice.setup = {**practice.setup, AUTO_ASSIGN_KEY: stored_auto_assign(assigning)}
    saved = review_settings(practice)
    detail = (
        f"ask provider for a higher level {'on' if saved['ask_raise_approval'] else 'off'}; "
        f"for a lower level {'on' if saved['ask_lower_acceptance'] else 'off'}; "
        f"sample {saved['sample_percent_correct']}% level correct, {saved['sample_percent_lower']}% billed lower, "
        f"pass at {saved['sample_pass_percent']}%; "
        f"practice coders' conventions {'on' if saved['practice_coder_conventions'] else 'off'}; "
        f"{auto_assign_detail(assigning)}"
    )
    record_activity(db, actor, "review settings changed", practice_id=practice.id, detail=detail)
    await db.commit()
    return saved


async def validated_provider(db: AsyncSession, values: dict[str, Any]) -> dict[str, Any]:
    clean = {field: (str(values.get(field) or "").strip() or None) for field in PROVIDER_FIELDS}
    if not clean["name"] or clean["credential"] not in CREDENTIALS:
        raise Invalid(f"each provider needs a name and a credential ({', '.join(CREDENTIALS)})")
    if clean["npi"] and not is_valid_npi(clean["npi"]):
        raise Invalid(f"{clean['npi']} is not a valid NPI")
    if clean["place_code"] and await db.get(PlaceOfService, clean["place_code"]) is None:
        raise Invalid(f"unknown place of service {clean['place_code']}")
    preferred = clean["channel"] or (TEXT if clean["phone"] and not clean["email"] else EMAIL)
    if preferred not in CHANNELS:
        raise Invalid(NO_CONTACT)
    clean["channel"] = usable_channel(preferred, name=clean["name"], email=clean["email"])
    if not clean[CONTACT_FIELDS[clean["channel"]]]:
        raise Invalid(NO_CONTACT)
    return clean


def _name_parts(values: dict[str, Any]) -> dict[str, str | None]:
    given = {part: str(values[part]).strip() or None for part in NAME_PARTS if values.get(part) is not None}
    for part, value in given.items():
        words, length = NAME_PARTS[part]
        if value is not None and len(value) > length:
            raise Invalid(f"a {words} can be at most {length} characters")
    return given


async def save_provider(
    db: AsyncSession, messenger: Messenger, actor: Actor, values: dict[str, Any], *, provider_id: str | None
) -> Provider:
    clean = {**await validated_provider(db, values), **_name_parts(values), "active": bool(values.get("active", True))}
    clean["payer"] = _usual_payer(actor.own_practice, values.get("payer"))
    if values.get("details") is not None:
        clean["details"] = validated_details(values["details"])
    provider = await _provider_to_save(db, actor, provider_id)
    specialty = provider.specialty
    change = _contact_change(provider, clean) if provider_id is not None else ContactChange()
    if clean["active"] and not provider.active:
        await ensure_provider_room(db, actor.own_practice, 1)
    if provider.active and not clean["active"]:
        await end_provider_access(db, actor, provider)
    await apply_contact_change(db, actor, provider, change)
    for field, value in clean.items():
        setattr(provider, field, value)
    db.add(provider)
    if provider_id is not None and provider.specialty != specialty:
        await db.flush()
        await sync_presets(db, actor.practice_id, [provider.id], actor.user.id)
    record_activity(db, actor, "provider saved", practice_id=actor.practice_id, detail=clean["name"] or "")
    practice_name = actor.own_practice.name
    await db.commit()
    await tell_old_contacts(db, messenger, practice_id=actor.practice_id, practice_name=practice_name, change=change)
    return provider


def _contact_change(provider: Provider, clean: dict[str, Any]) -> ContactChange:
    return contact_change(provider, clean["email"], clean["phone"], clean["channel"])


def _usual_payer(practice: Practice, chosen: Any) -> str | None:
    payer_key = str(chosen or "").strip() or None
    if payer_key is not None:
        require_active_payer(practice, payer_key)
    return payer_key


async def _provider_to_save(db: AsyncSession, actor: Actor, provider_id: str | None) -> Provider:
    if provider_id is None:
        return Provider(practice_id=actor.practice_id, details={}, active=False)
    await lock_provider(db, provider_id)
    provider = await db.get(Provider, provider_id, with_for_update=True)
    if provider is None or provider.practice_id != actor.practice_id or provider.removed_at is not None:
        raise NotFound("provider not found")
    return provider


async def import_providers(db: AsyncSession, actor: Actor, csv_text: str) -> int:
    rows = list(csv.DictReader(io.StringIO(csv_text)))
    cleaned = []
    for number, row in enumerate(rows, start=2):
        values = {key.strip().lower(): value for key, value in row.items() if key}
        try:
            details = validated_details({field: values[field] for field in DETAIL_FIELDS if field in values})
            cleaned.append({**await validated_provider(db, values), **_name_parts(values), "details": details})
        except Invalid as error:
            raise Invalid(f"row {number}: {error.message}") from error
    await ensure_provider_room(db, actor.own_practice, len(cleaned))
    for values in cleaned:
        db.add(Provider(practice_id=actor.practice_id, **values))
    record_activity(
        db, actor, "providers imported", practice_id=actor.practice_id, detail=counted(len(cleaned), "provider")
    )
    await db.commit()
    return len(cleaned)
