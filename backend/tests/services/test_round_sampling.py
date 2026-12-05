import random

from app.models import AddendumRequest
from app.services.level_changes import answers_for
from app.services.round_sampling import passes, sample_size, stratified_sample


def test_the_sample_is_the_share_rounded_up_never_under_five_and_never_more_than_the_notes():
    assert sample_size(200, 5) == 10
    assert sample_size(201, 5) == 11
    assert sample_size(40, 5) == 5
    assert sample_size(3, 5) == 3
    assert sample_size(50, 0) == 0


def test_a_sample_passes_at_the_pass_mark_and_fails_below_it():
    assert passes(20, 1, 95)
    assert not passes(20, 2, 95)
    assert not passes(5, 1, 95)
    assert passes(5, 1, 80)
    assert not passes(0, 0, 95)


def test_the_sample_spreads_across_visit_codes_in_proportion_and_keeps_a_code_of_five():
    by_code = {
        "99213": [f"a{index:02}" for index in range(60)],
        "99214": [f"b{index:02}" for index in range(35)],
        "99215": [f"c{index:02}" for index in range(5)],
    }
    chosen = stratified_sample(by_code, 10, random.Random(7))
    counts = {code: sum(note in notes for note in chosen) for code, notes in by_code.items()}
    assert counts == {"99213": 6, "99214": 4, "99215": 1}
    assert len(set(chosen)) == 11


def test_the_same_seed_draws_the_same_sample():
    by_code = {"99213": [f"n{index}" for index in range(30)]}
    assert stratified_sample(by_code, 5, random.Random(3)) == stratified_sample(by_code, 5, random.Random(3))


def test_after_one_addendum_a_lower_level_can_only_be_accepted():
    first = AddendumRequest(questions=[{"direction": "lower", "addendum_used": False}])
    again = AddendumRequest(questions=[{"direction": "lower", "addendum_used": True}])
    raising = AddendumRequest(questions=[{"direction": "raise"}])
    assert list(answers_for(first, "lower")) == ["accept", "addendum"]
    assert list(answers_for(again, "lower")) == ["accept"]
    assert list(answers_for(raising, "raise")) == ["approve", "keep"]
