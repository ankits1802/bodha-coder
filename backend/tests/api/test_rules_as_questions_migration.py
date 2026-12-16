from sqlalchemy import select

from app.core.db import SessionFactory
from app.models import new_id
from app.models.quality import RULE_APPROVED, RULE_REMOVED, AuditProjectRule, AuditRuleHit
from tests.api.audit_helpers import project_id, read_audit_note
from tests.api.rule_helpers import drafted, drafted_rule, rules_beside
from tests.builders import practice_with_provider
from tests.migrations.test_0056_rules_as_questions import FOUR_SYSTEMS, MIGRATION


async def test_the_conversion_rewrites_the_stored_rules_removes_folded_parts_and_forgets_their_hits(
    harness, icd_catalog, text_model
):
    practice = await practice_with_provider(harness)
    project = await project_id(harness, practice)
    note = await read_audit_note(harness, practice, icd_catalog, project, 1)
    unsigned = drafted_rule("required_element_absent", "Flag unsigned notes.", element="signature")
    [kept] = (await drafted(harness, practice, project, text_model, "Flag unsigned notes.", rules=[unsigned]))["rules"]
    exam, billed = await rules_beside(
        kept["id"], [("exam_systems_below", {"count": 4}), ("billed_code_in", {"codes": ["99214"]})]
    )
    [combined] = await rules_beside(kept["id"], [("all_of", {"rule_ids": [exam, billed]})])
    async with SessionFactory() as db:
        stored = await db.get_one(AuditProjectRule, combined)
        stored.status, stored.approved_by, stored.approved_at = RULE_APPROVED, stored.created_by, stored.created_at
        db.add_all(
            [
                AuditRuleHit(id=new_id(), practice_id=practice.id, project_id=project, rule_id=rule, note_id=note)
                for rule in (combined, kept["id"])
            ]
        )
        await db.commit()

    async with SessionFactory() as db:
        await db.run_sync(lambda session: MIGRATION.convert(session.connection()))
        await db.commit()

    async with SessionFactory() as db:
        rows = (await db.scalars(select(AuditProjectRule).where(AuditProjectRule.project_id == project))).all()
        hits = (await db.scalars(select(AuditRuleHit.rule_id))).all()
    seen = {rule.id: (rule.kind, rule.params, rule.status) for rule in rows}
    assert seen == {
        kept["id"]: ("required_element_absent", {"element": "signature"}, "proposed"),
        exam: ("custom", {"question": FOUR_SYSTEMS, "codes": []}, RULE_REMOVED),
        billed: ("billed_code_in", {"codes": ["99214"]}, RULE_REMOVED),
        combined: ("custom", {"question": FOUR_SYSTEMS, "codes": ["99214"]}, RULE_APPROVED),
    }
    assert hits == [kept["id"]]
