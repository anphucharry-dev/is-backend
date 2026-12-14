import json
import logging

from app.shared.notify import notify


def test_notify_only_writes_a_log_line(caplog):
    # Decision #12: notifications are a log line, no table.
    with caplog.at_level(logging.INFO, logger="notify"):
        notify("SELLER", 7, "SELLER_APPLICATION_DECIDED", {"decision": "APPROVE"})
    assert len(caplog.records) == 1
    payload = json.loads(caplog.records[0].getMessage())
    assert payload == {"recipient_type": "SELLER", "recipient_id": 7, "event": "SELLER_APPLICATION_DECIDED",
                       "payload": {"decision": "APPROVE"}}
