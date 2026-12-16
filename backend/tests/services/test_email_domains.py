import pytest

from app.codes.artefacts import read_manifest
from app.core.errors import Invalid
from app.services.email_domains import (
    DOMAIN_LIST,
    claimable_domain,
    domain_of,
    is_public_domain,
    normal_domain,
    public_domains,
)


def test_a_domain_is_written_in_lower_case_without_a_leading_at_or_trailing_dot():
    assert normal_domain("  @Lakeside-Clinic.Example.COM. ") == "lakeside-clinic.example.com"
    assert normal_domain("xn--bcher-kva.example") == "xn--bcher-kva.example"


@pytest.mark.parametrize("text", ["localhost", "example", "-bad.example.com", "bad_name.example.com", "1.2.3.4", "a.b"])
def test_text_that_is_not_a_domain_is_refused(text):
    with pytest.raises(Invalid):
        normal_domain(text)


@pytest.mark.parametrize(
    "domain", ["gmail.com", "googlemail.com", "outlook.com", "yahoo.com", "icloud.com", "proton.me"]
)
def test_public_email_services_cannot_be_claimed(domain):
    assert is_public_domain(domain)
    with pytest.raises(Invalid, match="public email services"):
        claimable_domain(domain.upper())


@pytest.mark.parametrize(
    "domain", ["doctor.com", "dr.com", "usa.com", "mailinator.com", "inbox.mailinator.com", "yopmail.com"]
)
def test_free_and_disposable_mail_services_on_the_shared_list_cannot_be_claimed(domain):
    assert is_public_domain(domain)
    with pytest.raises(Invalid, match="public email services"):
        claimable_domain(domain)


def test_the_shared_list_holds_the_domains_its_manifest_describes():
    manifest = read_manifest(DOMAIN_LIST)
    lines = (DOMAIN_LIST.parent / manifest["artefact"]).read_text(encoding="utf-8").splitlines()
    assert len(lines) == manifest["domains"]
    assert lines == sorted(set(lines))
    assert all(normal_domain(line) == line for line in lines)
    assert public_domains() >= {*lines, "hey.com", "gmail.com"}
    assert (DOMAIN_LIST.parent / manifest["licenseFile"]).read_text(encoding="utf-8").startswith("The MIT License")


def test_a_subdomain_of_a_public_service_is_public_but_a_look_alike_is_not():
    assert is_public_domain("mail.yahoo.com")
    assert not is_public_domain("notgmail.com")
    assert claimable_domain("notgmail.com") == "notgmail.com"


def test_the_domain_of_an_email_is_the_part_after_the_last_at():
    assert domain_of("Dana.Fox@Lakeside.Example.com") == "lakeside.example.com"
    assert domain_of("odd@name@lakeside.example.com") == "lakeside.example.com"
    assert domain_of("no-at-sign") is None
