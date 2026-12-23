"""UC14 · Review a purchased product (Decisions 2026-12-15 M6a #57)."""

from sqlalchemy import select, update

from app.models import AuditLog, ProductReview
from tests.order_factories import buyer
from tests.support_factories import completed, delivered, review


def test_buyer_reviews_a_completed_line_and_it_is_audited(demo_client, session, fake_ocr):
    p = completed(demo_client, session, fake_ocr)
    r = review(demo_client, p["hb"], p["line1"], rating=4, comment="  Vị đậm đà  ")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["rating"] == 4 and body["comment"] == "Vị đậm đà" and body["line_id"] == p["line1"]
    assert body["product_id"] == p["p1"] and body["created_at"].endswith("+07:00")
    assert session.scalar(select(ProductReview.is_visible).where(ProductReview.line_id == p["line1"])) is True
    audit = session.scalar(select(AuditLog).where(AuditLog.entity_name == "PRODUCT_REVIEW", AuditLog.action == "CREATE"))
    assert audit is not None and audit.buyer_id is not None


def test_review_without_comment_is_allowed(demo_client, session, fake_ocr):
    p = completed(demo_client, session, fake_ocr)
    r = review(demo_client, p["hb"], p["line1"], comment=None)
    assert r.status_code == 201 and r.json()["comment"] is None


def test_review_needs_a_completed_shop_order(demo_client, session, fake_ocr):
    p = delivered(demo_client, session, fake_ocr)  # DELIVERED, not yet COMPLETED
    r = review(demo_client, p["hb"], p["line1"])
    assert r.status_code == 409 and r.json()["error"]["code"] == "SHOP_ORDER_NOT_COMPLETED"


def test_review_of_another_buyers_line_is_404(demo_client, session, fake_ocr):
    p = completed(demo_client, session, fake_ocr)
    other, _ = buyer(demo_client, email="binh@example.com")
    r = review(demo_client, other, p["line1"])
    assert r.status_code == 404 and r.json()["error"]["code"] == "ORDER_LINE_NOT_FOUND"
    assert review(demo_client, p["hb"], 999999).status_code == 404


def test_one_review_per_line(demo_client, session, fake_ocr):
    p = completed(demo_client, session, fake_ocr)
    assert review(demo_client, p["hb"], p["line1"]).status_code == 201
    r = review(demo_client, p["hb"], p["line1"], rating=1)
    assert r.status_code == 409 and r.json()["error"]["code"] == "REVIEW_EXISTS"


def test_the_order_says_which_lines_are_reviewed(demo_client, session, fake_ocr):
    """QA Q13: a reviewed line kept offering the review form."""
    p = completed(demo_client, session, fake_ocr)

    def reviewed():
        orders = demo_client.get("/buyers/me/orders", headers=p["hb"]).json()
        detail = demo_client.get(f"/buyers/me/orders/{orders[0]['order_id']}", headers=p["hb"]).json()
        return {ln["line_id"]: ln["reviewed"] for so in detail["shop_orders"] for ln in so["lines"]}
    assert set(reviewed().values()) == {False}
    review(demo_client, p["hb"], p["line1"])
    after = reviewed()
    assert after.pop(p["line1"]) is True and True not in after.values()


def test_rating_and_comment_are_validated(demo_client, session, fake_ocr):
    p = completed(demo_client, session, fake_ocr)
    for rating in (0, 6):
        assert review(demo_client, p["hb"], p["line1"], rating=rating).status_code == 422
    assert review(demo_client, p["hb"], p["line1"], comment="x" * 1001).status_code == 422
    assert review(demo_client, p["hb"], p["line1"], comment="x" * 1000).status_code == 201


def test_public_list_masks_the_buyer_and_counts_only_visible_reviews(demo_client, session, fake_ocr):
    p = completed(demo_client, session, fake_ocr)
    assert review(demo_client, p["hb"], p["line1"], rating=5, comment="Rất ngon").status_code == 201
    page = demo_client.get(f"/products/{p['p1']}/reviews")  # public: no token
    assert page.status_code == 200, page.text
    body = page.json()
    assert body["count"] == 1 and body["average"] == 5.0
    [item] = body["items"]
    assert item["reviewer"] == "N***" and item["rating"] == 5 and item["comment"] == "Rất ngon"
    assert "email" not in item and "buyer_id" not in item and item["created_at"].endswith("+07:00")

    # A hidden review (is_visible = false) leaves the list, the average and the count (#57).
    session.execute(update(ProductReview).values(is_visible=False))
    session.commit()
    body = demo_client.get(f"/products/{p['p1']}/reviews").json()
    assert body["count"] == 0 and body["average"] is None and body["items"] == []
    detail = demo_client.get(f"/products/{p['p1']}").json()
    assert detail["review_count"] == 0 and detail["review_average"] is None


def test_product_page_shows_average_over_visible_reviews(demo_client, session, fake_ocr):
    p = completed(demo_client, session, fake_ocr, q2=1)
    # two lines of the same buyer on different products: review only product 1's line here
    assert demo_client.get(f"/products/{p['p1']}").json()["review_count"] == 0
    assert review(demo_client, p["hb"], p["line1"], rating=4).status_code == 201
    detail = demo_client.get(f"/products/{p['p1']}").json()
    assert detail["review_count"] == 1 and detail["review_average"] == 4.0
    assert demo_client.get(f"/products/{p['p2']}").json()["review_count"] == 0


def test_hidden_product_has_no_public_reviews_page(demo_client, session, fake_ocr):
    p = completed(demo_client, session, fake_ocr)
    assert review(demo_client, p["hb"], p["line1"]).status_code == 201
    assert demo_client.patch(f"/sellers/me/products/{p['p1']}", headers=p["h1"], json={"seller_hidden": True}).status_code == 200
    r = demo_client.get(f"/products/{p['p1']}/reviews")
    assert r.status_code == 404 and r.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
    assert demo_client.get("/products/999999/reviews").status_code == 404


def test_review_list_paging_parameters_are_validated(demo_client, session, fake_ocr):
    p = completed(demo_client, session, fake_ocr)
    assert review(demo_client, p["hb"], p["line1"]).status_code == 201
    assert demo_client.get(f"/products/{p['p1']}/reviews", params={"page_size": 0}).status_code == 422
    assert demo_client.get(f"/products/{p['p1']}/reviews", params={"page": 0}).status_code == 422
    body = demo_client.get(f"/products/{p['p1']}/reviews", params={"page": 2, "page_size": 1}).json()
    assert body["count"] == 1 and body["items"] == [] and body["page"] == 2
