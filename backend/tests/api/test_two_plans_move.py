import importlib.util
from pathlib import Path

from sqlalchemy import select, text

from app.core.db import SessionFactory
from app.models import Activity, Practice
from tests.builders import practice_with_provider

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
AS_BEFORE = "UPDATE practices SET service_tier = 'queries', chart_rate_cents = :rate WHERE id = :id"


def _migration(file_name: str = "0040_two_plans.py"):
    spec = importlib.util.spec_from_file_location(f"migration_{file_name[:4]}", VERSIONS / file_name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_0040_moves_each_coding_and_feedback_practice_to_complete_once_keeping_rate_and_features(harness):
    lakeside = await practice_with_provider(harness)
    hillside = await practice_with_provider(harness, name="Hillside", admin_email="admin@hillside.example.com")
    module = _migration()
    narrowed = _migration("0042_practice_tiers_only.py").PRACTICE_TIER_CHECK
    async with SessionFactory() as db:
        await db.execute(text(f"ALTER TABLE practices DROP CONSTRAINT {narrowed}"))
        await db.execute(text(AS_BEFORE), {"rate": None, "id": lakeside.id})
        await db.execute(text(AS_BEFORE), {"rate": 40, "id": hillside.id})
        checks_before = await db.scalar(select(Practice.checks).where(Practice.id == lakeside.id))
        connection = await db.connection()
        moved = await connection.run_sync(module.move_practices)
        again = await connection.run_sync(module.move_practices)
        practices = (await db.execute(select(Practice.id, Practice.service_tier, Practice.chart_rate_cents))).all()
        checks_after = await db.scalar(select(Practice.checks).where(Practice.id == lakeside.id))
        found = select(Activity.practice_id, Activity.actor_id, Activity.actor_name, Activity.detail, Activity.changes)
        records = (
            await db.execute(found.where(Activity.action == module.TIER_CHANGED).order_by(Activity.detail))
        ).all()
        blockers = await db.scalar(text(module.MOVED_RECORDS))
        await db.rollback()

    assert (sorted(moved), again) == (sorted([lakeside.id, hillside.id]), [])
    assert {row.id: (row.service_tier, row.chart_rate_cents) for row in practices} == {
        lakeside.id: ("complete", None),
        hillside.id: ("complete", 40),
    }
    assert checks_after == checks_before
    assert (checks_after["cdi"], checks_after.get("mips", False), checks_after.get("hcc", False)) == (
        True,
        False,
        False,
    )
    assert [tuple(row) for row in records] == [
        (hillside.id, None, "Bodha", "complete, 40 cents per chart", module.TIER_CHANGE),
        (lakeside.id, None, "Bodha", "complete, 50 cents per chart", module.TIER_CHANGE),
    ]
    assert blockers == 2
