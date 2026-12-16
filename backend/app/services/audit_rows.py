from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    ARRAY,
    ColumnElement,
    Integer,
    Select,
    String,
    Subquery,
    and_,
    case,
    cast,
    exists,
    func,
    literal,
    select,
)
from sqlalchemy.dialects.postgresql import JSONB, JSONPATH
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql.selectable import CTE

from app.codes.billing_codes import Code
from app.codes.em import EM_FAMILIES
from app.models import VOIDED, Analysis, CodeSet, Note, Suggestion
from app.models.quality import AuditCoderLevel
from app.models.review_rounds import BILLED_HIGHER, BILLED_LOWER, LEVEL_CORRECT
from app.models.tables import AUDITED
from app.services.audit_prices import inline_array, price_match, price_table, priced_on
from app.services.audit_verdicts import latest_visit_codes
from app.services.estimates import estimate_difference
from app.services.finding import VISIT_KIND
from app.services.same_visits import READ_STATUSES

__all__ = [
    "KEEP",
    "MODIFIER_KIND",
    "SUPPORTED_ACTIONS",
    "AuditVisit",
    "VisitGroup",
    "audit_rows",
    "audit_visits",
    "bodha_level",
    "failure_reasons",
    "level_difference",
    "plan_with_values",
    "visit_groups",
]

KEEP = "keep"
MODIFIER_KIND = "modifier"
ADD = "add"
SUPPORTED_ACTIONS = ("lower", "raise", "replace", "add")
BILLED = "billed"
FAILED = "failed"
MATERIALIZED = "MATERIALIZED"
CUSTOM_PLANS = ("plan_cache_mode", "force_custom_plan")
SCOPE, PLACE_TABLE = "audit_scope", "em_places"
EM_CODES = tuple(sorted(level.code for family in EM_FAMILIES for level in family.levels))
EM_LINE = "$[*] ? (@.code == $codes[*])"
EM_VARIABLES = json.dumps({"codes": EM_CODES})
VISIT = and_(Suggestion.analysis_id == Note.current_analysis_id, Suggestion.kind == VISIT_KIND)
EM_PLACES = {level.code: (family.id, index) for family in EM_FAMILIES for index, level in enumerate(family.levels)}


@dataclass(frozen=True)
class AuditVisit:
    note_id: str
    service_date: date
    patient_name: str | None
    birth_date: date | None
    file_name: str
    status: str
    level_group: str | None
    place_code: str
    analysis_id: str | None
    billed: str | None
    bodha: str | None
    coder: str | None
    read: bool
    audited: str | None
    outcome: str | None
    modifier_missing: bool

    @property
    def level(self) -> str | None:
        return self.audited or self.bodha

    def difference(self) -> Decimal | None:
        return level_difference(self.billed, self.level, self.place_code, self.service_date)


@dataclass(frozen=True)
class VisitGroup:
    project_id: str
    status: str
    read: bool
    level_group: str | None
    outcome: str | None
    billed: str | None
    bodha: str | None
    audited: str | None
    coder: str | None
    place_code: str
    priced_on: date
    visits: int

    def difference(self) -> Decimal | None:
        return level_difference(self.billed, self.audited or self.bodha, self.place_code, self.priced_on)


def level_difference(billed: str | None, bodha: str | None, place_code: str, day: date) -> Decimal | None:
    if not billed or not bodha:
        return None
    if bodha == billed:
        return Decimal(0)
    return estimate_difference((Code(bodha, "CPT"),), (Code(billed, "CPT"),), place_code, day)


def audit_rows(*conditions: ColumnElement[bool]) -> Select[tuple[object, ...]]:
    base = _base_rows(*conditions).cte().prefix_with(MATERIALIZED)
    audited, coder = _audited_outcomes(base), _latest_coder_levels(base)
    outcome = case((base.c.audited.is_(None), base.c.level_group), else_=audited.c.outcome)
    levels = base.outerjoin(audited, audited.c.note_id == base.c.note_id).outerjoin(
        coder, coder.c.note_id == base.c.note_id
    )
    return select(
        *base.c,
        coder.c.code.label("coder"),
        _modifier_missing(base).label("modifier_missing"),
        outcome.label("outcome"),
    ).select_from(levels)


