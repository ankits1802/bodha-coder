import json
import re

from app.ai.audit import AuditChecklistOutput, AuditFinding, CMSCDICompliance, RequiredElement, RiskArea
from tests.api.return_helpers import compliance_member
from tests.api.review_helpers import note_detail, provider_requests, provider_session, sign_answers
from tests.builders import marisol_report, reviewed_note

UNADDRESSED_TITLE = "A prescribed medication is not addressed in the plan"
UNADDRESSED = f"Please review and document, if it applies to this visit: {UNADDRESSED_TITLE}."
UNSIGNED = "Please document the provider signature if it applies to this visit."
UNSIGNED_BEFORE_0118 = "Not found in the note: Provider signature."
RISK_LABEL = "Exam cloned from the last visit"
CODE = re.compile(r"\b(?:\d{4}[0-9FTU]|[A-TV-Z]\d[0-9AB](?:\.[0-9A-TV-Z]{1,4})?)\b")
NECESSITY_WORDS = "Please document the reason for this visit and the clinical need for the care you provided."
FINDING_LEAD = "Please review and document, if they apply to this visit:"
WEAK = (
    "Medical documentation is weak. Vital signs are missing despite the diagnoses; "
    "the plan relies on a non-specific 'continue'."
)
UNDEFENDED = "The plan relies on a non-specific 'continue' and the claim cannot be defended."
LISTED_FINDING = {"lead": FINDING_LEAD, "label": UNADDRESSED_TITLE}
NO_NECESSITY = RiskArea(
    id="risk-necessity", risk="No medical necessity", severity="High", recommendation="Document the visit's reason."
)


def _necessity(note: str) -> CMSCDICompliance:
    return CMSCDICompliance(standard="Medical necessity", compliant=False, note=note)


def _report(compliance: tuple[CMSCDICompliance, ...] = (), risks: tuple[RiskArea, ...] = ()):
    audit = AuditChecklistOutput(
        requiredElements=[RequiredElement(element="Provider signature", present=False)],
        codingCompliance=[],
        cmsCDICompliance=list(compliance),
        riskAreas=[RiskArea(id="risk-cloned", risk=RISK_LABEL, severity="High"), *risks],
        overallComplianceScore=70,
        auditSummary="Unsigned.",
        findings=[
            AuditFinding(title=UNADDRESSED_TITLE, detail="Metformin is listed and not addressed.", severity="High"),
            AuditFinding(title="E11.65 is billed without a plan", detail="Coded."),
            AuditFinding(title="Documentation does not support a high-level visit", detail="Level."),
            AuditFinding(title="Upcoding pattern in the plan", detail="Pattern."),
        ],
    )
    return marisol_report().model_copy(update={"audit": audit})


async def _ask(harness, practice, note_id: str, written: list[str]):
    body = {"questions": [], "written": written, "channel": "email"}
    return await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=body)


async def test_the_note_lists_what_the_provider_could_fix_without_labels_codes_and_marks_what_was_asked(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())

    fixes = (await note_detail(harness, practice, note_id))["fixes"]

    assert [(item["group"], item["text"], item["asked"]) for item in fixes] == [
        ("missing", UNSIGNED, False),
        ("finding", UNADDRESSED, False),
    ]
    assert fixes[0]["finding_key"] is None and fixes[1]["finding_key"]
    sent = await _ask(harness, practice, note_id, [fixes[1]["text"]])
    assert sent.status_code == 200, sent.text
    after = (await note_detail(harness, practice, note_id))["fixes"]
    assert [(item["text"], item["asked"]) for item in after] == [(UNSIGNED, False), (UNADDRESSED, True)]


async def test_the_provider_reads_each_item_sent_and_nothing_a_coder_keeps_to_themselves(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())
    fixes = (await note_detail(harness, practice, note_id))["fixes"]
    assert (await _ask(harness, practice, note_id, [item["text"] for item in fixes])).status_code == 200

    provider = await provider_session(harness, harness.messenger.last_fragment())
    [request] = await provider_requests(harness, provider)

    assert [(line["text"], line["element"]) for line in request["fixes"]] == [(UNSIGNED, None), (UNADDRESSED, None)]
    shown = json.dumps(request["fixes"])
    assert not CODE.search(shown)
    forbidden = (RISK_LABEL, "High", "Critical", "$", "Metformin is listed", "high-level", "Upcoding", "billed")
    assert not any(word in shown for word in forbidden)


