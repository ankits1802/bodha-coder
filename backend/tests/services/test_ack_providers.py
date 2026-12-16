from app.services.ack_providers import billing_groups
from app.services.claim_837 import BillingProvider, write_837p
from tests.claim_files import CLAIM_REF, GROUP, VARGA, claim_file, self_claim

SECOND, THIRD = "2A2B3C4D-5E6F-7A8B-9", "3A2B3C4D-5E6F-7A8B-9"


def test_each_billing_provider_npi_and_tax_id_name_the_claims_billed_under_it():
    solo = BillingProvider("Elena Varga", VARGA, "1234567893", "987654321", "207R00000X", GROUP.address)
    claims = (self_claim(), self_claim(claim_ref=SECOND), self_claim(claim_ref=THIRD, billing=solo, rendering=None))

    assert billing_groups(write_837p(claim_file(*claims))) == {
        ("XX", "1245319599"): {CLAIM_REF, SECOND},
        ("FI", "123456789"): {CLAIM_REF, SECOND},
        ("XX", "1234567893"): {THIRD},
        ("FI", "987654321"): {THIRD},
    }
