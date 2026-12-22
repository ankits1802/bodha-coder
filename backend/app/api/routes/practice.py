from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select

from app.api.bodies import (
    AccessLogExportBody,
    ChecksBody,
    ImportBody,
    MipsBody,
    PayerBody,
    ProviderBody,
    ReviewSettingsBody,
    SectionBody,
    SecurityBody,
)
from app.api.body_limits import CSV_REQUEST_BYTES
from app.api.responses.base import Created, ExactRoute, file_download
from app.api.responses.practice import (
    AccessLogPage,
    ImportedProviders,
    MipsChoice,
    MipsOverview,
    PayerOption,
    Place,
    PracticeSetup,
    ProviderRemoval,
    SpecialtyOption,
)
from app.api.responses.practice import Provider as ProviderView
from app.api.responses.review_records import ReviewSettings
from app.api.search_bodies import TEXT_FREE, AccessLogSearchBody
from app.api.wiring import Mail
from app.codes.specialties import SPECIALTIES
from app.core.deps import Actor, Db, require
from app.core.roles import ADMINS, COMPLIANCE, STAFF_ROLES
from app.models import PlaceOfService, Provider, utcnow
from app.services import (
    access_log_reports,
    auto_assignment,
    first_run,
    mips_lists,
    payers,
    practice_setup,
    provider_accounts,
    provider_removal,
)
from app.services.access_log_reports import AccessLogFilter
from app.services.provider_details import details_view

router = APIRouter(tags=["practice"], route_class=ExactRoute)
Admin = Annotated[Actor, Depends(require(*ADMINS))]
Auditor = Annotated[Actor, Depends(require(*COMPLIANCE))]
Staff = Annotated[Actor, Depends(require(*STAFF_ROLES))]
ADMIN_ONLY = {"email": None, "phone": None}
ADMIN_ONLY_DETAILS = {"license_number": None, "license_state": None, "dea_number": None}


@router.get("/practice/setup", response_model=PracticeSetup)
async def setup(db: Db, actor: Admin) -> dict[str, Any]:
    practice = actor.own_practice
    return {
        **await practice_setup.setup_overview(db, practice),
        "security": {
            "mfa_roles": practice.mfa_roles,
            "idle_minutes": practice.idle_minutes,
            "access_log_years": practice.access_log_years,
        },
        "review": practice_setup.review_settings(practice),
        "coders": [asdict(coder) for coder in await auto_assignment.active_coders(db, practice.id)],
    }


@router.put("/practice/setup/{section}", status_code=204)
async def save_section(section: str, body: SectionBody, db: Db, actor: Admin) -> None:
    await practice_setup.save_section(db, actor, section, body.values)


@router.put("/practice/checks", status_code=204)
async def save_checks(body: ChecksBody, db: Db, actor: Admin) -> None:
    await practice_setup.save_checks(db, actor, body.checks)


@router.put("/practice/security", status_code=204)
async def save_security(body: SecurityBody, db: Db, actor: Admin) -> None:
    await practice_setup.save_security(
        db, actor, mfa_roles=body.mfa_roles, idle_minutes=body.idle_minutes, access_log_years=body.access_log_years
    )


@router.put("/practice/first-run/dismissed", status_code=204)
async def dismiss_first_run(db: Db, actor: Admin) -> None:
    await first_run.dismiss_first_run(db, actor)


@router.put("/practice/review-settings", response_model=ReviewSettings)
async def save_review_settings(body: ReviewSettingsBody, db: Db, actor: Admin) -> dict[str, Any]:
    values = practice_setup.ReviewSettingValues(**body.model_dump())
    return await practice_setup.save_review_settings(db, actor, values)


@router.get("/payers", response_model=list[PayerOption])
async def active_payers(actor: Staff) -> list[dict[str, Any]]:
    practice = actor.practice
    listed = payers.payer_list(practice) if practice is not None else []
    return [
        {"id": payer["id"], "name": payer["name"], "plan_type": payer.get("plan_type")}
        for payer in listed
        if payer.get("active")
    ]


@router.post("/practice/payers", response_model=Created)
async def add_payer(body: PayerBody, db: Db, actor: Admin) -> dict[str, str]:
    payer = await payers.add_payer(db, actor, body.model_dump())
    return {"id": payer["id"]}


@router.put("/practice/payers/{payer_key}", status_code=204)
async def change_payer(payer_key: str, body: PayerBody, db: Db, actor: Admin) -> None:
    await payers.change_payer(db, actor, payer_key, body.model_dump())


@router.delete("/practice/payers/{payer_key}", status_code=204)
async def remove_payer(payer_key: str, db: Db, actor: Admin) -> None:
    await payers.remove_payer(db, actor, payer_key)


