from datetime import UTC, datetime, timedelta

from app.models import ClaimAck, ClaimDelivery, ClaimSubmission, ClaimSubmissionItem
from app.services.claim_status import may_send, state_of

NOW = datetime(2026, 12, 17, 15, 0, tzinfo=UTC)
SUBMISSION = ClaimSubmission(id="submission-1", created_at=NOW - timedelta(hours=1))
ITEM = ClaimSubmissionItem(id="item-1", submission_id="submission-1", note_id="note-1")
TIMED_OUT = ClaimDelivery(
    submission_id="submission-1",
    outcome="failed",
    error="the clearinghouse did not answer in time",
    created_at=NOW - timedelta(minutes=59),
)


def _ack(level: str, outcome: str, minutes_ago: int, item_id: str | None = None) -> ClaimAck:
    return ClaimAck(
        level=level,
        outcome=outcome,
        submission_id="submission-1",
        item_id=item_id,
        reasons=[],
        created_at=NOW - timedelta(minutes=minutes_ago),
    )


def test_a_file_with_no_delivery_row_is_failed_until_the_clearinghouse_answers_for_it():
    assert state_of(ITEM, SUBMISSION, None, [], NOW).status == "failed"

    answered = state_of(ITEM, SUBMISSION, None, [_ack("file", "accepted", 30)], NOW)
    assert (answered.status, answered.resendable, answered.at) == ("sent", False, SUBMISSION.created_at)
    accepted = state_of(
        ITEM, SUBMISSION, None, [_ack("file", "accepted", 30), _ack("claim", "accepted", 20, "item-1")], NOW
    )
    assert (accepted.status, accepted.resendable) == ("accepted", False)


def test_a_failed_delivery_the_clearinghouse_answered_for_follows_the_answer():
    assert state_of(ITEM, SUBMISSION, TIMED_OUT, [], NOW).status == "failed"
    assert state_of(ITEM, SUBMISSION, TIMED_OUT, [_ack("file", "pending", 30)], NOW).status == "sent"
    rejected = state_of(ITEM, SUBMISSION, TIMED_OUT, [_ack("file", "rejected", 30)], NOW)
    assert (rejected.status, rejected.resendable) == ("rejected", True)


def test_a_file_with_no_delivery_row_is_not_confirmed_and_goes_again_only_when_chosen_by_name():
    unknown = state_of(ITEM, SUBMISSION, None, [], NOW)
    assert [reason["text"] for reason in unknown.reasons] == [
        "delivery not confirmed; check with the clearinghouse before sending this claim again"
    ]
    assert (may_send(unknown, named=False), may_send(unknown, named=True)) == (False, True)
    refused = state_of(ITEM, SUBMISSION, TIMED_OUT, [], NOW)
    assert (may_send(refused, named=False), may_send(None, named=False)) == (True, True)
