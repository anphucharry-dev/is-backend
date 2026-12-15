"""Province matching of the simulated delivery partner (Decisions 2026-12-15 M4 #37)."""

import pytest

from app.integrations.delivery import QuoteRequest, SimulatedPartner, normalize_province, pickup_province


@pytest.mark.parametrize("raw", ["Thành phố Hồ Chí Minh", "TP. Hồ Chí Minh", "tp hồ chí minh", "  Hồ Chí  Minh "])
def test_province_names_normalise_to_one_form(raw):
    assert normalize_province(raw) == "ho chi minh"


def test_d_stroke_and_tinh_prefix():
    assert normalize_province("Tỉnh Đồng Nai") == normalize_province("dong nai") == "dong nai"


@pytest.mark.parametrize("address,expected", [
    ("12 Lê Lợi, Bến Nghé, Thành phố Hồ Chí Minh", "ho chi minh"),
    ("Kho số 3", None),
    ("3 Trần Hưng Đạo, ", None),
])
def test_only_the_last_comma_segment_of_the_pickup_address(address, expected):
    assert pickup_province(address) == expected


def test_fee_same_province_unreadable_pickup_is_inter_province():
    partner = SimulatedPartner()
    assert partner.quote(QuoteRequest("r1", "ha noi", "ha noi", 1)).fee == 20000
    assert partner.quote(QuoteRequest("r2", "ha noi", "ho chi minh", 1)).fee == 35000
    assert partner.quote(QuoteRequest("r3", None, None, 1)).fee == 35000


@pytest.mark.parametrize("raw", ["TP.HCM", "TPHCM", "TP. HCM", "Hồ Chí Minh", "HCM", "Sài Gòn", "Thành phố Hồ Chí Minh", "TP. Hồ Chí Minh"])
def test_every_spelling_of_ho_chi_minh_gives_one_key(raw):
    assert normalize_province(raw) == "ho chi minh"


@pytest.mark.parametrize("raw,key", [("Hà Nội", "ha noi"), ("HN", "ha noi"), ("TP. Đà Nẵng", "da nang"), ("Bình Dương", "binh duong")])
def test_other_provinces_and_short_forms(raw, key):
    assert normalize_province(raw) == key


# The pickup address of each demo seller (docs/demo-data/demo_catalog.json) and the province key it must give.
DEMO_PICKUPS = {
    "Vườn Chay An Lạc": ("12 Đường số 5, P. Linh Tây, TP. Thủ Đức, TP.HCM", "ho chi minh"),
    "Thiện Tâm Foods": ("Lô B3, KCN Demo, Bình Dương", "binh duong"),
    "Hạt Sen Organic": ("45 Nguyễn Văn Linh, Q.7, TP.HCM", "ho chi minh"),
    "Bếp Chay Cô Ba": ("8 Hẻm 120 Cách Mạng Tháng 8, Q.3, TP.HCM", "ho chi minh"),
    "Chay Phố Cổ": ("3 Hàng Chiếu, Hà Nội", "ha noi"),
}


@pytest.mark.parametrize("shop", list(DEMO_PICKUPS))
def test_demo_seller_pickup_province(shop):
    address, key = DEMO_PICKUPS[shop]
    assert pickup_province(address) == key


def test_demo_pickups_match_the_catalog_file():
    import json
    from pathlib import Path
    catalog = json.loads((Path(__file__).parents[2] / "docs/demo-data/demo_catalog.json").read_text(encoding="utf-8"))
    assert {s["shop_name"]: s["address"] for s in catalog["sellers"]} == {k: v[0] for k, v in DEMO_PICKUPS.items()}


def test_hcm_buyer_and_thu_duc_shop_pay_the_same_province_fee():
    buyer = normalize_province("TP. Hồ Chí Minh")
    pickup = pickup_province("12 Đường số 5, P. Linh Tây, TP. Thủ Đức, TP.HCM")
    assert SimulatedPartner().quote(QuoteRequest("r", pickup, buyer, 1)).fee == 20000
