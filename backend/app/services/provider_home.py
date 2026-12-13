from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import month_bounds, month_of, zone_named
from app.core.deps import ProviderActor
from app.models import VOIDED, AddendumRequest, Note, PlaceOfService, Practice, Provider, utcnow
from app.models.review_rounds import LEVEL_CORRECT
from app.services.audit_guard import outside_audits
from app.services.audit_log import record_provider_access
from app.services.provider_links import open_requests, waiting_requests

__all__ = ["LISTED_MY_NOTES", "HomeRow", "ProviderHome", "level_correct_in_month", "one_per_note", "provider_home"]

LISTED_MY_NOTES = "listed my notes"


@dataclass(frozen=True)
class HomeRow:
    request: AddendumRequest
    note: Note
    place_name: str | None


@dataclass(frozen=True)
class ProviderHome:
    provider: Provider
    practice: Practice
    needs_you: list[HomeRow]
    waiting: list[HomeRow]
    done_this_month: int


async def provider_home(db: AsyncSession, actor: ProviderActor) -> ProviderHome:
    provider = await db.get_one(Provider, actor.provider_id)
    practice = await db.get_one(Practice, actor.practice_id)
    now = utcnow()
    opened = await open_requests(db, provider.id, practice.id, now)
    asked = {item.note_id for item in opened}
    signed = [
        item
        for item in await waiting_requests(db, provider.id, practice.id)
        if item.note_id not in asked and item.addendum_text
    ]
    home = ProviderHome(
        provider=provider,
        practice=practice,
        needs_you=[await _row(db, item) for item in opened],
        waiting=[await _row(db, item) for item in one_per_note(signed)],
        done_this_month=await level_correct_in_month(db, provider, practice, now),
    )
    detail = f"{len(home.needs_you)} need you, {len(home.waiting)} waiting"
    record_provider_access(db, actor, provider.name, LISTED_MY_NOTES, note_id=None, detail=detail)
    await db.commit()
    return home


def one_per_note(requests: Sequence[AddendumRequest]) -> list[AddendumRequest]:
    latest: dict[str, AddendumRequest] = {}
    for request in requests:
        latest[request.note_id] = request
    return sorted(latest.values(), key=lambda item: (item.answered_at or item.created_at, item.id))


async def level_correct_in_month(db: AsyncSession, provider: Provider, practice: Practice, now: datetime) -> int:
    first, after = month_bounds(month_of(now.astimezone(zone_named(practice.time_zone)).date()))
    found = await db.scalar(
        select(func.count())
        .select_from(Note)
        .where(
            Note.practice_id == practice.id,
            Note.provider_id == provider.id,
            Note.level_group == LEVEL_CORRECT,
            Note.status != VOIDED,
            Note.service_date >= first,
            Note.service_date < after,
            outside_audits(),
        )
    )
    return found or 0


async def _row(db: AsyncSession, request: AddendumRequest) -> HomeRow:
    note = await db.get_one(Note, request.note_id)
    place = await db.get(PlaceOfService, note.place_code)
    return HomeRow(request, note, place.name if place else None)
