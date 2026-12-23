from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, Subquery, distinct, false, func, select, true, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import Invalid, NotFound
from app.core.model_prices import usd_from_microusd
from app.models import Analysis, Note, Organization, Practice, Provider, SourceRead
from app.models.file_reads import FileRead
from app.models.quality import AuditProject, AuditRuleDraft, EvalRun
from app.models.rule_answers import AuditRuleCheck
from app.services.plans import PER_CHART
from app.services.service_tiers import TIER_RATES_CENTS

__all__ = [
    "CALLS",
    "CONSUMED_TOKENS",
    "SPEND_TIME_ZONE",
    "PracticeRef",
    "SpendRow",
    "SpendScope",
    "expenditure",
    "month_to_date",
    "range_bounds",
    "spend_figures",
    "spend_report",
    "spend_since",
]

SPEND_TIME_ZONE = "UTC"
COST_PER_NOTE_PLACES = 4
CONSUMED_TOKENS = func.coalesce(Analysis.input_tokens, 0) + func.coalesce(Analysis.output_tokens, 0) > 0


def _model_calls() -> Subquery:
    reads = select(
        Analysis.id,
        Analysis.note_id,
        func.coalesce(Analysis.finished_at, Analysis.started_at, Analysis.requested_at).label("spent_at"),
        Analysis.model,
        Analysis.input_tokens,
        Analysis.output_tokens,
        Analysis.cost_microusd,
        true().label("is_read"),
    )
    checks = select(
        AuditRuleCheck.id,
        AuditRuleCheck.note_id,
        func.coalesce(AuditRuleCheck.finished_at, AuditRuleCheck.started_at, AuditRuleCheck.requested_at).label(
            "spent_at"
        ),
        AuditRuleCheck.model,
        AuditRuleCheck.input_tokens,
        AuditRuleCheck.output_tokens,
        AuditRuleCheck.cost_microusd,
        false().label("is_read"),
    )
    return union_all(reads, checks).subquery("model_calls")


CALLS = _model_calls()
CALL_TOKENS = func.coalesce(CALLS.c.input_tokens, 0) + func.coalesce(CALLS.c.output_tokens, 0) > 0


@dataclass(frozen=True)
class PracticeRef:
    id: str
    name: str
    plan: str
    tier: str = ""
    custom_rate: int | None = None


@dataclass(frozen=True)
class SpendRow:
    practice_id: str
    practice_name: str
    plan: str
    provider_id: str
    provider_name: str
    analyses: int
    notes: int
    input_tokens: int
    output_tokens: int
    cost_microusd: int
    unpriced: int
    tier: str = ""
    custom_rate: int | None = None
    project_id: str | None = None
    project_name: str | None = None


@dataclass(frozen=True)
class SpendScope:
    practice_id: str | None = None
    organization_id: str | None = None


async def expenditure(db: AsyncSession, *, start: date, end: date, scope: SpendScope) -> dict[str, Any]:
    since, until = range_bounds(start, end)
    conditions = [CALLS.c.spent_at >= since, CALLS.c.spent_at < until]
    reads = [FileRead.created_at >= since, FileRead.created_at < until]
    listed = await _practices(db, scope)
    scoped: list[str] | None = None
    if scope.practice_id is not None or scope.organization_id is not None:
        if scope.organization_id is not None and await db.get(Organization, scope.organization_id) is None:
            raise NotFound("organization not found")
        if scope.practice_id is not None and not listed:
            raise NotFound("practice not found")
        scoped = [practice.id for practice in listed]
        conditions.append(Note.practice_id.in_(scoped))
        reads.append(FileRead.practice_id.in_(scoped))
    return {
        "from": start.isoformat(),
        "to": end.isoformat(),
        "time_zone": SPEND_TIME_ZONE,
        **spend_report(await _spend_rows(db, conditions), listed),
        "unpriced_models": await _unpriced_models(db, conditions),
        "file_reads": await _file_read_spend(db, reads),
        "other_calls": await _other_calls(db, (since, until), scoped),
    }


async def _other_calls(db: AsyncSession, bounds: tuple[datetime, datetime], scoped: list[str] | None) -> dict[str, Any]:
    drafted = AuditRuleDraft.created_at
    finished = func.coalesce(EvalRun.finished_at, EvalRun.created_at)
    asked = func.coalesce(SourceRead.finished_at, SourceRead.started_at, SourceRead.requested_at)
    drafts = [drafted >= bounds[0], drafted < bounds[1]]
    splits = [asked >= bounds[0], asked < bounds[1], _tokens_of(SourceRead) > 0]
    runs = [finished >= bounds[0], finished < bounds[1]]
    if scoped is not None:
        drafts.append(AuditRuleDraft.practice_id.in_(scoped))
        runs.append(EvalRun.practice_id.in_(scoped))
        splits.append(SourceRead.practice_id.in_(scoped))
    return {
        "rule_drafts": await _table_spend(db, AuditRuleDraft, drafts),
        "evaluations": await _evaluation_spend(db, runs),
        "file_splits": await _table_spend(db, SourceRead, splits),
    }


