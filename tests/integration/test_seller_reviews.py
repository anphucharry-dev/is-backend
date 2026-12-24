"""UC14 · the shop reads the reviews of its own products (GET /sellers/me/reviews)."""

from datetime import timedelta

from sqlalchemy import update

from app.core import clock
from app.models import ProductReview
from tests.fulfilment_factories import demo_event, seller_event, shipped
from tests.order_factories import on_sale, place, put_item, quote
from tests.support_factories import completed, line_ids, review

URL = "/sellers/me/reviews"


def _another_purchase(client, session, p, product_id: int) -> int:
    """The same buyer receives one more order from shop 1; returns the line id."""
    assert put_item(client, p["hb"], product_id, 1).status_code == 200
    quote(client, p["hb"], p["address_id"])
    so = place(client, p["hb"], p["address_id"]).json()["shop_orders"][0]["shop_order_id"]
    shipment = shipped(client, p["h1"], so)
    assert seller_event(client, p["h1"], shipment).status_code == 200
    assert demo_event(client, p["h1"], shipment, "DELIVERED").status_code == 200
    assert client.post(f"/buyers/me/shop-orders/{so}/confirm-receipt", headers=p["hb"]).status_code == 200
    return line_ids(session, so)[0]


def _shop_with_reviews(client, session, ocr) -> dict:
    p = completed(client, session, ocr)
    other = on_sale(client, p["h1"], p["ref"], ocr, product_name="Sa tế chay")
    lines = [p["line1"], _another_purchase(client, session, p, p["p1"]), _another_purchase(client, session, p, other)]
    for i, (line, stars) in enumerate(zip(lines, (5, 2, 4), strict=True)):
        r = review(client, p["hb"], line, rating=stars, comment=f"Nhận xét {i}")
        assert r.status_code == 201, r.text
        session.execute(update(ProductReview).where(ProductReview.review_id == r.json()["review_id"])
                        .values(created_at=clock.now() - timedelta(hours=3 - i)))
    session.commit()
    return {**p, "other": other, "lines": lines}


def test_average_star_counts_newest_first_and_masked_buyer(demo_client, session, fake_ocr):
    p = _shop_with_reviews(demo_client, session, fake_ocr)
    body = demo_client.get(URL, headers=p["h1"]).json()
    assert body["average"] == 3.7 and body["count"] == 3 and body["matching"] == 3
    assert body["stars"] == {"1": 0, "2": 1, "3": 0, "4": 1, "5": 1}
    assert [i["comment"] for i in body["items"]] == ["Nhận xét 2", "Nhận xét 1", "Nhận xét 0"]
    first = body["items"][0]
    assert first["reviewer"] == "N***" and first["product_id"] == p["other"] and first["product_name"] == "Sa tế chay"
    assert "Nguyễn" not in str(body) and "buyer" not in str(body).lower()


def test_filter_by_product_and_star_keeps_the_counts_of_the_product(demo_client, session, fake_ocr):
    p = _shop_with_reviews(demo_client, session, fake_ocr)
    one = demo_client.get(URL, headers=p["h1"], params={"product_id": p["p1"]}).json()
    assert (one["average"], one["count"], len(one["items"])) == (3.5, 2, 2)
    two = demo_client.get(URL, headers=p["h1"], params={"product_id": p["p1"], "rating": 2}).json()
    # The star filter narrows the list only: the summary still says how the product is rated.
    assert (two["average"], two["count"], two["matching"]) == (3.5, 2, 1) and two["items"][0]["rating"] == 2
    paged = demo_client.get(URL, headers=p["h1"], params={"page": 2, "page_size": 2}).json()
    assert [i["comment"] for i in paged["items"]] == ["Nhận xét 0"] and paged["matching"] == 3


def test_only_own_products_and_only_shops(demo_client, session, fake_ocr):
    p = _shop_with_reviews(demo_client, session, fake_ocr)
    empty = demo_client.get(URL, headers=p["h2"]).json()
    assert (empty["average"], empty["count"], empty["items"]) == (None, 0, [])
    r = demo_client.get(URL, headers=p["h2"], params={"product_id": p["p1"]})
    assert (r.status_code, r.json()["error"]["code"]) == (404, "PRODUCT_NOT_FOUND")
    assert demo_client.get(URL, headers=p["hb"]).status_code == 403
    assert demo_client.get(URL).status_code == 401
    assert demo_client.get(URL, headers=p["h1"], params={"rating": 6}).status_code == 422


def test_a_hidden_review_is_not_counted_and_html_stays_text(demo_client, session, fake_ocr):
    p = _shop_with_reviews(demo_client, session, fake_ocr)
    session.execute(update(ProductReview).where(ProductReview.line_id == p["lines"][1]).values(is_visible=False))
    session.execute(update(ProductReview).where(ProductReview.line_id == p["lines"][0]).values(comment="<b>đậm</b>"))
    session.commit()
    body = demo_client.get(URL, headers=p["h1"]).json()
    assert body["count"] == 2 and body["stars"]["2"] == 0 and body["items"][-1]["comment"] == "<b>đậm</b>"
