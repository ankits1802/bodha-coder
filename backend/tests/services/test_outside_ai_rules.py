from app.services.outside_ai import CHATBOTS, chatbots_named, outside_ai_finding, read_draft_signs

HEADER = "12/5/25, 3:41 PM"
FOOTER = "https://chatgpt.com/c/6751a2b3-1c2d-4e5f 1/2"
BODY = [
    "Lakeside Nursing Center progress note",
    "History of present illness: seen for follow-up of dementia and weight loss.",
    "Assessment and plan: continue the current care plan and weigh weekly.",
    "Electronically signed by Claude Monet, MD",
]
DASHED = [
    "Dementia — advanced, dependent in all activities of daily living",
    "Weight — down two pounds since the last visit",
    "Appetite — fair, finger foods offered at every meal",
    "Mood — calm with staff, no new behaviours reported",
    "Skin — sacral wound healing, dressing changed daily",
    "Plan — continue the current care plan and reassess",
]
MARKDOWN = [
    "### Assessment",
    "**Plan:** continue the current care plan",
    "| Medication | Dose |",
    "|---|---|",
    "| Donepezil | 10 mg nightly |",
]
CANNED = ["Certainly! Here is a progress note for this visit:", "I hope this helps."]


def _page(*lines: str) -> str:
    return "\n".join(lines)


def _signals(pages: list[str], metadata: dict[str, str] | None = None) -> dict[str, bool]:
    return {sign.signal: sign.met for sign in read_draft_signs(pages, metadata or {}).signs}


def test_a_browser_print_footer_with_a_chatbot_address_is_a_strong_sign_and_a_high_risk():
    reading = read_draft_signs([_page(HEADER, "ChatGPT", *BODY, FOOTER, "1/2"), _page(*BODY)], {})

    finding = outside_ai_finding(reading, 3)

    assert finding is not None
    assert (finding.key, finding.kind, finding.action, finding.severity) == ("outside_ai", "audit_risk", "info", "High")
    assert finding.title == "Signs this note was drafted in an outside AI tool"
    assert finding.evidence == ("ChatGPT", FOOTER)
    assert finding.default_choice == "keep"
    assert finding.detail["source"] == "outside_ai"
    assert finding.detail["signals"] == ["header_footer"]
    assert finding.detail["chatbots"] == ["ChatGPT"]
    assert finding.detail["counts"]["header_footer"] == 2
    assert finding.detail["text_revision"] == 3


def test_a_print_footer_anywhere_on_the_page_counts_as_a_page_footer():
    page = _page(*BODY[:2], "https://claude.ai/chat/0f1e2d3c 2/3", *BODY[2:], "Lakeside Nursing Center")

    assert _signals([page])["header_footer"] is True
    assert chatbots_named("https://claude.ai/chat/0f1e2d3c 2/3") == ("Claude",)


def test_a_page_title_naming_a_chatbot_counts_in_a_printed_header_and_in_the_pdf_title():
    stamped = _page(f"{HEADER} Discharge summary - Claude", *BODY, "https://example.org/share/visit 1/2")

    assert _signals([stamped])["header_footer"] is True
    assert _signals([_page(f"{HEADER} Discharge summary - Claude", *BODY)])["header_footer"] is False
    assert _signals([_page(*BODY)], {"Title": "Visit summary | Perplexity"})["pdf_metadata"] is True
    assert _signals([_page(*BODY)], {"Producer": "ChatGPT export"})["pdf_metadata"] is True
    assert _signals([_page(*BODY)], {"Title": "Progress note", "Producer": "Skia/PDF m131"})["pdf_metadata"] is False


def test_a_person_named_like_a_chatbot_and_a_chatbot_named_in_the_body_are_not_signs():
    middle = _page(*BODY[:2], "She asked whether ChatGPT advice on diet was safe.", *BODY[2:])

    assert (
        chatbots_named("Electronically signed by Claude Monet, MD", title="Electronically signed by Claude Monet, MD")
        == ()
    )
    assert chatbots_named("billing@claude.ai.example.org") == ()
    assert outside_ai_finding(read_draft_signs([middle], {}), 1) is None


def test_ordinary_headers_names_and_clinical_words_are_not_chatbots():
    edges = [
        ["MRN 55821 | DOB 03/14/1950 | DUPONT, JEAN-CLAUDE", *BODY],
        ["12/05/2026 3:41 PM Signed - Claude", *BODY],
        [*BODY, "Patient has been asking ChatGPT about his diet and sugars."],
        [*BODY, "Breast cancer with bone meta AI therapy continued"],
    ]

    for lines in edges:
        assert outside_ai_finding(read_draft_signs([_page(*lines)], {}), 1) is None, lines[0]
    assert _signals([_page(*BODY)], {"Title": "Progress Note - DUPONT, JEAN-CLAUDE"})["pdf_metadata"] is False


def test_problem_lists_and_clinical_phrasing_beside_em_dashes_raise_nothing():
    plain = [
        [f"# {line}" for line in DASHED],
        [*DASHED, "Absolutely no NSAIDs given the kidney function."],
        [*DASHED, "certainly worth a repeat level next week"],
        [*DASHED, "Please let me know if you would like me to see her again."],
    ]

    for lines in plain:
        assert read_draft_signs([_page(*BODY, *lines)], {}).raised is False, lines[-1]


def test_em_dashes_in_nearly_every_line_alone_raise_nothing():
    reading = read_draft_signs([_page(*BODY[:3], *DASHED, BODY[3])], {})

    assert {sign.signal: sign.met for sign in reading.signs}["em_dashes"] is True
    assert reading.raised is False
    assert outside_ai_finding(reading, 1) is None


def test_markdown_boilerplate_and_em_dashes_together_are_a_medium_risk():
    page = _page(BODY[0], CANNED[0], *MARKDOWN, *DASHED, CANNED[1], BODY[3])

    finding = outside_ai_finding(read_draft_signs([page], {}), 2)

    assert finding is not None
    assert finding.severity == "Medium"
    assert finding.detail["signals"] == ["boilerplate", "markdown", "em_dashes"]
    assert finding.detail["counts"] == {
        "header_footer": 0,
        "pdf_metadata": 0,
        "boilerplate": 2,
        "markdown": 5,
        "em_dashes": 6,
    }
    assert finding.detail["text_lines"] == 13
    assert finding.evidence == (*CANNED, *MARKDOWN[:3], *DASHED[:3])


def test_two_kinds_of_weak_sign_are_enough_and_one_is_not():
    assert read_draft_signs([_page(*BODY, *MARKDOWN, CANNED[1])], {}).raised is True
    assert read_draft_signs([_page(*BODY, *MARKDOWN)], {}).raised is False
    assert read_draft_signs([_page(*BODY, *CANNED)], {}).raised is False


def test_pipe_rows_count_as_markdown_only_beside_a_table_rule():
    rows = ["| WBC | 7.2 |", "| Hemoglobin | 12.1 |"]

    assert _signals([_page(*BODY, *rows)])["markdown"] is False
    assert _signals([_page(*BODY, *rows, "|---|---|")])["markdown"] is True


def test_every_chatbot_is_known_by_its_address():
    for bot in CHATBOTS:
        for host in bot.hosts:
            assert bot.name in chatbots_named(f"https://{host}/c/123 1/1"), host
