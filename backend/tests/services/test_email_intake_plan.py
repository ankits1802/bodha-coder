from __future__ import annotations

from datetime import date

from app.services.email_intake_files import NO_PLACE, plan_for
from app.services.intake_settings import IntakeConfig
from app.services.upload_matching import LABELLED_PLACE, MODEL_ONLY, PROVIDER_PLACE, FileMatch, Matched
from app.services.uploads import UploadPlan

PROVIDER = Matched("provider-1", 0.9)
SERVICE_DAY = Matched(date(2026, 11, 20), 0.95)
PATIENT = Matched("Ana Diaz", 0.9)
NURSING_FACILITY = IntakeConfig(place_code="32", visit_type="Follow-up")


def _planned(place: Matched[str], config: IntakeConfig) -> tuple[UploadPlan | None, str | None]:
    return plan_for(FileMatch(PROVIDER, SERVICE_DAY, place, PATIENT), config)


def test_a_place_the_model_guessed_without_a_quote_never_overrides_the_configured_place():
    plan, problem = _planned(Matched("11", MODEL_ONLY), NURSING_FACILITY)

    assert (plan, problem) == (UploadPlan("provider-1", date(2026, 11, 20), "32", "Follow-up"), None)


def test_a_place_quoted_from_the_file_or_set_for_the_provider_is_used():
    quoted, _ = _planned(Matched("31", LABELLED_PLACE), NURSING_FACILITY)
    provider, _ = _planned(Matched("33", PROVIDER_PLACE), NURSING_FACILITY)

    assert (quoted.place_code if quoted else None, provider.place_code if provider else None) == ("31", "33")


def test_an_unchecked_place_without_a_configured_one_refuses_the_file():
    assert _planned(Matched("11", MODEL_ONLY), IntakeConfig()) == (None, NO_PLACE)
