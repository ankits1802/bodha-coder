from app.api.responses.base import View

__all__ = ["RuleCheckEstimate", "RuleCheckProgress"]


class RuleCheckEstimate(View):
    notes: int
    cents: int | None
    rule_ids: list[str]


class RuleCheckProgress(View):
    done: int
    total: int