def _tokens_of(table: type[AuditRuleDraft] | type[SourceRead]) -> ColumnElement[int]:
    return func.coalesce(table.input_tokens, 0) + func.coalesce(table.output_tokens, 0)


async def _table_spend(
    db: AsyncSession, table: type[AuditRuleDraft] | type[SourceRead], conditions: list[ColumnElement[bool]]
) -> dict[str, Any]:
    query = select(
        func.count(table.id),
        func.coalesce(func.sum(table.input_tokens), 0),
        func.coalesce(func.sum(table.output_tokens), 0),
        func.coalesce(func.sum(table.cost_microusd), 0),
        func.count(table.id).filter(table.cost_microusd.is_(None)),
    ).where(*conditions)
    calls, input_tokens, output_tokens, cost, unpriced = (int(value) for value in (await db.execute(query)).one())
    return _call_spend(calls, input_tokens, output_tokens, cost, unpriced)


async def _evaluation_spend(db: AsyncSession, conditions: list[ColumnElement[bool]]) -> dict[str, Any]:
    runs = await db.scalars(select(EvalRun.results).where(*conditions))
    cases = [case for results in runs for case in results or [] if isinstance(case, dict) and _spent(case)]
    return _call_spend(
        len(cases),
        sum(int(case.get("input_tokens") or 0) for case in cases),
        sum(int(case.get("output_tokens") or 0) for case in cases),
        sum(int(case.get("cost_microusd") or 0) for case in cases),
        sum(case.get("cost_microusd") is None for case in cases),
    )


def _spent(case: dict[str, Any]) -> bool:
    return bool(case.get("input_tokens") or case.get("output_tokens"))


def _call_spend(calls: int, input_tokens: int, output_tokens: int, cost: int, unpriced: int) -> dict[str, Any]:
    return {
        "calls": calls,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": usd_from_microusd(cost),
        "unpriced_calls": unpriced,
    }


async def _practices(db: AsyncSession, scope: SpendScope) -> list[PracticeRef]:
    query = select(Practice.id, Practice.name, Practice.plan, Practice.service_tier, Practice.chart_rate_cents)
    query = query.order_by(Practice.name, Practice.id)
    if scope.practice_id is not None:
        query = query.where(Practice.id == scope.practice_id)
    if scope.organization_id is not None:
        query = query.where(Practice.organization_id == scope.organization_id)
    rows = await db.execute(query)
    return [PracticeRef(*row) for row in rows.tuples()]


async def month_to_date(db: AsyncSession, today: date) -> dict[str, Any]:
    report = await expenditure(db, start=today.replace(day=1), end=today, scope=SpendScope())
    totals, reads, others = report["totals"], report["file_reads"], report["other_calls"].values()
    cost = sum(figures["cost_usd"] for figures in (totals, reads, *others))
    unpriced = totals["unpriced_analyses"] + reads["unpriced_reads"] + sum(calls["unpriced_calls"] for calls in others)
    return {"from": report["from"], "to": report["to"], "cost_usd": round(cost, 2), "unpriced_analyses": unpriced}


async def spend_since(db: AsyncSession, since: datetime) -> dict[str, Any]:
    return spend_figures(await _spend_rows(db, [CALLS.c.spent_at >= since]))


def spend_report(rows: list[SpendRow], practices: Sequence[PracticeRef] = ()) -> dict[str, Any]:
    groups: dict[str, list[SpendRow]] = {}
    for row in rows:
        groups.setdefault(row.practice_id, []).append(row)
    ordered = sorted(groups.values(), key=lambda group: _rank(sum(row.cost_microusd for row in group), group[0]))
    used = [_practice_view(_practice_of(group[0]), group) for group in ordered]
    idle = [_practice_view(practice, []) for practice in practices if practice.id not in groups]
    return {
        "totals": spend_figures(rows),
        "practices": used + sorted(idle, key=lambda view: (view["name"], view["id"])),
    }


def spend_figures(rows: list[SpendRow]) -> dict[str, Any]:
    cost = sum(row.cost_microusd for row in rows)
    notes = sum(row.notes for row in rows)
    unpriced = sum(row.unpriced for row in rows)
    per_note = None if unpriced or not notes else usd_from_microusd(Decimal(cost) / notes, places=COST_PER_NOTE_PLACES)
    return {
        "analyses": sum(row.analyses for row in rows),
        "notes": notes,
        "input_tokens": sum(row.input_tokens for row in rows),
        "output_tokens": sum(row.output_tokens for row in rows),
        "cost_usd": usd_from_microusd(cost),
        "cost_per_note_usd": per_note,
        "unpriced_analyses": unpriced,
    }


def _practice_of(row: SpendRow) -> PracticeRef:
    return PracticeRef(row.practice_id, row.practice_name, row.plan, row.tier, row.custom_rate)


def _chart_rate(practice: PracticeRef) -> int | None:
    if practice.plan != PER_CHART:
        return None
    return practice.custom_rate if practice.custom_rate is not None else TIER_RATES_CENTS.get(practice.tier)


