from typing import Literal

from app.api.responses.base import View

__all__ = ["FixItem", "FixListing"]


class FixListing(View):
    lead: str
    label: str


class FixItem(View):
    key: str
    group: Literal["finding", "specificity", "necessity", "missing"]
    text: str
    finding_key: str | None
    asked: bool
    left_out: bool
    detail: str | None = None
    provider_detail: str | None = None
    listing: FixListing | None = None
