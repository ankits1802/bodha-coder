from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.calendar import today_in, zone_named
from app.core.db import SessionFactory
from app.models import Practice as PracticeRow
from app.services.daily_rounds import DRAW_TIME, DRAW_WINDOW
from tests.e2e_seed.accounts import Account, accept_invite, practice_caller
from tests.e2e_seed.api import Api, Caller, SeedFailed

__all__ = [
    "HQ_TOUR",
    "PLAN",
    "PRACTICE_TOUR",
    "VARGA_NPI",
    "Practice",
    "Provider",
    "add_payer",
    "add_practice_for",
    "add_provider",
    "away_from_daily_draw",
    "create_practice",
    "end_plan",
    "invite",
    "send_invite",
    "skip_tour",
    "turn_audit_off",
    "zone_away_from_daily_draw",
]

PLAN = "per_chart"
SEATS = 10
TIME_ZONE = "America/Chicago"
FAR_ZONE = "Asia/Shanghai"
DRAW_MARGIN = timedelta(hours=2)
AUDIT_CHECK = "audit"
PRACTICE_TOUR = "practice"
HQ_TOUR = "hq"
VARGA_NPI = "1234567893"


@dataclass(frozen=True)
class Practice:
    id: str
    name: str
    admin: Account


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    npi: str
    email: str

    def view(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "npi": self.npi, "email": self.email}


async def create_practice(api: Api, hq: Caller, *, name: str, admin_name: str, admin_email: str) -> Practice:
    body = {"name": name, "admin_name": admin_name, "admin_email": admin_email, "plan": PLAN, "seats": SEATS}
    created = await api.send(hq, "POST", "/api/hq/practices", json={**body, "time_zone": TIME_ZONE})
    admin = await accept_invite(api, name=admin_name, email=admin_email, role="admin")
    await _without_level_steps(created["id"])
    return Practice(created["id"], name, admin)


async def add_practice_for(api: Api, hq: Caller, *, name: str, admin: Account) -> Practice:
    body = {"name": name, "admin_name": admin.name, "admin_email": admin.email, "plan": PLAN, "seats": SEATS}
    created = await api.send(hq, "POST", "/api/hq/practices", json={**body, "time_zone": TIME_ZONE})
    await _without_level_steps(created["id"])
    return Practice(created["id"], name, admin)


async def send_invite(api: Api, practice: Practice, *, name: str, email: str, role: str) -> None:
    admin = await practice_caller(practice.admin, practice.id)
    await api.send(admin, "POST", "/api/team", json={"name": name, "email": email, "role": role})


async def invite(api: Api, practice: Practice, *, name: str, email: str, role: str) -> Account:
    await send_invite(api, practice, name=name, email=email, role=role)
    return await accept_invite(api, name=name, email=email, role=role)


async def add_provider(api: Api, practice: Practice, *, name: str, npi: str, email: str) -> Provider:
    admin = await practice_caller(practice.admin, practice.id)
    body = {"name": name, "credential": "MD", "specialty": "Internal medicine", "npi": npi, "place_code": "11"}
    created = await api.send(admin, "POST", "/api/providers", json={**body, "email": email, "channel": "email"})
    return Provider(created["id"], name, npi, email)


async def add_payer(api: Api, practice: Practice, *, name: str, payer_id: str, plan_type: str) -> None:
    admin = await practice_caller(practice.admin, practice.id)
    await api.send(
        admin, "POST", "/api/practice/payers", json={"name": name, "payer_id": payer_id, "plan_type": plan_type}
    )


async def skip_tour(api: Api, caller: Caller, *, tour: str, version: int) -> None:
    await api.send(caller, "PUT", f"/api/account/tours/{tour}", json={"version": version, "outcome": "skipped"})


async def end_plan(practice: Practice) -> None:
    async with SessionFactory() as db:
        row = await db.get_one(PracticeRow, practice.id)
        row.renews_on = today_in(zone_named(row.time_zone)) - timedelta(days=1)
        await db.commit()


async def turn_audit_off(api: Api, practice: Practice) -> None:
    admin = await practice_caller(practice.admin, practice.id)
    setup = await api.send(admin, "GET", "/api/practice/setup")
    checks = {**setup["checks"], AUDIT_CHECK: False}
    await api.send(admin, "PUT", "/api/practice/checks", json={"checks": checks})


def zone_away_from_daily_draw(now: datetime) -> str:
    for name in (TIME_ZONE, FAR_ZONE):
        local = now.astimezone(zone_named(name))
        draw_at = datetime.combine(local.date(), DRAW_TIME, local.tzinfo)
        if not draw_at - DRAW_MARGIN <= local < draw_at + DRAW_WINDOW + DRAW_MARGIN:
            return name
    raise SeedFailed("no time zone is far enough from the daily round draw")


async def away_from_daily_draw(practice: Practice) -> None:
    async with SessionFactory() as db:
        row = await db.get_one(PracticeRow, practice.id)
        row.time_zone = zone_away_from_daily_draw(datetime.now(UTC))
        await db.commit()


async def _without_level_steps(practice_id: str) -> None:
    async with SessionFactory() as db:
        practice = await db.get_one(PracticeRow, practice_id)
        practice.ask_lower_acceptance = False
        await db.commit()