async def _send_fixes(harness, practice, note_id: str, fixes: list[tuple[str, str]], left_out: tuple[str, ...] = ()):
    written = [{"text": text, "fix_key": key} for key, text in fixes]
    body = {"questions": [], "written": written, "left_out": list(left_out), "channel": "email"}
    return await harness.client.post(f"/api/notes/{note_id}/ask", headers=practice.admin, json=body)


async def _leave_out(harness, practice, note_id: str, key: str, left_out: bool):
    body = {"key": key, "left_out": left_out}
    return await harness.client.put(f"/api/notes/{note_id}/fixes", headers=practice.admin, json=body)


async def test_an_item_sent_in_edited_words_is_asked_and_one_removed_from_the_dialog_is_left_out(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())
    signature, finding = (await note_detail(harness, practice, note_id))["fixes"]
    edited = "Please document how the metformin was addressed at this visit."

    sent = await _send_fixes(harness, practice, note_id, [(finding["key"], edited)], (signature["key"],))

    assert sent.status_code == 200, sent.text
    after = (await note_detail(harness, practice, note_id))["fixes"]
    assert [(item["asked"], item["left_out"]) for item in after] == [(False, True), (True, False)]
    provider = await provider_session(harness, harness.messenger.last_fragment())
    [request] = await provider_requests(harness, provider)
    [question] = request["questions"]
    assert (question["text"], question["topic"]) == (edited, UNADDRESSED_TITLE)
    assert question["options"] == ["Other", "Doesn't apply"]
    assert "listing" not in question
    assert [line["listing"] for line in request["fixes"]] == [None]


async def test_the_same_item_is_never_asked_twice_even_in_other_words(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())
    _, finding = (await note_detail(harness, practice, note_id))["fixes"]
    assert (await _send_fixes(harness, practice, note_id, [(finding["key"], finding["text"])])).status_code == 200

    again = await _send_fixes(harness, practice, note_id, [(finding["key"], "Was the metformin dose reviewed?")])
    unknown = await _send_fixes(harness, practice, note_id, [("required:Nothing here", "Please document it.")])

    assert (again.status_code, again.json()["message"].startswith("These questions were already sent")) == (409, True)
    assert unknown.status_code == 422
    assert len((await note_detail(harness, practice, note_id))["requests"]) == 1


async def test_leave_out_is_kept_on_the_server_and_can_be_undone_until_the_item_is_sent(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())
    signature, finding = (await note_detail(harness, practice, note_id))["fixes"]

    left = await _leave_out(harness, practice, note_id, signature["key"], True)
    assert left.status_code == 200, left.text
    assert [item["left_out"] for item in left.json()["fixes"]] == [True, False]
    back = await _leave_out(harness, practice, note_id, signature["key"], False)
    assert [item["left_out"] for item in back.json()["fixes"]] == [False, False]
    decisions = (await note_detail(harness, practice, note_id))["history"]["decisions"]
    assert [(row["key"], row["choice"]) for row in decisions] == [
        ("fix:required:Provider signature", "skip"),
        ("fix:required:Provider signature", "ask"),
    ]

    assert (await _ask(harness, practice, note_id, [finding["text"]])).status_code == 200
    refused = await _leave_out(harness, practice, note_id, finding["key"], True)
    assert refused.status_code == 409
    assert (await _leave_out(harness, practice, note_id, "required:Nothing here", True)).status_code == 422


async def test_an_item_asked_in_its_wording_before_0118_still_counts_as_asked(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())

    assert (await _ask(harness, practice, note_id, [UNSIGNED_BEFORE_0118])).status_code == 200

    fixes = (await note_detail(harness, practice, note_id))["fixes"]
    assert [(item["text"], item["asked"]) for item in fixes] == [(UNSIGNED, True), (UNADDRESSED, False)]


async def test_only_those_who_may_ask_about_the_note_leave_an_item_out(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())
    signature, _ = (await note_detail(harness, practice, note_id))["fixes"]
    compliance = await compliance_member(harness, practice)

    refused = await harness.client.put(
        f"/api/notes/{note_id}/fixes", headers=compliance, json={"key": signature["key"], "left_out": True}
    )

    assert refused.status_code == 403
    assert [item["left_out"] for item in (await note_detail(harness, practice, note_id))["fixes"]] == [False, False]


async def test_the_provider_reads_the_items_sent_in_the_order_note_review_lists_them(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())
    signature, finding = (await note_detail(harness, practice, note_id))["fixes"]
    sent = [(finding["key"], finding["text"]), (signature["key"], signature["text"])]
    assert (await _send_fixes(harness, practice, note_id, sent)).status_code == 200

    provider = await provider_session(harness, harness.messenger.last_fragment())
    [request] = await provider_requests(harness, provider)

    assert [(line["section"], line["kind"], line["text"]) for line in request["fixes"]] == [
        ("missing", "missing", UNSIGNED),
        ("finding", "finding", UNADDRESSED),
    ]
    assert [question["text"] for question in request["questions"]] == [UNSIGNED, UNADDRESSED]


