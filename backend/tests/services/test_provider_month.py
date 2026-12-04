from app.services.provider_month import MonthVisit, provider_month_rows

VARGA = ("p-varga", "Elena Varga")
HADDAD = ("p-haddad", "Omar Haddad")


def _visit(
    provider: tuple[str, str],
    em_action: str | None,
    *,
    asked: bool = False,
    flagged: bool = False,
    settled: bool = False,
    changed: bool = False,
    high_risk: bool = False,
) -> MonthVisit:
    provider_id, provider_name = provider
    return MonthVisit(provider_id, provider_name, em_action, asked, flagged, settled, changed, high_risk)


def _row(provider: tuple[str, str], **counts: int) -> dict:
    names = (
        "notes",
        "matched",
        "billed_too_high",
        "billed_too_low",
        "asked",
        "flagged",
        "high_risk",
        "straight_to_billing",
        "copied_text",
    )
    zero = dict.fromkeys(names, 0)
    return {"provider_id": provider[0], "provider_name": provider[1], **zero, **counts}


def test_each_provider_has_visits_outcomes_queries_flags_and_straight_to_billing():
    visits = [
        _visit(VARGA, "keep", settled=True),
        _visit(VARGA, "lower", settled=True, changed=True),
        _visit(VARGA, "keep", settled=True, asked=True),
        _visit(VARGA, "raise", flagged=True),
        _visit(VARGA, None),
        _visit(HADDAD, "keep", settled=True),
        _visit(HADDAD, "lower", settled=True),
    ]

    assert provider_month_rows(visits) == [
        _row(VARGA, notes=5, matched=2, billed_too_high=1, billed_too_low=1, asked=1, flagged=1, straight_to_billing=1),
        _row(HADDAD, notes=2, matched=1, billed_too_high=1, straight_to_billing=2),
    ]


def test_a_visit_is_straight_to_billing_only_when_approved_unchanged_unasked_and_unflagged():
    assert _visit(VARGA, "keep", settled=True).straight_to_billing
    assert not _visit(VARGA, "keep").straight_to_billing
    assert not _visit(VARGA, "keep", settled=True, changed=True).straight_to_billing
    assert not _visit(VARGA, "keep", settled=True, asked=True).straight_to_billing
    assert not _visit(VARGA, "keep", settled=True, flagged=True).straight_to_billing


def test_providers_with_as_many_visits_are_listed_by_name():
    rows = provider_month_rows([_visit(VARGA, None), _visit(HADDAD, None)])
    assert [row["provider_name"] for row in rows] == ["Elena Varga", "Omar Haddad"]


def test_a_high_risk_visit_is_counted_apart_from_its_outcome_and_its_flag():
    visits = [
        _visit(VARGA, "lower", high_risk=True, flagged=True),
        _visit(VARGA, "keep", high_risk=True, settled=True),
        _visit(VARGA, "keep"),
    ]

    assert provider_month_rows(visits) == [
        _row(VARGA, notes=3, matched=2, billed_too_high=1, flagged=1, high_risk=2, straight_to_billing=1),
    ]


def test_a_month_without_visits_lists_nobody():
    assert provider_month_rows([]) == []
