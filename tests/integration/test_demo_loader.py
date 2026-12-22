"""scripts/load_demo_data.py: loads docs/demo-data through the API only (Decision #35), prints a
summary and exits non-zero when anything fails."""

import pytest
from sqlalchemy import text

from scripts import load_demo_data as loader
from tests.factories import PASSWORD, create_staff
from tests.integration.test_seed import _load_seed

MOD = "mod.demo@san.vn"


@pytest.fixture
def seeded(session):
    _load_seed()
    create_staff(session, MOD, ["Moderator"])


def _run(client, mod_password=PASSWORD):
    lines: list[str] = []
    summary = loader.load(client, mod_email=MOD, mod_password=mod_password, seller_password=PASSWORD, out=lines.append)
    return summary, "\n".join(lines)


def _search(client, **params):
    return client.get("/products/search", params={"page_size": 100, **params}).json()


def test_loader_builds_the_demo_catalog_through_the_api(client, session, seeded):
    summary, output = _run(client)
    assert summary.failures == [], output
    assert "Tóm tắt" in output and "lỗi: 0" in output

    q = lambda sql: session.execute(text(sql)).all()  # noqa: E731
    assert dict(q("SELECT email, selling_status FROM seller")) == {
        "anlac@demo.example.com": "ACTIVE", "thientam@demo.example.com": "ACTIVE", "hatsen@demo.example.com": "ACTIVE",
        "coba@demo.example.com": "ACTIVE", "phoco@demo.example.com": "PENDING"}
    assert q("SELECT a.status FROM seller_application a JOIN seller s USING (seller_id) WHERE s.email = 'phoco@demo.example.com'") == [
        ("NEED_MORE",)]
    by_name = dict(q("""SELECT v.barcode, GROUP_CONCAT(v.review_status ORDER BY v.version_no) FROM product_version v
                        GROUP BY v.product_id, v.barcode"""))
    assert by_name["2000000000411"] == "PENDING"            # p41 left for the moderator, never approved
    # p42: REQUEST_MORE, then version 2 with the test report (submitting v2 supersedes v1, M2 rule)
    assert by_name["2000000000428"] == "SUPERSEDED,APPROVED"
    assert q("""SELECT d.decision_type FROM version_decision d JOIN product_version v USING (version_id)
                WHERE v.barcode = '2000000000428' ORDER BY d.decision_id""") == [("REQUEST_MORE",), ("APPROVE",)]
    assert q("SELECT COUNT(*) FROM product") == [(42,)]
    assert q("SELECT COUNT(*) FROM audit_log WHERE action = 'APPROVE'")[0][0] >= 4 + 41

    # 41 approved, minus p40 whose only batch is expired.
    everything = _search(client)
    assert everything["total"] == 40
    names = {i["product_name"] for i in everything["items"]}
    vegan = {i["product_name"] for i in _search(client, diet="VEGAN")["items"]}
    onion = next(i["avoid_item_id"] for i in client.get("/avoid-items").json() if i["item_name"] == "Hành")
    no_onion = {i["product_name"] for i in _search(client, avoid=[onion])["items"]}
    p08 = session.execute(text("SELECT product_name FROM product_version WHERE barcode = '2000000000084'")).scalar()
    p32 = session.execute(text("SELECT product_name FROM product_version WHERE barcode = '2000000000329'")).scalar()
    assert p08 in names and p08 not in no_onion   # Hành = UNKNOWN never passes the filter
    assert p32 in names and p32 not in vegan      # 3-in-1 coffee with milk powder is VEGETARIAN


def test_second_run_skips_what_exists(client, session, seeded):
    first, _ = _run(client)
    assert first.failures == []
    again, output = _run(client)
    assert again.failures == [], output
    assert again.created == {} and again.skipped["sellers"] == 5 and again.skipped["products"] == 42
    assert session.execute(text("SELECT COUNT(*) FROM product")).scalar() == 42


def test_main_exits_non_zero_and_prints_a_summary_on_failure(client, seeded, monkeypatch, capsys):
    monkeypatch.setenv("DEMO_MOD_EMAIL", MOD)
    monkeypatch.setenv("DEMO_MOD_PASSWORD", "sai-mat-khau")
    monkeypatch.setenv("DEMO_SELLER_PASSWORD", PASSWORD)
    assert loader.main([], client=client) == 1
    assert "lỗi: 1" in capsys.readouterr().out


