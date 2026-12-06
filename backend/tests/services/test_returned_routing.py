from app.services.finding import VISIT_KIND
from app.services.findings import Finding
from app.services.routing import place

MATCH = Finding(VISIT_KIND, VISIT_KIND, "keep", "Visit level", "", "99215", "99215", default_choice="keep")
RISK = Finding("audit_risk", "risk-1", "info", "Cloned note", "", severity="Critical", default_choice="keep")


def _placed(items: list[Finding], **flags: bool):
    given = {"flagged": False, "cleared": False, "awaiting_provider": False, "billed_diagnoses": True, **flags}
    return place(items, **given)


def test_a_returned_match_waits_for_the_coder_instead_of_ready_to_approve():
    assert (_placed([MATCH]).lane, _placed([MATCH]).reason) == ("approve", "matches")
    returned = _placed([MATCH, RISK], cleared=True, returned=True)
    assert (returned.lane, returned.reason, returned.headline) == ("coder", "returned", "Returned")


def test_a_flag_or_a_waiting_question_still_comes_before_the_return():
    assert _placed([MATCH], flagged=True, returned=True).lane == "compliance"
    assert _placed([MATCH], awaiting_provider=True, returned=True).reason == "waiting_on_provider"
