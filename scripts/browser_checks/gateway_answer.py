"""One signed answer of the pretended payment gateway, for admin_lib.mjs: the demo buttons cannot answer a wrong amount.

    python -m scripts.browser_checks.gateway_answer <request_ref> <amount>

Runs inside `scripts.qa_stack run`, so it signs with the setting the isolated backend uses. Prints no setting and only
talks to that backend on this machine."""

import json
import os
import sys
import urllib.request
import uuid
from urllib.parse import urlsplit

from app.integrations import payment


def main(request_ref: str, amount: str) -> None:
    api = os.environ["QA_API"]
    if urlsplit(api).hostname not in ("localhost", "127.0.0.1") or urlsplit(api).port in (None, 8000):
        raise SystemExit("Only the isolated local stack may be used")
    raw = json.dumps({"request_ref": request_ref, "gateway_ref": f"GW-{uuid.uuid4().hex[:16]}", "amount": int(amount), "result": "SUCCESS"}).encode()
    request = urllib.request.Request(f"{api}/payments/gateway/callback", data=raw, method="POST",
                                     headers={"Content-Type": "application/json", "X-Gateway-Signature": payment.sign(raw)})
    with urllib.request.urlopen(request, timeout=20) as answer:
        print(json.load(answer)["result_status"])


if __name__ == "__main__":
    main(*sys.argv[1:3])
