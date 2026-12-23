from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.codes.project_rules import DRAFTED_KINDS, checked_params
from app.codes.specialties import SPECIALTIES, Specialty, specialty_keyed, specialty_named
from app.codes.specialty_presets import offered_preset, standing_codes
from app.core.deps import Actor
from app.core.errors import Conflict, Invalid, NotFound
from app.models import Provider, SpecialtyList, new_id, utcnow
from app.models.quality import RULE_SOURCE_LENGTH
from app.services.audit_log import record_access, record_activity
from app.services.preset_copies import sync_presets
from app.services.rule_copies import hold_practice_rules_lock
from app.services.specialty_rules import EDITED, latest_list, lists_on, rules_of_specialty, shipped_rules

__all__ = [
    "MAX_LISTED_CODES",
    "MAX_LISTED_RULES",
    "list_view",
    "refuse_while_off",
    "restore_list",
    "save_list",
    "specialties_view",
]

MAX_LISTED_CODES, MAX_LISTED_RULES = 400, 60
NOT_ON = "codes and rules by specialty are not on for this practice yet"
NO_SPECIALTY = "specialty not found"
NO_PROVIDER = "no provider of this practice has that specialty"
CHANGED_MEANWHILE = "someone changed this list meanwhile; load it again"
UNKNOWN_RULE = "a rule is not in this list any more; load it again"
SAVED, RESTORED = "specialty list saved", "specialty list restored"


def refuse_while_off(actor: Actor) -> None:
    if not lists_on(actor.practice_id):
        raise NotFound(NOT_ON)


async def specialties_view(db: AsyncSession, actor: Actor) -> list[dict[str, Any]]:
    refuse_while_off(actor)
    held = await _providers_by_specialty(db, actor.practice_id)
    rows = await db.scalars(
        select(SpecialtyList)
        .where(SpecialtyList.practice_id == actor.practice_id)
        .order_by(SpecialtyList.revision, SpecialtyList.id)
    )
    latest = {(row.specialty, row.provider_id): row.restored for row in rows.all()}
    edited = {key for (key, _), restored in latest.items() if not restored}
    return [
        {
            "key": specialty.key,
            "name": specialty.name,
            "covers": specialty.covers,
            "edited": specialty.key in edited,
            "providers": len(held.get(specialty.key, [])),
        }
        for specialty in SPECIALTIES
    ]


async def list_view(db: AsyncSession, actor: Actor, key: str, provider_id: str | None) -> dict[str, Any]:
    specialty, providers = await _scope(db, actor, key, provider_id)
    current = await rules_of_specialty(db, actor.practice_id, key, provider_id)
    latest = await latest_list(db, actor.practice_id, key, provider_id)
    labels = {item.code: item.label for item in offered_preset(key, _today()).codes}
    return {
        "key": key,
        "name": specialty.name,
        "state": current.state,
        "revision": latest.revision if latest else 0,
        "provider_id": provider_id,
        "providers": [{"id": provider.id, "name": provider.name} for provider in providers],
        "codes": [{"code": code, "label": labels.get(code)} for code in current.codes],
        "rules": list(current.rules),
    }


async def save_list(
    db: AsyncSession, actor: Actor, key: str, values: Mapping[str, Any], *, provider_id: str | None
) -> dict[str, Any]:
    await _scope(db, actor, key, provider_id)
    await hold_practice_rules_lock(db, actor.practice_id)
    current = await rules_of_specialty(db, actor.practice_id, key, provider_id)
    known = {rule["id"]: rule for rule in (*shipped_rules(key, _today()).rules, *current.rules)}
    codes, rules = _checked_codes(values["codes"]), _checked_rules(values["rules"], known)
    row = SpecialtyList(provider_id=provider_id, restored=False, codes=codes, rules=rules)
    await _keep(db, actor, key, row, revision=values["revision"])
    return await list_view(db, actor, key, provider_id)


