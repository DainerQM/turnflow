import json
import uuid

import pytest

from app.realtime import events
from app.realtime.events import Reason

BIZ = uuid.uuid4()


def test_queue_updated_message_shape():
    message = events.queue_updated(BIZ, 12, Reason.TICKET_CALLED)

    assert message["type"] == "queue.updated"
    assert message["business_id"] == str(BIZ)
    assert message["version"] == 12
    assert message["reason"] == "ticket.called"
    assert message["timestamp"].endswith("Z")


@pytest.mark.parametrize("reason", list(Reason), ids=[r.value for r in Reason])
def test_every_reason_is_accepted(reason):
    assert events.queue_updated(BIZ, 1, reason)["reason"] == reason.value


def test_reasons_can_also_be_given_as_plain_strings():
    assert events.queue_updated(BIZ, 1, "ticket.created")["reason"] == "ticket.created"


def test_an_unknown_reason_is_rejected():
    with pytest.raises(ValueError):
        events.queue_updated(BIZ, 1, "ticket.inventado")


def test_messages_carry_no_personal_data():
    message = events.queue_updated(BIZ, 3, Reason.TICKET_CREATED)
    assert set(message) == {"type", "business_id", "version", "reason", "timestamp"}


def test_hello_and_pong_shapes():
    hello = events.hello(BIZ, 7)
    assert hello["type"] == "hello"
    assert hello["business_id"] == str(BIZ)
    assert hello["version"] == 7
    assert events.pong()["type"] == "pong"


def test_all_messages_are_json_serializable():
    for message in (
        events.queue_updated(BIZ, 1, Reason.STATION_PAUSED),
        events.hello(BIZ, 1),
        events.pong(),
    ):
        assert json.loads(json.dumps(message)) == message