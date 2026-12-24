"""UC03 · Search products and the product detail page (ERD §8 dietary filter and purchasability;
Decisions 2026-12-15 M3: #31–#34, missing rows, stable sort)."""

from datetime import date, timedelta

import pytest
from sqlalchemy import delete, update

from app.models import Product, Seller, VersionAvoidStatus
from tests.product_factories import (
    active_seller,
    add_label_photos,
    create_product,
    decide,
    mandatory_statuses,
    product_reference,
    valid_product_doc,
)

FUTURE = (date.today() + timedelta(days=200)).isoformat()


@pytest.fixture
def ref(session):
    return product_reference(session)


@pytest.fixture
def shop(client, session, ref):
    return active_seller(client, session, ref)


def on_sale(client, h, ref, ocr, price=30000, category="cat_sauce", batches=((FUTURE, 10),), docs=(), **content) -> dict:
    """Create, photograph, submit, approve and stock one product. Returns ids."""
    product = create_product(client, h, ref, category=category, price=price, **content)
    product_id, version_id = product["product_id"], product["latest_version"]["version_id"]
    if docs:
        client.put(f"/sellers/me/versions/{version_id}/documents", headers=h, json={"document_ids": list(docs)})
    add_label_photos(client, h, version_id, ocr)
    assert client.post(f"/sellers/me/versions/{version_id}/submit", headers=h).status_code == 200
    assert decide(client, version_id, "APPROVE").status_code == 200
    for i, (expiry, qty) in enumerate(batches):
        r = client.post(f"/sellers/me/products/{product_id}/batches", headers=h,
                        json={"batch_code": f"L{i}", "expiry_date": expiry, "quantity_on_hand": qty})
        assert r.status_code == 201, r.text
    return {"product_id": product_id, "version_id": version_id}


