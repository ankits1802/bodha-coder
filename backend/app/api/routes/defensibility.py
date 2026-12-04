from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import Response

from app.api.blinding import SightedReader
from app.api.responses.base import ExactRoute, file_download
from app.api.responses.defensibility import CopiedPatternDetail, CopiedTemplate, CopiedTextMonth, FlaggedDays, NoteDay
from app.api.responses.insights import EmMix
from app.api.routes.billing import INSIGHT_PERIODS
from app.api.wiring import Store
from app.codes.em_benchmarks import EmBenchmarks, default_em_benchmarks
from app.core.calendar import month_of, today_in
from app.core.deps import Actor, Db, require
from app.core.errors import Invalid
from app.core.roles import COMPLIANCE, INSIGHT_READERS
from app.services import copied_text_report, day_checks, defense_packet, em_mix

router = APIRouter(tags=["defensibility"], route_class=ExactRoute)
ComplianceReader = Annotated[Actor, Depends(require(*COMPLIANCE))]
COPIED_TEXT = "/compliance/copied-text"
LARGEST_ID = 2**63 - 1
ClusterId = Annotated[int, Path(ge=1, le=LARGEST_ID)]


def em_benchmark_data() -> EmBenchmarks:
    return default_em_benchmarks()


Benchmarks = Annotated[EmBenchmarks, Depends(em_benchmark_data)]


@router.get("/notes/{note_id}/defense-packet", **file_download("application/pdf"))
async def packet(note_id: str, db: Db, store: Store, actor: SightedReader) -> Response:
    built = await defense_packet.defense_packet(db, store, actor, note_id)
    disposition = f'attachment; filename="{built.file_name}"'
    return Response(built.content, media_type="application/pdf", headers={"Content-Disposition": disposition})


@router.get("/notes/{note_id}/day", response_model=NoteDay)
async def note_day(note_id: str, db: Db, actor: SightedReader) -> dict[str, Any]:
    return await day_checks.note_day(db, actor, note_id)


@router.get("/compliance/days", response_model=FlaggedDays)
async def flagged_days(
    db: Db,
    actor: ComplianceReader,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
) -> dict[str, Any]:
    return await day_checks.flagged_days(db, actor, start, end)


@router.get(COPIED_TEXT, response_model=CopiedTextMonth)
async def copied_text(db: Db, actor: ComplianceReader, month: str | None = None) -> dict[str, Any]:
    chosen = month or month_of(today_in(actor.zone))
    return await copied_text_report.copied_text_month(db, actor, chosen)


@router.get(f"{COPIED_TEXT}/{{cluster_id}}", response_model=CopiedPatternDetail)
async def copied_pattern(cluster_id: ClusterId, provider_id: str, db: Db, actor: ComplianceReader) -> dict[str, Any]:
    return await copied_text_report.copied_pattern(db, actor, cluster_id, provider_id)


@router.post(f"{COPIED_TEXT}/{{cluster_id}}/template", response_model=CopiedTemplate)
async def approve_template(cluster_id: ClusterId, db: Db, actor: ComplianceReader) -> dict[str, Any]:
    return await copied_text_report.approve_template(db, actor, cluster_id)


@router.get("/insights/em-mix", response_model=EmMix)
async def level_mix(
    db: Db,
    actor: Annotated[Actor, Depends(require(*INSIGHT_READERS))],
    benchmarks: Benchmarks,
    days: int = 30,
) -> dict[str, Any]:
    if days not in INSIGHT_PERIODS:
        raise Invalid(f"days must be one of {', '.join(str(period) for period in INSIGHT_PERIODS)}")
    end = today_in(actor.zone)
    start = end - timedelta(days=days - 1)
    return await em_mix.em_mix(db, actor.practice_id, benchmarks, start=start, end=end)