@router.get("/providers", response_model=list[ProviderView])
async def providers(db: Db, actor: Staff) -> list[dict[str, Any]]:
    listed = select(Provider).where(Provider.practice_id == actor.practice_id, Provider.removed_at.is_(None))
    rows = list((await db.scalars(listed.order_by(Provider.name))).all())
    sign_ins = await provider_accounts.provider_sign_ins(db, actor.practice_id)
    sees_all = actor.role in ADMINS
    emails = await provider_accounts.other_sign_in_emails(db, rows) if sees_all else {}
    return [
        {
            **{
                field: getattr(row, field)
                for field in (
                    "id",
                    "name",
                    "last_name",
                    "first_name",
                    "name_suffix",
                    "credential",
                    "specialty",
                    "npi",
                    "place_code",
                    "email",
                    "phone",
                    "channel",
                    "active",
                    "payer",
                )
            },
            **({} if sees_all else ADMIN_ONLY),
            "details": details_view(row.details or {}) | ({} if sees_all else ADMIN_ONLY_DETAILS),
            "sign_in": sign_ins.get(row.id),
            "sign_in_email": emails.get(row.id),
        }
        for row in rows
    ]


@router.post("/providers", response_model=Created)
async def add_provider(body: ProviderBody, db: Db, mail: Mail, actor: Admin) -> dict[str, str]:
    provider = await practice_setup.save_provider(db, mail, actor, body.model_dump(), provider_id=None)
    return {"id": provider.id}


@router.put("/providers/{provider_id}", status_code=204)
async def edit_provider(provider_id: str, body: ProviderBody, db: Db, mail: Mail, actor: Admin) -> None:
    await practice_setup.save_provider(db, mail, actor, body.model_dump(), provider_id=provider_id)


@router.delete("/providers/{provider_id}", response_model=ProviderRemoval)
async def remove_provider(provider_id: str, db: Db, actor: Admin) -> dict[str, str]:
    return {"outcome": await provider_removal.remove_provider(db, actor, provider_id)}


@router.post("/providers/{provider_id}/sign-in", status_code=204)
async def invite_provider(provider_id: str, db: Db, mail: Mail, actor: Admin) -> None:
    await provider_accounts.invite_provider(db, mail, actor, provider_id)


@router.post("/providers/{provider_id}/sign-in/resend", status_code=204)
async def resend_provider_invite(provider_id: str, db: Db, mail: Mail, actor: Admin) -> None:
    await provider_accounts.resend_provider_invite(db, mail, actor, provider_id)


@router.post("/providers/{provider_id}/sign-in/reset-two-step", status_code=204)
async def reset_provider_two_step(provider_id: str, db: Db, actor: Admin) -> None:
    await provider_accounts.reset_provider_two_step(db, actor, provider_id)


@router.delete("/providers/{provider_id}/sign-in", status_code=204)
async def remove_provider_sign_in(provider_id: str, db: Db, actor: Admin) -> None:
    await provider_accounts.remove_provider_sign_in(db, actor, provider_id)


@router.post("/providers/import", response_model=ImportedProviders, max_body_size=CSV_REQUEST_BYTES)
async def import_providers(body: ImportBody, db: Db, actor: Admin) -> dict[str, int]:
    imported = await practice_setup.import_providers(db, actor, body.csv)
    return {"imported": imported}


@router.get("/places", response_model=list[Place])
async def places(db: Db, actor: Staff) -> list[dict[str, str]]:
    rows = await db.scalars(select(PlaceOfService).where(PlaceOfService.active.is_(True)).order_by(PlaceOfService.code))
    return [{"code": row.code, "name": row.name} for row in rows]


@router.get("/specialties", response_model=list[SpecialtyOption])
async def specialties(actor: Staff) -> list[dict[str, str]]:
    return [{"name": specialty.name, "covers": specialty.covers} for specialty in SPECIALTIES]


@router.get("/mips", response_model=MipsOverview)
async def mips(db: Db, actor: Admin) -> dict[str, Any]:
    return await mips_lists.mips_overview(db, actor.practice_id)


@router.put("/mips", response_model=MipsChoice)
async def save_mips(body: MipsBody, db: Db, actor: Admin) -> dict[str, list[str]]:
    chosen = await mips_lists.save_mips(db, actor, measure_ids=body.measure_ids, expected=body.expected_measure_ids)
    return {"measure_ids": chosen}


@router.get("/access-log", response_model=AccessLogPage, dependencies=[TEXT_FREE])
async def access_log(
    *,
    db: Db,
    actor: Auditor,
    start: date | None = None,
    end: date | None = None,
    user_id: Annotated[str | None, Query(max_length=36)] = None,
    action: Annotated[str | None, Query(max_length=40)] = None,
    note_id: Annotated[str | None, Query(max_length=36)] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    chosen = AccessLogFilter(start, end, user_id, action, note_id)
    return await access_log_reports.access_log_page(db, actor, chosen, offset=offset)


@router.post("/access-log/search", response_model=AccessLogPage)
async def search_access_log(body: AccessLogSearchBody, db: Db, actor: Auditor) -> dict[str, Any]:
    chosen = AccessLogFilter(**body.model_dump(exclude={"offset"}))
    return await access_log_reports.access_log_page(db, actor, chosen, offset=body.offset)


@router.post("/access-log/export", **file_download("text/csv"))
async def export_access_log(body: AccessLogExportBody, db: Db, actor: Auditor) -> Response:
    content = await access_log_reports.access_log_csv(db, actor, AccessLogFilter(**body.model_dump()))
    name = f"bodha-access-log-{utcnow():%Y%m%d-%H%M}.csv"
    return Response(content, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})