def search(client, **params) -> dict:
    r = client.get("/products/search", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def names(body: dict) -> list[str]:
    return [i["product_name"] for i in body["items"]]


# --- text, barcode, accents ---------------------------------------------------------------------

def test_keyword_matches_name_brand_manufacturer_not_ingredients(client, ref, shop, fake_ocr):
    _, h = shop
    on_sale(client, h, ref, fake_ocr, product_name="Nước tương nấm", brand="Chay An")
    on_sale(client, h, ref, fake_ocr, product_name="Tương ớt", brand="Bếp Xanh", manufacturer="Cơ sở Nấm Việt")
    on_sale(client, h, ref, fake_ocr, product_name="Muối mè", brand="Khác", ingredients_text="Mè, muối, nấm hương")
    assert sorted(names(search(client, q="nấm"))) == ["Nước tương nấm", "Tương ớt"]  # name + manufacturer
    assert names(search(client, q="bếp xanh")) == ["Tương ớt"]
    assert names(search(client, q="hương")) == []  # ingredients are not searched


@pytest.mark.parametrize("keyword,expected", [
    ("dau hu", "Đậu hũ non"),
    ("DAU HU", "Đậu hũ non"),
    ("duong", "Đường thốt nốt"),
    ("Đường", "Đường thốt nốt"),
    ("sua dau nanh", "Sữa đậu nành"),
])
def test_search_ignores_case_and_accents_including_d_stroke(client, ref, shop, fake_ocr, keyword, expected):
    _, h = shop
    for name in ("Đậu hũ non", "Đường thốt nốt", "Sữa đậu nành"):
        on_sale(client, h, ref, fake_ocr, product_name=name, brand="Chay An")
    assert names(search(client, q=keyword)) == [expected]


def test_ranking_barcode_then_prefix_then_contains_then_brand(client, ref, shop, fake_ocr):
    _, h = shop
    on_sale(client, h, ref, fake_ocr, product_name="Bánh tương", brand="X")                          # contains
    on_sale(client, h, ref, fake_ocr, product_name="Muối", brand="Tương Việt")                       # brand
    on_sale(client, h, ref, fake_ocr, product_name="Tương đen", brand="X")                           # prefix
    assert names(search(client, q="tương")) == ["Tương đen", "Bánh tương", "Muối"]


def test_barcode_is_an_exact_match(client, ref, shop, fake_ocr):
    _, h = shop
    on_sale(client, h, ref, fake_ocr, product_name="Nước tương", barcode="2001234567893")
    on_sale(client, h, ref, fake_ocr, product_name="Tương ớt", barcode="2001234567800")
    assert names(search(client, barcode="2001234567893")) == ["Nước tương"]
    assert search(client, barcode="200123456789")["items"] == []


def test_no_match_returns_an_empty_page(client, ref, shop, fake_ocr):
    _, h = shop
    on_sale(client, h, ref, fake_ocr)
    body = search(client, q="không có gì")
    assert body == {"items": [], "total": 0, "page": 1, "page_size": 20}


def test_category_filter(client, ref, shop, fake_ocr):
    _, h = shop
    on_sale(client, h, ref, fake_ocr, product_name="Nước tương", category="cat_sauce")
    doc = valid_product_doc(client, h, ref["dt_test_report"])
    on_sale(client, h, ref, fake_ocr, product_name="Bánh quy", category="cat_snack", docs=(doc,))
    assert names(search(client, category_id=ref["cat_snack"])) == ["Bánh quy"]


# --- only purchasable products --------------------------------------------------------------------

def test_only_purchasable_products_are_found(client, session, ref, shop, fake_ocr):
    seller_id, h = shop
    ok = on_sale(client, h, ref, fake_ocr, product_name="Tương A")
    hidden = on_sale(client, h, ref, fake_ocr, product_name="Tương B")
    expired = on_sale(client, h, ref, fake_ocr, product_name="Tương C", batches=(((date.today() - timedelta(days=1)).isoformat(), 5),))
    pending = on_sale(client, h, ref, fake_ocr, product_name="Tương D")
    create_product(client, h, ref, product_name="Tương E")  # draft only
    client.patch(f"/sellers/me/products/{hidden['product_id']}", headers=h, json={"seller_hidden": True})
    v2 = client.post(f"/sellers/me/products/{pending['product_id']}/versions", headers=h).json()["version_id"]
    client.post(f"/sellers/me/versions/{v2}/submit", headers=h)
    assert names(search(client, q="tương")) == ["Tương A"]
    for gone in (hidden, expired, pending):
        r = client.get(f"/products/{gone['product_id']}")
        assert r.status_code == 404 and r.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
    session.execute(update(Seller).where(Seller.seller_id == seller_id).values(selling_status="TEMP_SUSPENDED"))
    session.commit()
    assert search(client, q="tương")["items"] == []
    assert client.get(f"/products/{ok['product_id']}").status_code == 404


# --- dietary filter (§8) ----------------------------------------------------------------------------

@pytest.fixture
def diet_catalog(client, ref, shop, fake_ocr):
    _, h = shop
    return {
        "vegan": on_sale(client, h, ref, fake_ocr, product_name="Tương thuần chay"),
        "vegan_may": on_sale(client, h, ref, fake_ocr, product_name="Bánh có thể chứa sữa",
                             avoid_statuses=mandatory_statuses(ref, milk="MAY_CONTAIN")),
        "vegan_unknown": on_sale(client, h, ref, fake_ocr, product_name="Mì trứng chưa rõ",
                                 avoid_statuses=mandatory_statuses(ref, egg="UNKNOWN")),
        "veg_milk": on_sale(client, h, ref, fake_ocr, product_name="Cà phê sữa", diet_type="VEGETARIAN",
                            avoid_statuses=mandatory_statuses(ref, milk="PRESENT")),
        "onion_unknown": on_sale(client, h, ref, fake_ocr, product_name="Hạt nêm hành chưa rõ",
                                 avoid_statuses=mandatory_statuses(ref, onion="UNKNOWN")),
        "plant_milk": on_sale(client, h, ref, fake_ocr, product_name="Sữa đậu nành"),
    }


def test_vegan_mode_shows_only_vegan_with_animal_items_absent_or_may_contain(client, ref, diet_catalog):
    body = search(client, diet="VEGAN")
    assert sorted(names(body)) == sorted(["Tương thuần chay", "Bánh có thể chứa sữa", "Hạt nêm hành chưa rõ", "Sữa đậu nành"])
    warn = {i["product_name"]: i["may_contain"] for i in body["items"]}
    assert warn["Bánh có thể chứa sữa"] == ["Sữa"] and warn["Tương thuần chay"] == []


def test_non_vegan_mode_also_shows_vegetarian(client, ref, diet_catalog):
    assert "Cà phê sữa" in names(search(client, diet="NON_VEGAN"))
    assert "Cà phê sữa" not in names(search(client, diet="VEGAN"))


def test_avoid_filter_passes_only_absent(client, ref, diet_catalog):
    body = names(search(client, avoid=[ref["ai_onion"]]))
    assert "Hạt nêm hành chưa rõ" not in body and "Tương thuần chay" in body
    milk = names(search(client, avoid=[ref["ai_milk"]]))
    assert "Bánh có thể chứa sữa" not in milk and "Cà phê sữa" not in milk and "Sữa đậu nành" in milk


def test_diet_and_avoid_filters_combine(client, ref, diet_catalog):
    assert sorted(names(search(client, diet="VEGAN", avoid=[ref["ai_onion"], ref["ai_milk"]]))) == [
        "Sữa đậu nành", "Tương thuần chay"]


def test_missing_avoid_row_excludes_in_vegan_mode_and_avoid_filter(client, session, ref, diet_catalog):
    vid = diet_catalog["vegan"]["version_id"]
    session.execute(delete(VersionAvoidStatus).where(VersionAvoidStatus.version_id == vid,
                                                     VersionAvoidStatus.avoid_item_id.in_([ref["ai_honey"], ref["ai_onion"]])))
    session.commit()
    assert "Tương thuần chay" not in names(search(client, diet="VEGAN"))
    assert "Tương thuần chay" not in names(search(client, avoid=[ref["ai_onion"]]))
    assert "Tương thuần chay" in names(search(client))  # no filter: still listed


def test_unknown_avoid_item_is_refused(client, ref, diet_catalog):
    r = client.get("/products/search", params={"avoid": [999]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "UNKNOWN_AVOID_ITEM"


# --- sorting and pagination ---------------------------------------------------------------------------

def test_sort_by_price_keeps_filters(client, ref, shop, fake_ocr):
    _, h = shop
    on_sale(client, h, ref, fake_ocr, product_name="Tương 3", price=30000)
    on_sale(client, h, ref, fake_ocr, product_name="Tương 1", price=10000)
    on_sale(client, h, ref, fake_ocr, product_name="Tương 2", price=20000)
    on_sale(client, h, ref, fake_ocr, product_name="Mì", price=5000)
    assert names(search(client, q="tương", sort="price_asc")) == ["Tương 1", "Tương 2", "Tương 3"]
    assert names(search(client, q="tương", sort="price_desc")) == ["Tương 3", "Tương 2", "Tương 1"]


@pytest.mark.parametrize("sort", ["relevance", "price_asc", "price_desc"])
def test_equal_prices_paginate_stably_by_product_id(client, ref, shop, fake_ocr, sort):
    _, h = shop
    ids = [on_sale(client, h, ref, fake_ocr, product_name=f"Tương {i}", price=15000)["product_id"] for i in range(5)]
    pages = [search(client, q="tương", sort=sort, page=p, page_size=2) for p in (1, 2, 3)]
    got = [i["product_id"] for page in pages for i in page["items"]]
    assert sorted(got) == sorted(ids) and len(got) == 5  # no duplicate, none missing
    assert got == sorted(got) if sort != "relevance" else len(set(got)) == 5
    assert [p["total"] for p in pages] == [5, 5, 5] and len(pages[2]["items"]) == 1


def test_page_size_limits(client, ref, shop, fake_ocr):
    assert client.get("/products/search", params={"page_size": 101}).status_code == 422
    assert client.get("/products/search", params={"page": 0}).status_code == 422


# --- detail page and public photos ----------------------------------------------------------------------

def test_detail_shows_label_price_expiry_and_verified_content(client, session, ref, shop, fake_ocr):
    _, h = shop
    doc = valid_product_doc(client, h, ref["dt_test_report"])
    soon = (date.today() + timedelta(days=30)).isoformat()
    p = on_sale(client, h, ref, fake_ocr, category="cat_snack", docs=(doc,), price=45000, product_name="Bánh quy",
                avoid_statuses=mandatory_statuses(ref, milk="MAY_CONTAIN"), batches=((FUTURE, 10), (soon, 5)))
    body = client.get(f"/products/{p['product_id']}").json()
    assert body["product_name"] == "Bánh quy" and body["current_price"] == 45000
    assert body["earliest_expiry_date"] == soon and body["available_quantity"] == 15
    assert body["storage_instructions"] == "Nơi khô ráo" and body["ingredients_text"]
    assert body["shop"]["shop_name"] == "Chay An"
    assert body["verified_documents"][0]["type_name"] == "Phiếu kết quả kiểm nghiệm"
    assert body["verified_documents"][0]["checked_at"].endswith("+07:00")
    assert "file_url" not in body["verified_documents"][0] and "document_no" not in body["verified_documents"][0]
    assert {a["item_name"]: a["status"] for a in body["avoid_statuses"]}["Sữa"] == "MAY_CONTAIN"
    assert body["approved_at"].endswith("+07:00")
    assert [i["face"] for i in body["images"]] == ["FRONT", "INGREDIENTS"]


def test_photos_of_the_version_on_sale_are_public_others_are_not(client, session, ref, shop, fake_ocr):
    _, h = shop
    p = on_sale(client, h, ref, fake_ocr)
    image_id = client.get(f"/products/{p['product_id']}").json()["images"][0]["image_id"]
    r = client.get(f"/product-images/{image_id}/file")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    draft = create_product(client, h, ref)["latest_version"]["version_id"]
    draft_image = add_label_photos(client, h, draft, fake_ocr)["images"][0]["image_id"]
    assert client.get(f"/product-images/{draft_image}/file").status_code == 401
    session.execute(update(Product).where(Product.product_id == p["product_id"]).values(staff_hidden=True))
    session.commit()
    assert client.get(f"/product-images/{image_id}/file").status_code == 401  # no longer on sale


def test_detail_of_unknown_product(client, ref):
    r = client.get("/products/999")
    assert r.status_code == 404 and r.json()["error"]["code"] == "PRODUCT_NOT_FOUND"


# --- data-derived badges: Đã bán, Mới lên sàn, Thuần chay (read-only, no schema change) ---------------------

def test_badges_sold_count_only_from_delivered_orders_new_flag_and_vegan_flag(client, session, demo_client, fixed_clock, fake_ocr):
    from tests.fulfilment_factories import demo_event, placed, shipped

    p = placed(demo_client, session, fake_ocr)  # shop 1: 2 x p1, shop 2: 1 x p2, both COD and not delivered yet
    before = {i["product_id"]: i for i in demo_client.get("/products/search").json()["items"]}
    assert before[p["p1"]]["sold_count"] == 0 and before[p["p2"]]["sold_count"] == 0  # PLACED/ACCEPTED never counts
    shipment_id = shipped(demo_client, p["h1"], p["so1"])
    for milestone in ("PICKED_UP", "IN_TRANSIT", "DELIVERED"):
        assert demo_event(demo_client, p["h1"], shipment_id, milestone).status_code == 200
    body = demo_client.get("/products/search").json()
    items = {i["product_id"]: i for i in body["items"]}
    assert items[p["p1"]]["sold_count"] == 2 and items[p["p2"]]["sold_count"] == 0
    assert demo_client.get(f"/products/{p['p1']}").json()["sold_count"] == 2
    # best_selling puts the product with sales first; ties keep the newest-first order
    assert [i["product_id"] for i in demo_client.get("/products/search", params={"sort": "best_selling"}).json()["items"]][0] == p["p1"]
    # new on sale for 14 days after approval, then the flag drops
    assert items[p["p1"]]["is_new"] is True
    fixed_clock.advance(days=13)
    assert demo_client.get(f"/products/{p['p1']}").json()["is_new"] is True
    fixed_clock.advance(days=2)
    assert demo_client.get(f"/products/{p['p1']}").json()["is_new"] is False
    assert all(i["is_new"] is False for i in demo_client.get("/products/search").json()["items"])


def test_vegan_flag_follows_the_vegan_filter_rule(client, ref, diet_catalog):
    flags = {i["product_name"]: i["is_vegan"] for i in search(client)["items"]}
    assert flags == {"Tương thuần chay": True, "Bánh có thể chứa sữa": True, "Mì trứng chưa rõ": False,
                     "Cà phê sữa": False, "Hạt nêm hành chưa rõ": True, "Sữa đậu nành": True}
    assert sorted(n for n, v in flags.items() if v) == sorted(names(search(client, diet="VEGAN")))


def test_extra_spaces_between_words_do_not_matter(client, ref, shop, fake_ocr):
    """QA Q16: "đậu   hũ" found nothing."""
    _, h = shop
    on_sale(client, h, ref, fake_ocr, product_name="Đậu hũ ky khô")
    assert names(search(client, q="  đậu   hũ ")) == names(search(client, q="đậu hũ")) == ["Đậu hũ ky khô"]
