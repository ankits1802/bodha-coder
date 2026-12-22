import boto3
import pytest
from botocore.stub import ANY, Stubber

from app.adapters.email_senders import SesEmail, SmtpEmail
from app.adapters.mail_headers import MailSender, from_header
from app.adapters.mail_layout import html_from_text
from app.adapters.messenger import MessageNotSent, MessengerNotConfigured, OutboxMessenger, build_messenger
from app.adapters.sms_senders import SnsSms
from app.core.config import get_settings
from app.core.errors import Unavailable

MAIL_FROM = "Bodha Assure <no-reply@bodha.example.com>"
INVITE = (
    "Elena Varga, you have been invited to Bodha Assure. Set your password: https://app.example.com/set-password#abc"
)


def _client(service: str):
    return boto3.client(service, region_name="us-east-1", aws_access_key_id="testing", aws_secret_access_key="testing")


def _settings(**changes):
    return get_settings().model_copy(update=changes)


async def test_the_outbox_keeps_each_message_as_a_file(tmp_path):
    outbox = OutboxMessenger(tmp_path / "outbox", mail_from=MAIL_FROM)
    await outbox.email("admin@lakeside.example.com", subject="Join Lakeside", body="Set your password: link")
    await outbox.sms("+15550100", body="Open securely: link")
    texts = sorted(path.read_text(encoding="utf-8") for path in (tmp_path / "outbox").iterdir())
    assert texts == [
        "To: +15550100\nSMS\n\nOpen securely: link\n",
        f"To: admin@lakeside.example.com\nSubject: Join Lakeside\nFrom: {MAIL_FROM}\n\nSet your password: link\n",
    ]


async def test_a_message_on_behalf_of_a_practice_names_it_and_replies_to_the_asker(tmp_path):
    outbox = OutboxMessenger(tmp_path / "outbox", mail_from=MAIL_FROM)
    sender = MailSender("Sunrise SNF", "Cora Lin <cora@sunrise.example.com>")
    await outbox.email("varga@clinic.example.com", subject="1 visit note", body="Hello", sender=sender)
    [text] = [path.read_text(encoding="utf-8") for path in (tmp_path / "outbox").iterdir()]
    assert text.splitlines()[2:4] == [
        "From: Sunrise SNF via Bodha Assure <no-reply@bodha.example.com>",
        "Reply-To: cora@sunrise.example.com",
    ]


def test_the_sender_name_keeps_the_configured_address_and_drops_line_breaks():
    sender = MailSender("Sunrise\r\nBcc: x@evil.example.com", None)
    expected = '"Sunrise Bcc: x@evil.example.com via Bodha Assure" <no-reply@bodha.example.com>'
    assert from_header(MAIL_FROM, sender) == expected
    assert from_header(MAIL_FROM, None) == MAIL_FROM


async def test_a_subject_naming_a_practice_with_line_breaks_stays_one_header(tmp_path, monkeypatch):
    subject = "1 visit note needs your answers - Sunrise\r\nBcc: x@evil.example.com"
    outbox = OutboxMessenger(tmp_path / "outbox", mail_from=MAIL_FROM)
    await outbox.email("varga@clinic.example.com", subject=subject, body="Hello")
    smtp, built = SmtpEmail(_settings(smtp_host="smtp.example.com")), []
    monkeypatch.setattr(smtp, "_send", built.append)
    await smtp.email("varga@clinic.example.com", subject=subject, body="Hello")

    [text] = [path.read_text(encoding="utf-8") for path in (tmp_path / "outbox").iterdir()]
    flat = "1 visit note needs your answers - Sunrise Bcc: x@evil.example.com"
    assert text.splitlines()[1] == f"Subject: {flat}"
    assert not any(line.startswith("Bcc") for line in text.splitlines())
    assert (built[0]["Subject"], built[0]["Bcc"]) == (flat, None)


async def test_mail_without_a_server_is_reported_as_unavailable():
    with pytest.raises(MessengerNotConfigured) as caught:
        await SmtpEmail(_settings(smtp_host=None)).email("a@lakeside.example.com", subject="s", body="b")
    assert isinstance(caught.value, Unavailable) and caught.value.status_code == 503


async def test_ses_sends_text_and_html_from_the_configured_sender():
    client = _client("sesv2")
    settings = _settings(mail_from="Bodha Assure <no-reply@bodha.example.com>", ses_configuration_set="bodha-mail")
    with Stubber(client) as stub:
        stub.add_response(
            "send_email",
            {"MessageId": "m-1"},
            {
                "FromEmailAddress": "Bodha Assure <no-reply@bodha.example.com>",
                "Destination": {"ToAddresses": ["admin@lakeside.example.com"]},
                "Content": {
                    "Simple": {
                        "Subject": {"Data": "Join Lakeside on Bodha Assure", "Charset": "UTF-8"},
                        "Body": {
                            "Text": {"Data": INVITE, "Charset": "UTF-8"},
                            "Html": {"Data": ANY, "Charset": "UTF-8"},
                        },
                    }
                },
                "ConfigurationSetName": "bodha-mail",
            },
        )
        await SesEmail(settings, client=client).email(
            "admin@lakeside.example.com", subject="Join Lakeside on Bodha Assure", body=INVITE
        )
        stub.assert_no_pending_responses()


