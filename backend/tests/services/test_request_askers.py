from app.models import AddendumRequest
from app.services.request_askers import asker_in, sender_label

NAMES = {"coder-1": "Cora Lin"}
SENDERS = {"level-1": "coder-1", "gaps-1": None}


def _followed(request_id: str = "gaps-1", follows: str = "level-1") -> AddendumRequest:
    return AddendumRequest(id=request_id, sent_by=None, follows_request_id=follows)


def test_a_request_bodha_sent_answers_to_the_person_who_sent_the_request_it_follows():
    asked = AddendumRequest(id="level-1", sent_by="coder-1")

    assert asker_in(asked, SENDERS) == "coder-1"
    assert asker_in(_followed(), SENDERS) == "coder-1"
    assert asker_in(_followed("gaps-2", "not-listed"), SENDERS) is None


def test_the_packet_names_the_person_or_bodha_with_who_asked_first():
    assert sender_label(AddendumRequest(sent_by="coder-1"), NAMES, "coder-1") == "Cora Lin"
    assert sender_label(_followed(), NAMES, "coder-1") == "Bodha, after the request from Cora Lin"
    assert sender_label(_followed(), NAMES, None) == "Bodha"
    assert sender_label(_followed(), NAMES, "left-the-practice") == "Bodha"