async def test_the_addendum_reads_the_answers_in_the_order_to_fix_lists_them_however_they_were_sent(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report())
    signature, finding = (await note_detail(harness, practice, note_id))["fixes"]
    sent = [(finding["key"], finding["text"]), (signature["key"], signature["text"])]
    assert (await _send_fixes(harness, practice, note_id, sent)).status_code == 200
    provider = await provider_session(harness, harness.messenger.last_fragment())
    [request] = await provider_requests(harness, provider)
    by_text = {question["text"]: question["key"] for question in request["questions"]}
    answers = [
        {"key": by_text[UNADDRESSED], "choice": "Other", "comment": "Metformin continued at the same dose"},
        {"key": by_text[UNSIGNED], "choice": "Other", "comment": "Signed on the paper chart"},
    ]
    expected = [
        "Provider signature: Signed on the paper chart.",
        f"{UNADDRESSED_TITLE}: Metformin continued at the same dose.",
    ]

    draft = await harness.client.put(
        f"/api/respond/requests/{request['id']}/draft", headers=provider, json={"answers": answers, "wording": None}
    )
    signed = await sign_answers(harness, provider, request["id"], answers)

    assert draft.status_code == 200, draft.text
    assert draft.json()["preview"].splitlines()[1:] == expected
    assert signed.status_code == 200, signed.text
    assert (await note_detail(harness, practice, note_id))["texts"][-1]["text"].splitlines()[1:] == expected


async def test_to_fix_lists_the_findings_under_one_sentence_and_the_weakness_under_medical_necessity(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report((_necessity(WEAK),), (NO_NECESSITY,)))

    fixes = (await note_detail(harness, practice, note_id))["fixes"]

    shown = [(item["group"], item["text"], item["detail"], item["provider_detail"], item["listing"]) for item in fixes]
    assert shown == [
        ("missing", UNSIGNED, None, None, None),
        ("necessity", NECESSITY_WORDS, WEAK, WEAK, None),
        ("finding", UNADDRESSED, None, None, LISTED_FINDING),
    ]


async def test_the_provider_reads_the_same_layout_and_each_item_sent_stays_asked_under_its_own_key(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report((_necessity(WEAK),), (NO_NECESSITY,)))
    fixes = (await note_detail(harness, practice, note_id))["fixes"]

    sent = await _send_fixes(harness, practice, note_id, [(item["key"], item["text"]) for item in fixes])

    assert sent.status_code == 200, sent.text
    after = (await note_detail(harness, practice, note_id))["fixes"]
    assert [(item["key"], item["asked"]) for item in after] == [(item["key"], True) for item in fixes]
    provider = await provider_session(harness, harness.messenger.last_fragment())
    [request] = await provider_requests(harness, provider)
    assert [(line["section"], line["text"], line["detail"], line["listing"]) for line in request["fixes"]] == [
        ("missing", UNSIGNED, None, None),
        ("necessity", NECESSITY_WORDS, WEAK, None),
        ("finding", UNADDRESSED, None, LISTED_FINDING),
    ]
    assert [(item["text"], item.get("detail"), item.get("listing")) for item in request["questions"]] == [
        (UNSIGNED, None, None),
        (NECESSITY_WORDS, WEAK, None),
        (UNADDRESSED, None, LISTED_FINDING),
    ]


async def test_a_weakness_in_billing_words_stays_with_the_coder_and_the_provider_reads_the_sentence_alone(
    harness, icd_catalog
):
    practice, note_id = await reviewed_note(harness, icd_catalog, _report((_necessity(UNDEFENDED),), (NO_NECESSITY,)))
    fixes = (await note_detail(harness, practice, note_id))["fixes"]
    [necessity] = [item for item in fixes if item["group"] == "necessity"]
    assert (necessity["detail"], necessity["provider_detail"]) == (UNDEFENDED, None)

    sent = await _send_fixes(harness, practice, note_id, [(necessity["key"], necessity["text"])])

    assert sent.status_code == 200, sent.text
    provider = await provider_session(harness, harness.messenger.last_fragment())
    [request] = await provider_requests(harness, provider)
    [line] = request["fixes"]
    [question] = request["questions"]
    assert (line["text"], line["detail"], question["text"]) == (NECESSITY_WORDS, None, NECESSITY_WORDS)
    assert "detail" not in question
    assert UNDEFENDED not in json.dumps(request)
