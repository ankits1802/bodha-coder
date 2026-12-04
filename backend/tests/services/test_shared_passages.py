from app.services.shared_passages import NotePassages, cloned_pairs


def test_notes_sharing_a_passage_are_paired_with_the_share_of_their_words_in_common():
    notes = {
        "a": NotePassages(60, {1: 30, 2: 20}),
        "b": NotePassages(50, {1: 30}),
        "c": NotePassages(40, {2: 20, 3: 10}),
        "d": NotePassages(25),
        "e": NotePassages(30, {3: 10}),
    }

    compared, pairs = cloned_pairs(notes)

    assert compared == 5
    assert pairs == [
        {"first": "a", "second": "b", "similarity": 0.545},
        {"first": "a", "second": "c", "similarity": 0.4},
        {"first": "c", "second": "e", "similarity": 0.286},
    ]


def test_notes_whose_every_passage_is_shared_are_identical():
    same = NotePassages(58, {1: 31, 2: 27})

    assert cloned_pairs({"a": same, "b": same}) == (2, [{"first": "a", "second": "b", "similarity": 1.0}])


def test_a_day_without_shared_passages_has_no_pairs():
    assert cloned_pairs({"a": NotePassages(40, {}), "b": NotePassages(22, {})}) == (2, [])
    assert cloned_pairs({}) == (0, [])
