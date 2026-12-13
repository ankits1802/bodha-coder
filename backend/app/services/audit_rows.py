from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import ColumnElement, Date, Select, and_, case, cast, column, func, select, true
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.codes.billing_codes import Code
from app.codes.em import EM_FAMILIES
from app.codes.fees import conversion_factor_changes
from app.models import VOIDED, Analysis, CodeSet, Note, Suggestion
from app.models.quality import AuditCoderLevel
from app.services.estimates import estimate_difference
from app.services.finding import VISIT_KIND
from app.services.same_visits import READ_STATUSES

__all__ = [
    "KEEP",
    "SUPPORTED_ACTIONS",
    "AuditVisit",
    "VisitGroup",
    "audit_rows",
    "audit_visits",
    "failure_reasons",
    "level_difference",
    "visit_groups",
]

KEEP = "keep"
SUPPORTED_ACTIONS = ("lower", "raise", "replace", "add")
BILLED = "billed"
FAILED = "failed"
EM_CODES = tuple(sorted(level.code for family in EM_FAMILIES for level in family.levels))
VISIT = and_(Suggestion.analysis_id == Note.current_analysis_id, Suggestion.kind == VISIT_KIND)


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

    def difference(self) -> Decimal | None:
        return level_difference(self.billed, self.bodha, self.place_code, self.service_date)


@dataclass(frozen=True)
class VisitGroup:
    project_id: str
    status: str
    read: bool
    level_group: str | None
    billed: str | None
    bodha: str | None
    coder: str | None
    place_code: str
    priced_on: date
    visits: int

    def difference(self) -> Decimal | None:
        return level_difference(self.billed, self.bodha, self.place_code, self.priced_on)


def level_difference(billed: str | None, bodha: str | None, place_code: str, day: date) -> Decimal | None:
    if not billed or not bodha:
        return None
    if bodha == billed:
        return Decimal(0)
    return estimate_difference((Code(bodha, "CPT"),), (Code(billed, "CPT"),), place_code, day)


def audit_rows(*conditions: ColumnElement[bool]) -> Select[tuple[object, ...]]:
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
            func.coalesce(Suggestion.code_before, _uploaded_level()).label("billed"),
            _bodha_level().label("bodha"),
            _coder_level().label("coder"),
            and_(Note.status.in_(READ_STATUSES), Note.current_analysis_id.is_not(None)).label("read"),
            Note.project_id,
        )
        .outerjoin(Suggestion, VISIT)
        .where(Note.project_id.is_not(None), Note.status != VOIDED, *conditions)
    )


async def audit_visits(db: AsyncSession, *conditions: ColumnElement[bool]) -> list[AuditVisit]:
    rows = audit_rows(*conditions).subquery()
    found = await db.execute(
        select(*(rows.c[name] for name in AuditVisit.__dataclass_fields__)).order_by(
            rows.c.service_date, rows.c.patient_name, rows.c.note_id
        )
    )
    return [AuditVisit(*row) for row in found.tuples()]


async def visit_groups(db: AsyncSession, *conditions: ColumnElement[bool]) -> list[VisitGroup]:
    listed = audit_rows(*conditions).subquery()
    rows = select(*listed.c, _priced_on(listed.c.service_date).label("priced_on")).subquery()
    keys = (
        rows.c.project_id,
        rows.c.status,
        rows.c.read,
        rows.c.level_group,
        rows.c.billed,
        rows.c.bodha,
        rows.c.coder,
        rows.c.place_code,
        rows.c.priced_on,
    )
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


def _priced_on(service_date: ColumnElement[date]) -> ColumnElement[date]:
    year_start = cast(func.date_trunc("year", service_date), Date)
    periods = [
        (and_(service_date >= day, service_date < date(day.year + 1, 1, 1)), day) for day in conversion_factor_changes()
    ]
    return case(*periods, else_=year_start) if periods else year_start


def _bodha_level() -> ColumnElement[str | None]:
    return case(
        (Suggestion.action == KEEP, func.coalesce(Suggestion.code_after, Suggestion.code_before)),
        (Suggestion.action.in_(SUPPORTED_ACTIONS), Suggestion.code_after),
        else_=None,
    )


def _coder_level() -> ColumnElement[str | None]:
    return (
        select(AuditCoderLevel.code)
        .where(AuditCoderLevel.project_id == Note.project_id, AuditCoderLevel.note_id == Note.id)
        .order_by(AuditCoderLevel.created_at.desc(), AuditCoderLevel.id.desc())
        .limit(1)
        .correlate(Note)
        .scalar_subquery()
    )


def _uploaded_level() -> ColumnElement[str | None]:
    latest = aliased(CodeSet)
    newest = (
        select(func.max(latest.revision))
        .where(latest.note_id == Note.id, latest.kind == BILLED)
        .correlate(Note)
        .scalar_subquery()
    )
    line = (
        func.jsonb_array_elements(CodeSet.codes)
        .table_valued(column("value", JSONB), with_ordinality="position")
        .render_derived(name="billed_line")
        .lateral()
    )
    code = line.c.value["code"].astext
    return (
        select(code)
        .select_from(CodeSet)
        .join(line, true())
        .where(CodeSet.note_id == Note.id, CodeSet.kind == BILLED, CodeSet.revision == newest, code.in_(EM_CODES))
        .order_by(line.c.position)
        .limit(1)
        .correlate(Note)
        .scalar_subquery()
    )
