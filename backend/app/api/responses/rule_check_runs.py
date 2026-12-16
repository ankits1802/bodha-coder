from app.api.responses.base import View

__all__ = ["RuleCheckEstimate", "RuleCheckProgress"]


class RuleCheckEstimate(View):
    notes: int
    cents: int | None


class RuleCheckProgress(View):
    done: int
    total: int
