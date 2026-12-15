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