def _practice_view(practice: PracticeRef, group: list[SpendRow]) -> dict[str, Any]:
    return {
        "id": practice.id,
        "name": practice.name,
        "plan": practice.plan,
        "chart_rate_cents": _chart_rate(practice),
        **spend_figures(group),
        "providers": _providers(group),
        "work": _work(group),
    }


def _providers(group: list[SpendRow]) -> list[dict[str, Any]]:
    found = _grouped(group, lambda row: (row.provider_id, row.provider_name))
    ordered = sorted(found.items(), key=lambda item: (-_cost(item[1]), item[0][1], item[0][0]))
    return [{"id": key[0], "name": key[1], **spend_figures(rows)} for key, rows in ordered]


def _work(group: list[SpendRow]) -> list[dict[str, Any]]:
    found = _grouped(group, lambda row: (row.project_id, row.project_name))
    ordered = sorted(found.items(), key=lambda item: (item[0][0] is not None, -_cost(item[1]), item[0][1] or ""))
    return [{"project_id": key[0], "project_name": key[1], **spend_figures(rows)} for key, rows in ordered]


def _grouped(
    group: list[SpendRow], key: Callable[[SpendRow], tuple[Any, Any]]
) -> dict[tuple[Any, Any], list[SpendRow]]:
    found: dict[tuple[Any, Any], list[SpendRow]] = {}
    for row in group:
        found.setdefault(key(row), []).append(row)
    return found


def _cost(rows: list[SpendRow]) -> int:
    return sum(row.cost_microusd for row in rows)


def _rank(cost: int, row: SpendRow) -> tuple[int, str, str]:
    return -cost, row.practice_name, row.practice_id


def range_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    if end < start:
        raise Invalid("the range must end on or after the day it starts")
    return _midnight(start), _midnight(end + timedelta(days=1))


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=UTC)


async def _spend_rows(db: AsyncSession, conditions: list[ColumnElement[bool]]) -> list[SpendRow]:
    rows = await db.execute(
        select(
            Note.practice_id,
            Practice.name,
            Practice.plan,
            Note.provider_id,
            Provider.name,
            func.count(CALLS.c.id).filter(CALLS.c.is_read),
            func.count(distinct(CALLS.c.note_id)),
            func.coalesce(func.sum(CALLS.c.input_tokens), 0),
            func.coalesce(func.sum(CALLS.c.output_tokens), 0),
            func.coalesce(func.sum(CALLS.c.cost_microusd), 0),
            func.count(CALLS.c.id).filter(CALLS.c.cost_microusd.is_(None)),
            Practice.service_tier,
            Practice.chart_rate_cents,
            Note.project_id,
            AuditProject.name,
        )
        .select_from(CALLS)
        .join(Note, Note.id == CALLS.c.note_id)
        .join(Practice, Practice.id == Note.practice_id)
        .join(Provider, Provider.id == Note.provider_id)
        .outerjoin(AuditProject, AuditProject.id == Note.project_id)
        .where(CALL_TOKENS, *conditions)
        .group_by(
            Note.practice_id,
            Practice.name,
            Practice.plan,
            Practice.service_tier,
            Practice.chart_rate_cents,
            Note.provider_id,
            Provider.name,
            Note.project_id,
            AuditProject.name,
        )
    )
    return [_spend_row(tuple(row)) for row in rows.all()]


def _spend_row(values: tuple[Any, ...]) -> SpendRow:
    names, counts, (tier, custom_rate, project_id, project_name) = values[:5], values[5:11], values[11:]
    return SpendRow(
        *names,
        *(int(count) for count in counts),
        tier=tier,
        custom_rate=custom_rate,
        project_id=project_id,
        project_name=project_name,
    )


async def _file_read_spend(db: AsyncSession, conditions: list[ColumnElement[bool]]) -> dict[str, Any]:
    row = (
        await db.execute(
            select(
                func.count(FileRead.id),
                func.coalesce(func.sum(FileRead.input_tokens), 0),
                func.coalesce(func.sum(FileRead.output_tokens), 0),
                func.coalesce(func.sum(FileRead.cost_microusd), 0),
                func.count(FileRead.id).filter(FileRead.cost_microusd.is_(None)),
            ).where(*conditions)
        )
    ).one()
    reads, input_tokens, output_tokens, cost, unpriced = (int(value) for value in row)
    return {
        "reads": reads,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": usd_from_microusd(cost),
        "unpriced_reads": unpriced,
    }


async def _unpriced_models(db: AsyncSession, conditions: list[ColumnElement[bool]]) -> list[str]:
    models = await db.scalars(
        select(CALLS.c.model)
        .distinct()
        .select_from(CALLS)
        .join(Note, Note.id == CALLS.c.note_id)
        .where(CALL_TOKENS, CALLS.c.cost_microusd.is_(None), CALLS.c.model.is_not(None), *conditions)
        .order_by(CALLS.c.model)
    )
    return [model for model in models.all() if model is not None]