def _audited_outcomes(base: CTE) -> Subquery:
    places, prices = _em_places(), price_table()
    audited, billed = places.alias("audited_place"), places.alias("billed_place")
    audited_price, billed_price = prices.alias("audited_price"), prices.alias("billed_price")
    place, day = base.c.place_code, base.c.service_date
    levels = (
        base.outerjoin(audited, audited.c.code == base.c.audited)
        .outerjoin(billed, billed.c.code == base.c.billed)
        .outerjoin(audited_price, price_match(audited_price, base.c.audited, place, day))
        .outerjoin(billed_price, price_match(billed_price, base.c.billed, place, day))
    )
    outcome = _outcome_of(base, (audited, billed), audited_price.c.amount - billed_price.c.amount)
    found = select(base.c.note_id, outcome.label("outcome")).select_from(levels)
    return found.where(base.c.audited.is_not(None)).subquery("audited_outcome")


def _outcome_of(base: CTE, places: tuple[CTE, CTE], gain: ColumnElement[Decimal]) -> Any:
    audited_place, billed_place = places
    group, billed, bodha, audited = base.c.level_group, base.c.billed, base.c.bodha, base.c.audited
    same = audited_place.c.family == billed_place.c.family
    return case(
        (and_(same, audited_place.c.rank == billed_place.c.rank), literal(LEVEL_CORRECT)),
        (and_(same, audited_place.c.rank < billed_place.c.rank), literal(BILLED_HIGHER)),
        (same, literal(BILLED_LOWER)),
        (billed.is_(None), literal(BILLED_LOWER)),
        (audited == bodha, group),
        (gain > 0, literal(BILLED_LOWER)),
        else_=literal(BILLED_HIGHER),
    )


def _em_places() -> CTE:
    codes = sorted(EM_PLACES)
    return select(
        func.unnest(inline_array(codes, ARRAY(String))).label("code"),
        func.unnest(inline_array([EM_PLACES[code][0] for code in codes], ARRAY(String))).label("family"),
        func.unnest(inline_array([EM_PLACES[code][1] for code in codes], ARRAY(Integer))).label("rank"),
    ).cte(PLACE_TABLE)


def _base_rows(*conditions: ColumnElement[bool]) -> Select[tuple[object, ...]]:
    chosen = (Note.project_id.is_not(None), Note.status != VOIDED, *conditions)
    scope = select(Note.id, Note.status).where(*chosen).cte(SCOPE)
    billed_set = _latest_billed_sets(select(scope.c.id))
    verdict = latest_visit_codes(select(scope.c.id).where(scope.c.status == AUDITED))
    return (
        select(
            Note.id.label("note_id"),
            Note.service_date,
            Note.patient_name,
            Note.patient_birth_date.label("birth_date"),
            Note.file_name,
            Note.status,
            Note.level_group,
            Note.place_code,
            Note.current_analysis_id.label("analysis_id"),
            func.coalesce(Suggestion.code_before, _first_em_code(billed_set.c.codes)).label("billed"),
            bodha_level().label("bodha"),
            and_(Note.status.in_(READ_STATUSES), Note.current_analysis_id.is_not(None)).label("read"),
            case((Note.status == AUDITED, verdict.c.visit_code), else_=None).label("audited"),
            Note.project_id,
        )
        .outerjoin(Suggestion, VISIT)
        .outerjoin(billed_set, billed_set.c.note_id == Note.id)
        .outerjoin(verdict, verdict.c.note_id == Note.id)
        .where(*chosen)
    )


async def plan_with_values(db: AsyncSession) -> None:
    await db.execute(select(func.set_config(*CUSTOM_PLANS, True)))


