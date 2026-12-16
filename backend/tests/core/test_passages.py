from app.core.passages import (
    ASSESSMENT_PLAN,
    EXAM,
    HPI,
    ROS,
    TIME,
    StatedTime,
    name_words,
    normal_words,
    note_paragraphs,
    note_passages,
    states_minutes,
    time_statements,
)

NOTE = (
    "Lakeside Nursing Center\n"
    "Patient: Ana Diaz\n"
    "HPI: Seen for follow-up of dementia. Staff report she eats well\n"
    "and sleeps through the night with no falls or new behaviours this week.\n"
    "\n"
    "Medications: donepezil 10 mg daily, sertraline 50 mg daily\n"
    "Assessment and plan:\n"
    "1. Dementia, stable. Continue donepezil and redirection.\n"
    "2. Depression, improved on sertraline.\n"
    "Electronically signed by Elena Varga, MD\n"
)
HISTORY = (
    "Seen for follow-up of dementia. Staff report she eats well\n"
    "and sleeps through the night with no falls or new behaviours this week."
)


def test_headings_start_sections_and_blank_lines_items_and_signatures_end_paragraphs():
    spans = note_paragraphs(NOTE)

    assert [(span.section, NOTE[span.start : span.end]) for span in spans] == [
        (None, "Lakeside Nursing Center"),
        (None, "Ana Diaz"),
        (HPI, HISTORY),
        (None, "donepezil 10 mg daily, sertraline 50 mg daily"),
        (ASSESSMENT_PLAN, "1. Dementia, stable. Continue donepezil and redirection."),
        (ASSESSMENT_PLAN, "2. Depression, improved on sertraline."),
        (None, "Electronically signed by Elena Varga, MD"),
    ]
    assert spans[2].start == len("Lakeside Nursing Center\n") + len("Patient: Ana Diaz\n") + len("HPI: ")


def test_a_passage_is_a_paragraph_of_at_least_twenty_words_in_a_clinical_section():
    passages = note_passages(NOTE, frozenset({"ana", "diaz"}))

    assert [(passage.section, NOTE[passage.start : passage.end]) for passage in passages] == [(HPI, HISTORY)]
    assert passages[0].words == (
        "seen",
        "for",
        "follow",
        "up",
        "of",
        "dementia",
        "staff",
        "report",
        "she",
        "eats",
        "well",
        "and",
        "sleeps",
        "through",
        "the",
        "night",
        "with",
        "no",
        "falls",
        "or",
        "new",
        "behaviours",
        "this",
        "week",
    )


def test_words_are_folded_numbers_and_dates_become_one_placeholder_and_names_are_dropped():
    words = normal_words("Seen on Nov 3, 2026 for BP 130/80 with Ana present.", frozenset({"ana"}))

    assert words == ("seen", "on", "#", "for", "bp", "#", "with", "present")


def test_a_month_name_is_a_word_unless_it_sits_beside_a_number():
    assert normal_words("She may continue; review in May 2027.") == ("she", "may", "continue", "review", "in", "#")


def test_time_statements_keep_their_numbers():
    words = normal_words("Total time spent: 35 minutes, Ana.", frozenset({"ana"}), keep_numbers=True)

    assert words == ("total", "time", "spent", "35", "minutes")


def test_the_time_statement_is_the_sentence_holding_the_checked_quote():
    text = "Plan: continue care.\nI spent a total of 35 minutes on the date of the visit. Follow up in 30 days.\n"

    found = time_statements(text, StatedTime("spent a total of 35 minutes", 35))

    assert [(passage.section, text[passage.start : passage.end]) for passage in found] == [
        (TIME, "I spent a total of 35 minutes on the date of the visit.")
    ]
    assert found[0].words == (
        "i",
        "spent",
        "a",
        "total",
        "of",
        "35",
        "minutes",
        "on",
        "the",
        "date",
        "of",
        "the",
        "visit",
    )


def test_a_sentence_with_minutes_that_is_not_the_quoted_statement_is_not_a_time_statement():
    text = "Plan: Spend time walking 30 minutes daily.\nTotal time 45 minutes.\n"

    found = time_statements(text, StatedTime("Total time 45 minutes.", 45))

    assert [text[passage.start : passage.end] for passage in found] == ["Total time 45 minutes."]
    assert found[0].words == ("total", "time", "45", "minutes")


def test_a_hyphenated_minutes_statement_is_a_time_statement():
    text = "Assessment and plan: stable.\n30-minute visit for diabetes follow-up.\n"

    found = time_statements(text, StatedTime("30-minute visit", 30))

    assert [text[passage.start : passage.end] for passage in found] == ["30-minute visit for diabetes follow-up."]


def test_a_quote_that_takes_in_a_heading_still_finds_the_sentence_after_it():
    text = "Plan: 40 minutes total.\n"

    found = time_statements(text, StatedTime("Plan: 40 minutes total.", 40))

    assert [text[passage.start : passage.end] for passage in found] == ["40 minutes total."]


def test_no_time_statement_without_a_quote_in_the_note_that_states_the_minutes():
    text = "Plan: continue care.\nTotal time: 45. Return in 30 days.\n"

    assert time_statements(text, None) == []
    assert time_statements(text, StatedTime("Total time: 45.", 45)) == []
    assert time_statements(text, StatedTime("Total time 45 minutes.", 45)) == []
    assert time_statements(text, StatedTime("Total time: 45.", 30)) == []


def test_minutes_are_stated_only_as_the_number_with_a_minutes_word():
    assert [states_minutes(text, 25) for text in ("25 min", "25-minute", "25mins", "25 minutes")] == [True] * 4
    assert [states_minutes(text, 25) for text in ("25", "125 minutes", "25 hours", "twenty-five minutes")] == [
        False
    ] * 4


def test_name_words_are_the_letters_of_each_name_part_without_initials():
    assert name_words("Diaz, Ana M.") == frozenset({"diaz", "ana"})
    assert name_words(None) == frozenset()


def test_a_patients_initials_drop_no_word_from_the_note():
    words = normal_words("I reviewed a plan with staff", name_words("Smith, John A. I."))

    assert words == ("i", "reviewed", "a", "plan", "with", "staff")


def test_a_heading_with_its_abbreviation_or_a_second_heading_starts_its_section():
    text = (
        "Chief complaint: follow-up\n"
        "HISTORY OF PRESENT ILLNESS (HPI):\n"
        "Seen for dementia.\n"
        "REVIEW OF SYSTEMS (ROS): negative\n"
        "CC/HPI: knee pain\n"
        "Physical Exam (limited by dementia):\n"
        "Alert.\n"
        "Plan (see above) was reviewed.\n"
    )

    spans = [(span.section, text[span.start : span.end]) for span in note_paragraphs(text)]

    assert spans == [
        (None, "follow-up"),
        (HPI, "Seen for dementia."),
        (ROS, "negative"),
        (HPI, "knee pain"),
        (EXAM, "Alert.\nPlan (see above) was reviewed."),
    ]
