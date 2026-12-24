"""Shortest and longest texts: the page and the server use the same numbers (app/shared/limits.py, frontend lib/limits.ts)."""

import re
from pathlib import Path

import pytest

from app.shared import limits
from tests.fulfilment_factories import cancel, placed, reject
from tests.support_factories import act, claim, complain, delivered, support

WEB = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "limits.ts"


def test_the_web_uses_the_same_limits():
    found = {k: (int(lo), int(hi)) for k, lo, hi in re.findall(r"^\s*(\w+): \{ min: (\d+), max: (\d+) \}", WEB.read_text(encoding="utf-8"), re.M)}
    assert found == {k.lower(): (v.min, v.max) for k, v in vars(limits).items() if isinstance(v, limits.Limit)}


def _too_short(r) -> bool:
    return r.status_code == 422 and "at least" in r.text


@pytest.mark.parametrize("call", [cancel, reject])
def test_order_reasons(client, session, fake_ocr, call):
    p = placed(client, session, fake_ocr)
    h = p["hb"] if call is cancel else p["h1"]
    assert _too_short(call(client, h, p["so1"], reason="  ab  "))
    assert call(client, h, p["so1"], reason="a" * 256).status_code == 422
    assert call(client, h, p["so1"], reason="a" * 255).status_code == 200


def test_complaint_description_counts_a_line_break_once(demo_client, session, fake_ocr):
    """A browser sends the line breaks of a form as CR LF; the counter on the page counts one character."""
    p = delivered(demo_client, session, fake_ocr)
    assert _too_short(complain(demo_client, p["hb"], p["so1"], description="ngắn quá "))
    assert complain(demo_client, p["hb"], p["so1"], description="a" * 1001).status_code == 422
    r = complain(demo_client, p["hb"], p["so1"], description="a" * 499 + "\r\n" + "b" * 500)
    assert r.status_code == 201 and r.json()["description"] == "a" * 499 + "\n" + "b" * 500


def test_explanation_and_staff_texts(demo_client, session, fake_ocr):
    p = delivered(demo_client, session, fake_ocr)
    cid = complain(demo_client, p["hb"], p["so1"]).json()["complaint_id"]
    sp = support(demo_client, session)
    claim(demo_client, sp, cid)
    assert _too_short(act(demo_client, sp, cid, "ask-seller", note="ab"))
    assert _too_short(act(demo_client, sp, cid, "close", reason="ab"))
    assert _too_short(act(demo_client, sp, cid, "resolve", verification="CONFIRMED", resolution="Đúng rồi"))
    assert act(demo_client, sp, cid, "ask-seller").status_code == 200
    url = f"/sellers/me/complaints/{cid}/explanation"
    assert _too_short(demo_client.post(url, headers=p["h1"], data={"explanation": "quá ngắn", "agrees": "true"}))
    assert demo_client.post(url, headers=p["h1"], data={"explanation": "a" * 1001, "agrees": "true"}).status_code == 422