async def audit_visits(db: AsyncSession, *conditions: ColumnElement[bool]) -> list[AuditVisit]:
    rows = audit_rows(*conditions).subquery()
    await plan_with_values(db)
    found = await db.execute(
        select(*(rows.c[name] for name in AuditVisit.__dataclass_fields__)).order_by(
            rows.c.service_date, rows.c.patient_name, rows.c.note_id
        )
    )
    return [AuditVisit(*row) for row in found.tuples()]


async def visit_groups(db: AsyncSession, *conditions: ColumnElement[bool]) -> list[VisitGroup]:
    listed = audit_rows(*conditions).subquery()
    rows = select(*listed.c, priced_on(listed.c.service_date).label("priced_on")).subquery()
    keys = (
        rows.c.project_id,
        rows.c.status,
        rows.c.read,
        rows.c.level_group,
        rows.c.outcome,
        rows.c.billed,
        rows.c.bodha,
        rows.c.audited,
        rows.c.coder,
        rows.c.place_code,
        rows.c.priced_on,
    )
    await plan_with_values(db)
    found = await db.execute(select(*keys, func.count()).group_by(*keys))
    return [VisitGroup(*row) for row in found.tuples()]


async def failure_reasons(db: AsyncSession, project_id: str) -> list[tuple[str, int]]:
    last = (
        select(Analysis.error)
        .where(Analysis.note_id == Note.id, Analysis.status == FAILED)
        .order_by(Analysis.revision.desc())
        .limit(1)
        .correlate(Note)
        .scalar_subquery()
    )
    failed = select(func.coalesce(last, "").label("reason")).where(Note.project_id == project_id, Note.status == FAILED)
    reasons = failed.subquery()
    found = await db.execute(
        select(reasons.c.reason, func.count())
        .group_by(reasons.c.reason)
        .order_by(func.count().desc(), reasons.c.reason)
    )
    return [(reason, count) for reason, count in found.tuples()]


def bodha_level() -> ColumnElement[str | None]:
    return case(
        (Suggestion.action == KEEP, func.coalesce(Suggestion.code_after, Suggestion.code_before)),
        (Suggestion.action.in_(SUPPORTED_ACTIONS), Suggestion.code_after),
        else_=None,
    )


def _modifier_missing(base: CTE) -> ColumnElement[bool]:
    added = aliased(Suggestion, name="modifier_finding")
    found = exists().where(
        added.analysis_id == base.c.analysis_id,
        added.kind == MODIFIER_KIND,
        added.action == ADD,
    )
    return found.correlate(base)


def _latest_coder_levels(base: CTE) -> Subquery:
    in_project = and_(base.c.note_id == AuditCoderLevel.note_id, base.c.project_id == AuditCoderLevel.project_id)
    return (
        select(AuditCoderLevel.note_id, AuditCoderLevel.code)
        .join(base, in_project)
        .order_by(AuditCoderLevel.note_id, AuditCoderLevel.created_at.desc(), AuditCoderLevel.id.desc())
        .distinct(AuditCoderLevel.note_id)
        .subquery("coder_level")
    )


def _latest_billed_sets(note_ids: Select[tuple[str]]) -> Subquery:
    return (
        select(CodeSet.note_id, CodeSet.codes)
        .where(CodeSet.kind == BILLED, CodeSet.note_id.in_(note_ids))
        .order_by(CodeSet.note_id, CodeSet.revision.desc())
        .distinct(CodeSet.note_id)
        .subquery("billed_set")
    )


def _first_em_code(codes: ColumnElement[Any]) -> ColumnElement[str | None]:
    path = cast(literal(EM_LINE, literal_execute=True), JSONPATH)
    variables = cast(literal(EM_VARIABLES, literal_execute=True), JSONB)
    line = func.jsonb_path_query_first(codes, path, variables, type_=JSONB)
    return line["code"].astext
