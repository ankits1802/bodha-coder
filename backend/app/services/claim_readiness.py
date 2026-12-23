from __future__ import annotations

from app.codes.claim_fields import claim_needs
from app.codes.npi import is_valid_npi
from app.core.errors import Invalid
from app.services.billing_profile import missing_from_profile
from app.services.claim_drugs import drugs_by_line
from app.services.claim_inputs import (
    ClaimContext,
    ClaimSource,
    billing_party,
    claim_of,
    facility_of,
    filing_code,
    payer_of,
    provider_person,
)
from app.services.claim_snapshots import snapshot_codes
from app.services.claim_text import ZIP_PLUS_FOUR

__all__ = ["CHARGE_PREFIX", "FACILITY_ZIP", "NDC_PREFIX", "missing_items"]

CHARGE_PREFIX = "charge:"
NDC_PREFIX = "ndc:"
FACILITY_ZIP = "facility.zip"
MEDICAID_FILING = "MC"


def missing_items(context: ClaimContext, source: ClaimSource) -> tuple[str, ...]:
    found = [] if context.connection else ["connection"]
    found += missing_from_profile(context.profile)
    found += _provider_items(context, source)
    found += _payer_items(context, source)
    if source.detail is None:
        found.append("details")
    found += _visit_items(context, source)
    found += _code_items(context, source)
    return tuple(dict.fromkeys(found))


def _provider_items(context: ClaimContext, source: ClaimSource) -> list[str]:
    provider, party = source.provider, billing_party(context, source.provider)
    found: list[str] = []
    if not (provider.npi and is_valid_npi(provider.npi)):
        found.append("provider.npi")
    if party.npi is None and not party.individual:
        found.append("practice.npi")
    if provider_person(provider) is None:
        found.append("provider.name")
    return found


def _payer_items(context: ClaimContext, source: ClaimSource) -> list[str]:
    payer = payer_of(context, source.note)
    if payer is None:
        return ["payer"]
    found = [] if payer.get("payer_id") else ["payer.id"]
    return found + ([] if filing_code(payer) else ["payer.filing"])


def _visit_items(context: ClaimContext, source: ClaimSource) -> list[str]:
    detail = source.detail
    if detail is None or source.snapshot is None:
        return []
    needs = claim_needs(source.note.place_code, snapshot_codes(source.snapshot))
    facility = facility_of(context, detail)
    wanted = {
        "facility": needs.facility and facility is None,
        FACILITY_ZIP: facility is not None and ZIP_PLUS_FOUR.fullmatch(facility["zip_code"]) is None,
        "admission_date": needs.admission and detail.admission_date is None,
        "clia": needs.clia and not detail.clia_number,
    }
    payer = payer_of(context, source.note)
    needs_ndc = payer is not None and filing_code(payer) == MEDICAID_FILING
    named = drugs_by_line(detail.drugs, needs.drugs)
    drugs = [f"{NDC_PREFIX}{line}" for line in needs.drugs if line not in named] if needs_ndc else []
    return [item for item, is_missing in wanted.items() if is_missing] + drugs


def _code_items(context: ClaimContext, source: ClaimSource) -> list[str]:
    try:
        claim = claim_of(context, source)
    except Invalid:
        return ["codes"]
    if claim is None:
        return ["codes"]
    return [f"{CHARGE_PREFIX}{line.code}" for line in claim.lines if line.code not in context.charges]