async def test_a_rejected_ses_message_is_reported_with_its_reason():
    client = _client("sesv2")
    with Stubber(client) as stub:
        stub.add_client_error("send_email", service_error_code="MessageRejected", http_status_code=400)
        with pytest.raises(MessageNotSent, match=r"\(MessageRejected\)") as caught:
            await SesEmail(_settings(), client=client).email("a@lakeside.example.com", subject="s", body="b")
    assert caught.value.status_code == 503


async def test_sns_sends_transactional_text_messages():
    client = _client("sns")
    with Stubber(client) as stub:
        stub.add_response(
            "publish",
            {"MessageId": "s-1"},
            {
                "PhoneNumber": "+15550100",
                "Message": "Your Bodha code is 123456",
                "MessageAttributes": {"AWS.SNS.SMS.SMSType": {"DataType": "String", "StringValue": "Transactional"}},
            },
        )
        await SnsSms(_settings(sns_origination_number=None), client=client).sms(
            "+15550100", body="Your Bodha code is 123456"
        )
        stub.assert_no_pending_responses()


async def test_sns_sends_from_the_registered_origination_number():
    client = _client("sns")
    with Stubber(client) as stub:
        stub.add_response(
            "publish",
            {"MessageId": "s-2"},
            {
                "PhoneNumber": "+15550100",
                "Message": "Open securely: link",
                "MessageAttributes": {
                    "AWS.SNS.SMS.SMSType": {"DataType": "String", "StringValue": "Transactional"},
                    "AWS.MM.SMS.OriginationNumber": {"DataType": "String", "StringValue": "+18885550100"},
                },
            },
        )
        await SnsSms(_settings(sns_origination_number="+18885550100"), client=client).sms(
            "+15550100", body="Open securely: link"
        )
        stub.assert_no_pending_responses()


@pytest.fixture
def own_site(monkeypatch):
    monkeypatch.setattr(get_settings(), "app_url", "https://app.example.com")


def test_only_a_link_to_bodhas_own_site_becomes_a_button(own_site):
    html = html_from_text("Join", f"Open now: https://elsewhere.example.net/x\n{INVITE}")
    assert html.count("<a href=") == 1
    assert "Open now: https://elsewhere.example.net/x</p>" in html


def test_the_html_email_turns_the_link_line_into_a_button_and_escapes_text(own_site):
    html = html_from_text("<Join> Lakeside", INVITE)
    assert "<h1" in html and "&lt;Join&gt; Lakeside</h1>" in html
    assert ">Elena Varga, you have been invited to Bodha Assure.</p>" in html
    assert '<a href="https://app.example.com/set-password#abc"' in html
    assert ">Set your password</a>" in html


def test_lines_after_the_footer_mark_are_drawn_small_below_a_rule():
    body = "\n".join(["Hello Elena Varga,", "Open your requests: https://app.example.com/respond#t", "--", "Why"])
    html = html_from_text("Questions", body)
    assert html.index(">Hello Elena Varga,</p>") < html.index("<hr") < html.index(">Why</p>")
    assert "font-size:12.5px" in html.split("<hr")[1]
    assert ">--<" not in html


async def test_ses_names_the_practice_and_sets_the_reply_address():
    client = _client("sesv2")
    sender = MailSender("Sunrise SNF", "cora@sunrise.example.com")
    with Stubber(client) as stub:
        expected = {
            "FromEmailAddress": "Sunrise SNF via Bodha Assure <no-reply@bodha.example.com>",
            "Destination": {"ToAddresses": ["varga@clinic.example.com"]},
            "Content": ANY,
            "ReplyToAddresses": ["cora@sunrise.example.com"],
        }
        stub.add_response("send_email", {"MessageId": "m-2"}, expected)
        await SesEmail(_settings(mail_from=MAIL_FROM, ses_configuration_set=None), client=client).email(
            "varga@clinic.example.com", subject="1 visit note needs your answers", body="Hello", sender=sender
        )
        stub.assert_no_pending_responses()


def test_an_outbox_transport_needs_a_folder():
    with pytest.raises(MessengerNotConfigured):
        build_messenger(_settings(email_transport="outbox", mail_outbox_dir=None))


def test_ses_and_sns_are_chosen_by_setting():
    messenger = build_messenger(_settings(email_transport="ses", sms_transport="sns"))
    assert (type(messenger.email_sender), type(messenger.sms_sender)) == (SesEmail, SnsSms)