async def restore_list(
    db: AsyncSession, actor: Actor, key: str, revision: int, *, provider_id: str | None
) -> dict[str, Any]:
    await _scope(db, actor, key, provider_id)
    await hold_practice_rules_lock(db, actor.practice_id)
    current = await rules_of_specialty(db, actor.practice_id, key, provider_id)
    if current.state == EDITED:
        row = SpecialtyList(provider_id=provider_id, restored=True, codes=[], rules=[])
        await _keep(db, actor, key, row, revision=revision)
    return await list_view(db, actor, key, provider_id)


async def _keep(db: AsyncSession, actor: Actor, key: str, row: SpecialtyList, *, revision: int) -> None:
    latest = await latest_list(db, actor.practice_id, key, row.provider_id)
    before = latest.revision if latest else 0
    if before != revision:
        raise Conflict(CHANGED_MEANWHILE)
    row.practice_id, row.specialty, row.actor_id = actor.practice_id, key, actor.user.id
    row.revision = before + 1
    db.add(row)
    await db.flush()
    held = (await _providers_by_specialty(db, actor.practice_id, active=False)).get(key, [])
    touched = [provider.id for provider in held if row.provider_id in (None, provider.id)]
    await sync_presets(db, actor.practice_id, touched, actor.user.id)
    detail = f"{key}: provider {row.provider_id}" if row.provider_id else key
    action = RESTORED if row.restored else SAVED
    record_activity(db, actor, action, practice_id=actor.practice_id, detail=detail)
    record_access(db, actor, action, detail=detail)
    await db.commit()


async def _scope(
    db: AsyncSession, actor: Actor, key: str, provider_id: str | None
) -> tuple[Specialty, Sequence[Provider]]:
    refuse_while_off(actor)
    specialty = specialty_keyed(key)
    if specialty is None:
        raise NotFound(NO_SPECIALTY)
    providers = (await _providers_by_specialty(db, actor.practice_id)).get(key, [])
    if provider_id is not None and provider_id not in {provider.id for provider in providers}:
        raise NotFound(NO_PROVIDER)
    return specialty, providers


async def _providers_by_specialty(
    db: AsyncSession, practice_id: str, *, active: bool = True
) -> dict[str, list[Provider]]:
    wanted = select(Provider).where(Provider.practice_id == practice_id).order_by(Provider.name, Provider.id)
    rows = await db.scalars(wanted.where(Provider.active.is_(True)) if active else wanted)
    found: dict[str, list[Provider]] = {}
    for provider in rows.all():
        specialty = specialty_named(provider.specialty)
        if specialty is not None:
            found.setdefault(specialty.key, []).append(provider)
    return found


def _checked_codes(codes: Sequence[str]) -> list[str]:
    asked = list(dict.fromkeys(code.strip().upper() for code in codes))
    _refuse_ended(asked)
    return asked


def _refuse_ended(codes: Sequence[str]) -> None:
    ended = [code for code in codes if code not in standing_codes(codes, _today())]
    if ended:
        raise Invalid(f"not current codes: {', '.join(ended)}")


def _checked_rules(asked: Sequence[Mapping[str, Any]], known: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    ids = [rule["id"] for rule in asked if rule["id"] is not None]
    if len(set(ids)) != len(ids) or not set(ids) <= set(known):
        raise Conflict(UNKNOWN_RULE)
    return [_checked_rule(rule, known.get(rule["id"])) for rule in asked]


def _checked_rule(rule: Mapping[str, Any], before: Mapping[str, Any] | None) -> dict[str, Any]:
    if rule["kind"] not in DRAFTED_KINDS or (before is not None and before["kind"] != rule["kind"]):
        raise Invalid("a rule keeps the kind it was made with")
    try:
        params = checked_params(rule["kind"], rule["params"])
    except ValueError as error:
        raise Invalid(str(error)) from error
    _refuse_ended(params.get("codes", []))
    if before is not None:
        return {**before, "params": params}
    said = " ".join((rule["source"] or "").split())[:RULE_SOURCE_LENGTH]
    return {"id": new_id(), "kind": rule["kind"], "params": params, "needs": "", "source": said, "url": None}


def _today() -> date:
    return utcnow().date()
