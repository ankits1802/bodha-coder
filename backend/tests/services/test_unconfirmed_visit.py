from app.services.approval import is_unconfirmed
from app.services.billed_code_checks import KEEP_WITH_REASON, UNCONFIRMED_CODE_TITLE
from app.services.finding import Finding
from app.services.override_reasons import Reasoned


def _review(kind: str, key: str) -> Finding:
    return Finding(kind, key, "review", "Could not be confirmed", "", "99309", None, (), None, {}, "accept")


def test_a_visit_level_kept_with_a_reason_no_longer_blocks_approval():
    visit = _review("em", "em")
    assert is_unconfirmed(visit, {}) is True
    assert is_unconfirmed(visit, {"em": Reasoned("em", "keep", None)}) is True
    assert is_unconfirmed(visit, {"em": Reasoned("em", "keep", "documentation")}) is False


def test_any_other_code_bodha_could_not_confirm_still_blocks_approval():
    procedure = _review("code_review", "cpt:99999")
    assert is_unconfirmed(procedure, {"cpt:99999": Reasoned("cpt:99999", "keep", "documentation")}) is True
    confirmed = Finding("em", "em", "keep", "", "", "99309", "99309", (), None, {}, "keep")
    assert is_unconfirmed(confirmed, {}) is False


def test_a_billed_code_cms_does_not_list_for_the_date_may_be_kept_with_a_reason():
    code = Finding(
        "code_review", "cpt:99999", "review", UNCONFIRMED_CODE_TITLE, "", "99999", detail={KEEP_WITH_REASON: True}
    )
    assert is_unconfirmed(code, {}) is True
    assert is_unconfirmed(code, {"cpt:99999": Reasoned("cpt:99999", "keep", None)}) is True
    assert is_unconfirmed(code, {"cpt:99999": Reasoned("cpt:99999", "keep", "documentation")}) is False
