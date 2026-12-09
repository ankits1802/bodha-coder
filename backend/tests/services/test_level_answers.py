from app.codes.em import ACCEPT_ONLY_LEVEL_CHANGES, is_accept_only
from app.models import AddendumRequest
from app.services.level_changes import answers_for, level_steps, offered_answers

OFFICE_LOWER = ("99215", "99214")


def test_after_one_addendum_a_lower_level_can_only_be_accepted():
    first = AddendumRequest(questions=[{"direction": "lower", "addendum_used": False}])
    again = AddendumRequest(questions=[{"direction": "lower", "addendum_used": True}])
    raising = AddendumRequest(questions=[{"direction": "raise"}])
    assert list(answers_for(first, "lower", OFFICE_LOWER)) == ["accept", "addendum"]
    assert list(answers_for(again, "lower", OFFICE_LOWER)) == ["accept"]
    assert list(answers_for(raising, "raise", ("99213", "99214"))) == ["approve", "keep"]


def test_a_stable_nursing_facility_visit_billed_99310_and_supported_as_99309_can_only_be_accepted():
    assert ("99310", "99309") in ACCEPT_ONLY_LEVEL_CHANGES
    assert is_accept_only("99310", "99309")
    assert not is_accept_only("99309", "99310")
    assert not is_accept_only("99310", "99308")
    assert list(offered_answers("lower", ("99310", "99309"), addendum_used=False)) == ["accept"]
    first = AddendumRequest(questions=[{"direction": "lower", "addendum_used": False}])
    assert list(answers_for(first, "lower", ("99310", "99309"))) == ["accept"]


def test_every_other_lower_level_keeps_both_choices():
    for change in (("99309", "99308"), ("99310", "99308"), ("99215", "99214"), ("99306", "99305")):
        assert list(offered_answers("lower", change, addendum_used=False)) == ["accept", "addendum"]


def test_the_ladder_shows_one_step_either_side_of_the_two_levels_within_their_family():
    assert level_steps(("99310", "99309")) == ["99308", "99309", "99310"]
    assert level_steps(("99215", "99214")) == ["99213", "99214", "99215"]
    assert level_steps(("99213", "99214")) == ["99212", "99213", "99214", "99215"]
    assert level_steps(("99308", "99307")) == ["99307", "99308", "99309"]


def test_no_ladder_when_the_levels_are_not_steps_of_one_family_or_one_is_missing():
    assert level_steps(("99214", "99309")) == []
    assert level_steps((None, "99214")) == []
    assert level_steps(("99214", None)) == []
