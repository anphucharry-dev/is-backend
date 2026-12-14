"""Decision #12: notifications are DFD output flows with no table. In the demo they are
only a structured log line; a real channel (in-app, email) can replace this function later."""

import json
import logging
from typing import Any

logger = logging.getLogger("notify")


def notify(recipient_type: str, recipient_id: int | None, event: str, payload: dict[str, Any] | None = None) -> None:
    logger.info(json.dumps(
        {"recipient_type": recipient_type, "recipient_id": recipient_id, "event": event, "payload": payload or {}},
        ensure_ascii=False, default=str,
    ))
