import pytest

from app.services.finding import Finding
from app.services.round_approval import level_waits_for_coder


def _visit(action: str, **detail: bool) -> Finding:
    return Finding("em", "em", action, "Office visit", "", "99213", "99204", detail=detail)


@pytest.mark.parametrize(
    ("visit", "decisions", "waits"),
    [
        (_visit("raise"), {}, False),
        (_visit("raise"), {"em": "accept"}, False),
        (_visit("raise"), {"em": "keep"}, True),
        (_visit("replace", pays_more=True), {}, True),
        (_visit("replace", pays_more=True), {"em": "keep"}, True),
        (_visit("replace", pays_more=True), {"em": "accept"}, False),
        (_visit("replace"), {}, False),
    ],
)
def test_a_round_at_the_higher_level_leaves_kept_codes_and_better_paid_families_to_the_coder(visit, decisions, waits):
    assert level_waits_for_coder([visit], decisions) is waits
