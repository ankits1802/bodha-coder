from app.ai.contracts import EmReview, ProblemEvidence
from app.codes.billing_codes import Code
from app.codes.nursing_stays import subsequent_for_initial
from app.services.claim_problems import visit_mdm
from app.services.visit_level import em_finding

SKIN_TEAR = ProblemEvidence(
    name="Skin tear",
    category="self_limited",
    assessment_quote="Small skin tear of the left forearm, healing",
    plan_quote="Clean with saline and apply a dry dressing daily",
)


def test_a_repeated_straightforward_initial_visit_is_billed_as_99307_from_the_visit_finding():
    em = EmReview(code="99304", problems=[SKIN_TEAR])
    visit = em_finding(em, (Code("99304", "CPT"), Code("S51.812D", "ICD-10")))

    assert "mdm_level" not in em.model_dump()
    assert visit_mdm([visit]) == "Straightforward"
    assert subsequent_for_initial("99304", visit_mdm([visit])) == "99307"


def test_no_visit_finding_gives_no_mdm():
    assert visit_mdm([]) is None
