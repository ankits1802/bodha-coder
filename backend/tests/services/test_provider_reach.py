from app.core.config import get_settings
from app.models import Provider
from app.services.provider_channels import reachable_channel

PHONE = "+15555550142"
EMAIL = "varga@clinic.example.com"


def _texts(monkeypatch, *, transport: str) -> None:
    monkeypatch.setattr(get_settings(), "app_environment", "production")
    monkeypatch.setattr(get_settings(), "sms_transport", transport)


def test_a_provider_preferring_texts_is_reached_by_email_or_not_at_all_while_texts_cannot_be_sent(monkeypatch):
    _texts(monkeypatch, transport="outbox")
    assert reachable_channel(Provider(name="Elena Varga", channel="sms", phone=PHONE, email=None)) is None
    assert reachable_channel(Provider(name="Elena Varga", channel="sms", phone=PHONE, email=EMAIL)) == "email"


def test_a_provider_is_reached_on_the_channel_they_prefer_when_it_has_a_contact():
    assert reachable_channel(Provider(name="Elena Varga", channel="email", email=EMAIL)) == "email"
    assert reachable_channel(Provider(name="Elena Varga", channel="email", email=None, phone=PHONE)) is None
