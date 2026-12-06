from app.api.responses.base import View

__all__ = ["RepeatVisits", "RepeatWindowView"]


class RepeatWindowView(View):
    visits: int
    days: int


class RepeatVisits(View):
    windows: list[RepeatWindowView]
    skip_specialties: list[str]
    include_facility_rounds: bool
    copied_text_days: int