def test_main_requires_the_password_variables(client, monkeypatch, capsys):
    for name in ("DEMO_MOD_EMAIL", "DEMO_MOD_PASSWORD", "DEMO_SELLER_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    assert loader.main([], client=client) == 2
    assert "DEMO_MOD_PASSWORD" in capsys.readouterr().out


def test_sample_orders_make_a_best_sellers_row_and_a_second_run_adds_none(demo_client, session, seeded):
    lines: list[str] = []
    buyer = ("khach.demo@demo.example.com", PASSWORD)
    kwargs = dict(mod_email=MOD, mod_password=PASSWORD, seller_password=PASSWORD, out=lines.append, buyer=buyer)
    first = loader.load(demo_client, **kwargs)
    assert first.failures == [], lines
    assert first.created["orders"] == 3 and first.created["reviews"] == 3
    statuses = dict(session.execute(text("SELECT status, COUNT(*) FROM shop_order GROUP BY status")).all())
    assert statuses.get("COMPLETED", 0) >= 3 and statuses.get("DELIVERED", 0) >= 3 and statuses.get("SHIPPING", 0) >= 1
    sold = [i for i in _search(demo_client, sort="best_selling")["items"] if i["sold_count"] > 0]
    assert len(sold) >= 5
    assert [i["sold_count"] for i in sold] == sorted((i["sold_count"] for i in sold), reverse=True)
    again = loader.load(demo_client, **kwargs)
    assert again.failures == [] and again.skipped["orders"] == 1 and "orders" not in again.created
    assert session.execute(text("SELECT COUNT(*) FROM orders")).scalar() == 3


def test_without_buyer_variables_the_loader_notes_that_no_orders_were_made(client, seeded):
    summary, output = _run(client)
    assert "bỏ qua đơn mẫu" in output and "orders" not in summary.created


def test_demo_products_show_their_real_photo_first_and_label_search_still_works(client, session, seeded):
    """Product photos (docs/demo-data/product_photos.json) are extra OTHER images: cards and the product page
    show them first, the FRONT / INGREDIENTS labels stay, and barcode image search still reads the labels."""
    summary, output = _run(client)
    assert summary.failures == [], output
    q = lambda sql: session.execute(text(sql)).all()  # noqa: E731
    with_photo = {b for (b,) in q("""SELECT DISTINCT v.barcode FROM version_image i JOIN product_version v USING (version_id)
                                     WHERE i.face = 'OTHER' AND i.file_url LIKE '%.jpg'""")}
    assert len(with_photo) == 39                              # 42 minus p02, p20, p39, left out (CREDITS.md)
    assert "2000000000015" in with_photo                      # p01 has one; p02, p20, p39 do not
    assert {"2000000000022", "2000000000206", "2000000000398"}.isdisjoint(with_photo)
    # One photo per version. p42 (NEED_MORE -> version 2) has two photo rows because version 2 copies version 1's images.
    assert q("SELECT version_id FROM version_image WHERE face = 'OTHER' GROUP BY version_id HAVING COUNT(*) > 1") == []
    assert q("""SELECT v.version_no, COUNT(*) FROM version_image i JOIN product_version v USING (version_id)
                WHERE v.barcode = '2000000000428' AND i.face = 'OTHER' GROUP BY v.version_no ORDER BY v.version_no""") == [(1, 1), (2, 1)]
    p01 = next(i for i in _search(client, q="Nước tương đậu nành")["items"])
    detail = client.get(f"/products/{p01['product_id']}").json()
    assert [im["face"] for im in detail["images"]] == ["OTHER", "FRONT", "INGREDIENTS"]   # photo, then the labels
    assert p01["display_image_id"] == detail["images"][0]["image_id"] != p01["front_image_id"]
    assert client.get(f"/product-images/{p01['display_image_id']}/file").headers["content-type"] == "image/jpeg"
    p20 = next(i for i in _search(client, q="Cà ri chay nước cốt dừa")["items"])
    assert p20["display_image_id"] == p20["front_image_id"] is not None                   # no photo: the FRONT label
    label = loader.DATA_DIR / "labels" / "p01_front.png"
    found = client.post("/search/by-image", files={"photo": (label.name, label.read_bytes(), "image/png")}).json()
    assert found["matched_by"] == "BARCODE" and [i["product_id"] for i in found["items"]] == [p01["product_id"]]
