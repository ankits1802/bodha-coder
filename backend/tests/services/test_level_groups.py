from app.services.findings import Finding
from app.services.override_reasons import agrees_with_bodha
from app.services.routing import is_sampleable, level_group, place


def _placed(findings: list[Finding]):
    return place(findings, flagged=False, cleared=False, awaiting_provider=False, billed_diagnoses=True)


def _visit(action: str, before: str, after: str, default: str = "accept") -> Finding:
    return Finding("em", "em", action, "Office visit", "", before, after, default_choice=default)


def test_the_visit_level_decides_the_colour():
    assert level_group([_visit("keep", "99214", "99214", "keep")]) == "level_correct"
    assert level_group([_visit("raise", "99213", "99214", "keep")]) == "billed_lower"
    assert level_group([_visit("lower", "99215", "99214")]) == "billed_higher"
    assert level_group([_visit("replace", "99214", "99309")]) == "billed_higher"
    paying = Finding("em", "em", "replace", "Office visit", "", "99213", "99203", detail={"pays_more": True})
    assert level_group([paying]) == "billed_lower"
    assert level_group([_visit("add", None, "99214")]) == "billed_lower"
    assert not is_sampleable([paying], _placed([paying]), billed_diagnoses=True)
    assert level_group([_visit("review", "99214", None)]) is None
    assert level_group([]) is None


def test_a_matching_note_and_a_raise_alone_can_be_sampled_but_not_a_lower_level():
    green = [_visit("keep", "99214", "99214", "keep")]
    orange = [_visit("raise", "99213", "99214", "keep")]
    red = [_visit("lower", "99215", "99214")]
    for findings, expected in ((green, True), (orange, True), (red, False)):
        assert is_sampleable(findings, _placed(findings), billed_diagnoses=True) is expected


def test_a_raise_with_another_code_change_is_left_for_a_coder():
    removed = Finding("diagnosis", "dx:E11.9", "remove", "Diabetes", "", "E11.9", None)
    findings = [_visit("raise", "99213", "99214", "keep"), removed]
    assert level_group(findings) == "billed_lower"
    assert not is_sampleable(findings, _placed(findings), billed_diagnoses=True)


def test_a_change_counts_as_lower_only_when_the_approved_level_is_clearly_lower():
    from app.services.level_changes import change_direction

    assert change_direction(("99215", "99214")) == "lower"
    assert change_direction(("99213", "99214")) == "raise"
    assert change_direction((None, "99214")) == "raise"
    assert change_direction(("99214", "99309")) == "raise"


def test_a_note_with_a_copied_text_or_repeat_visit_risk_is_never_sampled_nor_sent_to_compliance():
    green = [_visit("keep", "99214", "99214", "keep")]
    orange = [_visit("raise", "99213", "99214", "keep")]
    for source in ("copied_text", "repeat_visit"):
        risk = Finding(
            "audit_risk", f"{source}:1", "info", "Seen again", "", severity="Medium", detail={"source": source}
        )
        for findings in ([*green, risk], [*orange, risk]):
            assert is_sampleable(findings, _placed(findings), billed_diagnoses=True) is False
            assert _placed(findings).lane != "compliance"
    read_risk = [*green, Finding("audit_risk", "risk-1", "info", "Thin history", "", severity="Medium")]
    assert is_sampleable(read_risk, _placed(read_risk), billed_diagnoses=True) is True


def test_accepting_or_keeping_a_higher_level_agrees_with_bodha_but_keeping_a_lowered_one_does_not():
    raised = _visit("raise", "99213", "99214", "keep")
    lowered = _visit("lower", "99215", "99214")
    removed = Finding("diagnosis", "dx:E11.9", "remove", "Diabetes", "", "E11.9", None)
    assert agrees_with_bodha([raised], {"em": "accept"}) is True
    assert agrees_with_bodha([raised], {}) is True
    assert agrees_with_bodha([lowered], {"em": "keep"}) is False
    assert agrees_with_bodha([raised, removed], {"em": "accept", "dx:E11.9": "keep"}) is False
