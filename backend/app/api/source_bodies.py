from __future__ import annotations

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from app.api.bodies import Body
from app.core.config import UPLOAD_REQUEST_FILES
from app.services.source_files import MAX_SOURCE_PAGES
from app.services.source_notes import LEAVE_OUT_REASONS, PlacedPart
from app.services.source_splits import MAX_SOURCE_NOTES
from app.services.uploads import NO_PAYER, FilePlacement

__all__ = ["KeepWholeBody", "PartIdsBody", "PlacePartsBody", "SplitBody"]


class KeepWholeBody(Body):
    revision: int = Field(ge=0)


class SplitBody(KeepWholeBody):
    notes: list[Annotated[list[int], Field(min_length=1, max_length=MAX_SOURCE_PAGES)]] = Field(
        min_length=1, max_length=MAX_SOURCE_NOTES
    )


class PartIdsBody(Body):
    part_ids: list[str] = Field(min_length=1, max_length=UPLOAD_REQUEST_FILES)


class PartBody(Body):
    part_id: str = Field(min_length=1, max_length=36)
    billed: str | None = Field(default=None, max_length=500)
    visit_type: str | None = Field(default=None, max_length=40)
    provider_id: str | None = Field(default=None, max_length=36)
    service_date: date | None = None
    place_code: str | None = Field(default=None, max_length=2)
    payer: str | None = Field(default=None, max_length=64)
    upload_anyway: bool = False
    leave_out: Literal[LEAVE_OUT_REASONS] | None = None

    def placed(self) -> PlacedPart:
        payer = (self.payer or NO_PAYER) if "payer" in self.model_fields_set else None
        placement = FilePlacement(self.provider_id, self.service_date, self.place_code)
        return PlacedPart(
            self.part_id, placement, self.billed, self.visit_type, payer, self.upload_anyway, self.leave_out
        )


class PlacePartsBody(Body):
    parts: list[PartBody] = Field(min_length=1, max_length=UPLOAD_REQUEST_FILES)
    visit_type: str = Field(min_length=1, max_length=40)
    upload_run: UUID | None = None
