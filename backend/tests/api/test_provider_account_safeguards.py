from datetime import timedelta

from sqlalchemy import select

from app.core.db import SessionFactory
from app.core.deps import SIGNED_IN_CLAIM
from app.core.security import issue_token, read_token
from app.models import InboxItem, PracticeMembership, ProviderAttestation, utcnow
from app.services.attestations import ADDENDUM_ATTESTATION
from tests.api.provider_account_helpers import (
    ANSWERS,
    VARGA,
    account_signature,
    ask_questions,
    provider_account,
    provider_memberships,
    sign_in_path,
)
from tests.api.test_hq_admins import appoint, hq_of
from tests.builders import PASSWORD, practice_with_provider, reviewed_note
from tests.fakes import signature_data_url

STALE = timedelta(hours=13)
SIGNATURE = {"source": "typed", "typed_name": "Elena Varga", "image": signature_data_url()}


def _signed_in_long_ago(headers: dict[str, str]) -> dict[str, str]:
    claims = read_token(headers["Authorization"].removeprefix("Bearer "), "access")
    kept = {key: value for key, value in claims.items() if key not in ("typ", "sub", "iat", "exp")}
    kept[SIGNED_IN_CLAIM] = int((utcnow() - STALE).timestamp())
    return {"Authorization": f"Bearer {issue_token('access', claims['sub'], 15, **kept)}"}


async def _sign(harness, signer, request_id, signature_id):
    body = {
        "items": [{"request_id": request_id, "answers": ANSWERS}],
        "confirmed": True,
        "attestation": ADDENDUM_ATTESTATION,
        "signature_id": signature_id,
    }
    return await harness.client.post("/api/my-notes/sign", headers=signer, json=body)


async def test_signing_from_an_account_needs_a_sign_in_from_the_last_twelve_hours(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await provider_account(harness, practice)
    request_id = await ask_questions(harness, practice, note_id)

    signature_id = await account_signature(harness, provider)
    stale = _signed_in_long_ago(provider)

    refused = await _sign(harness, stale, request_id, signature_id)
    drafted = await harness.client.post("/api/my-notes/signature/drafts", headers=stale, json=SIGNATURE)

    assert (refused.status_code, refused.json()["error"]) == (403, "sign_in_again")
    assert drafted.status_code == 403
    async with SessionFactory() as db:
        assert await db.scalar(select(ProviderAttestation)) is None


async def test_an_account_statement_names_the_login_that_signed_it(harness, icd_catalog):
    practice, note_id = await reviewed_note(harness, icd_catalog)
    provider = await provider_account(harness, practice)
    request_id = await ask_questions(harness, practice, note_id)

    signed = await _sign(harness, provider, request_id, await account_signature(harness, provider))

    assert signed.status_code == 200, signed.text
    [membership] = await provider_memberships()
    async with SessionFactory() as db:
        attestation = await db.scalar(select(ProviderAttestation))
    assert (attestation.via, attestation.user_id) == ("account", membership.user_id)


async def test_a_provider_never_reads_notices_meant_for_staff(harness):
    practice = await practice_with_provider(harness)
    provider = await provider_account(harness, practice)
    [membership] = await provider_memberships()
    async with SessionFactory() as db:
        db.add(
            InboxItem(
                user_id=membership.user_id,
                practice_id=practice.id,
                kind="mentioned",
                actor_name="Sam",
                payload={"comment_id": "comment-1", "on": "note"},
            )
        )
        await db.commit()

    page = await harness.client.get("/api/inbox", headers=provider)
    count = await harness.client.get("/api/inbox/count", headers=provider)

    assert (page.json()["total"], page.json()["items"], count.json()["unread"]) == (0, [], 0)


async def test_hq_cannot_make_a_provider_sign_in_an_admin(harness):
    practice = await practice_with_provider(harness)
    await provider_account(harness, practice)
    hq = await hq_of(harness, practice)

    refused = await appoint(harness, hq, practice.id, email=VARGA, name="Elena Varga")

    assert refused.status_code == 409, refused.text
    async with SessionFactory() as db:
        roles = list(
            await db.scalars(select(PracticeMembership.role).where(PracticeMembership.provider_id.is_not(None)))
        )
    assert roles == ["provider"]


async def test_an_admin_resets_a_providers_two_step(harness):
    practice = await practice_with_provider(harness)
    await provider_account(harness, practice)

    reset = await harness.client.post(sign_in_path(practice.provider_id, "/reset-two-step"), headers=practice.admin)

    assert reset.status_code == 204, reset.text
    login = await harness.client.post("/api/auth/login", json={"email": VARGA, "password": PASSWORD})
    assert login.json()["mfa"] == "setup"
