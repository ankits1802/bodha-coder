from __future__ import annotations

from collections.abc import Mapping, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.file_fields import FieldLists, ListedPayer, ListedPlace, ListedProvider
from app.models import PlaceOfService, Practice, Provider
from app.services.payer_matching import PayerRef, payer_refs
from app.services.upload_matching import ProviderRef

__all__ = ["active_places", "active_providers", "field_lists", "practice_lists"]


async def active_places(db: AsyncSession) -> dict[str, str]:
    rows = await db.execute(select(PlaceOfService.code, PlaceOfService.name).where(PlaceOfService.active))
    return dict(rows.tuples().all())


async def active_providers(db: AsyncSession, practice_id: str) -> list[ProviderRef]:
    rows = await db.execute(
        select(Provider.id, Provider.name, Provider.npi, Provider.place_code)
        .where(Provider.practice_id == practice_id, Provider.active)
        .order_by(Provider.name, Provider.id)
    )
    return [ProviderRef(*row) for row in rows.tuples()]


def field_lists(providers: Sequence[ProviderRef], places: Mapping[str, str], payers: Sequence[PayerRef]) -> FieldLists:
    return FieldLists(
        tuple(ListedProvider(item.id, item.name, item.npi) for item in providers),
        tuple(ListedPlace(code, name) for code, name in sorted(places.items())),
        tuple(ListedPayer(item.id, item.name, item.plan_type) for item in payers),
    )


async def practice_lists(db: AsyncSession, practice: Practice) -> FieldLists:
    providers, places = await active_providers(db, practice.id), await active_places(db)
    return field_lists(providers, places, payer_refs(practice))
