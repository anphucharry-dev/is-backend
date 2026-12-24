"""Decisions 2026-12-15, #21 and #22: OCR fields and label-conflict warnings (hints only)."""

from decimal import Decimal

import pytest

from app.integrations.ocr import OcrResult, parse_tsv
from app.models.enums import OcrFieldName, ReadStatus
from app.modules.products import label
from app.modules.products.field_checks import Avoid, Photo, label_check
from tests.fakes import FakeOcr

EGG, MILK, HONEY, ONION = (1, "Trứng", True), (2, "Sữa", True), (3, "Mật ong", True), (4, "Hành", False)


def _declared(status_by_item: dict[tuple, str]) -> list[Avoid]:
    return [Avoid(i, n, a, True, s) for (i, n, a), s in status_by_item.items()]


def _conflict_items(texts, diet="VEGAN", **statuses):
    items = {EGG: statuses.get("egg", "ABSENT"), MILK: statuses.get("milk", "ABSENT"),
             HONEY: statuses.get("honey", "ABSENT"), ONION: statuses.get("onion", "ABSENT")}
    return label_check([Photo("INGREDIENTS", t, []) for t in texts], diet, _declared(items))


# --- keywords ---------------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "Thành phần: bột mì, đường, bơ, bột sữa, đậu phộng",  # p41
    "Chứa lúa mì, sữa, đậu phộng.",
    "Ingredients: wheat, whey powder",
    "Thành phần: bột mì, không chất bảo quản, bột sữa",  # negation too far away
])
def test_milk_on_the_label_conflicts_with_absent(text):
    result = _conflict_items([text])
    assert [c.item_name for c in result.avoid_conflicts] == ["Sữa"]
    assert result.conflict_flag


@pytest.mark.parametrize("text", [
    "Thành phần: sữa đậu nành, đường",
    "Sữa dừa nguyên chất",
    "Sữa hạt điều rang",
    "Sữa hạt sen",
    "Nước, sữa yến mạch, muối",
    "Ingredients: soy milk, coconut milk, oat milk",
    "Peanut butter, cocoa butter",
    "Bánh quy bơ đậu phộng thuần chay",  # "bơ" alone (peanut butter, avocado) is not a milk keyword
    "Không chứa trứng, sữa và mật ong",
    "Egg-free, dairy free",
    "Sửa đổi bao bì",  # "sửa" (to repair) is not "sữa"
])
def test_plant_milks_and_negations_do_not_conflict(text):
    assert _conflict_items([text]).avoid_conflicts == []


def test_unknown_declaration_conflicts_too():
    result = _conflict_items(["Thành phần: bột mì, trứng gà"], egg="UNKNOWN")
    assert [(c.item_name, c.declared, c.keywords) for c in result.avoid_conflicts] == [("Trứng", "UNKNOWN", ["trứng"])]


@pytest.mark.parametrize("status", ["PRESENT", "MAY_CONTAIN"])
def test_present_or_may_contain_declarations_match_the_label(status):
    assert _conflict_items(["Có thể chứa sữa"], milk=status).avoid_conflicts == []


def test_honey_and_egg_keywords():
    result = _conflict_items(["Thành phần: bột mì, mật ong, lòng đỏ trứng"])
    assert {c.item_name for c in result.avoid_conflicts} == {"Trứng", "Mật ong"}


def test_non_animal_items_are_not_checked_by_keywords():
    assert _conflict_items(["Thành phần: hành phi, tỏi"]).avoid_conflicts == []


def test_text_case_and_unicode_form_do_not_matter():
    decomposed = "BỘT SỮA".encode().decode()  # composed
    import unicodedata
    nfd = unicodedata.normalize("NFD", decomposed)
    assert [c.item_name for c in _conflict_items([nfd]).avoid_conflicts] == ["Sữa"]


def test_no_text_no_warning():
    assert not _conflict_items([]).conflict_flag


# --- vegan claim ------------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["Sản phẩm chay trứng sữa", "Lacto-ovo vegetarian", "Phù hợp người ăn chay có sữa"])
def test_vegetarian_only_claim_on_a_vegan_declaration_is_flagged(text):
    result = _conflict_items([text])
    assert result.vegetarian_claims and result.conflict_flag


def test_vegetarian_claim_is_fine_for_a_vegetarian_declaration():
    result = _conflict_items(["Sản phẩm chay trứng sữa"], diet="VEGETARIAN", egg="PRESENT", milk="PRESENT")
    assert result.vegetarian_claims == [] and not result.conflict_flag


@pytest.mark.parametrize("text", ["THUẦN CHAY", "100% vegan", "Bếp Chay Cô Ba"])
def test_vegan_claims_and_shop_names_with_chay_are_not_conflicts(text):
    assert not _conflict_items([text]).conflict_flag


# --- reading fields ---------------------------------------------------------------------------

def _result(text: str) -> OcrResult:
    fake = FakeOcr()
    return fake.read(fake.image(text), ".png")


def test_ingredients_photo_gives_ingredients_and_warning_with_boxes():
    text, fields = label.read_fields("INGREDIENTS", _result(
        "THÀNH PHẦN\nThành phần: bột mì, đường, bơ, bột sữa,\nđậu phộng, bột nở. Chứa lúa mì, sữa, đậu\nphộng.\n"
        "Nhà sản xuất: Cơ sở Bếp Chay Cô Ba (mô phỏng)"))
    by_name = {f.field_name: f for f in fields}
    ing = by_name[OcrFieldName.INGREDIENTS]
    assert ing.read_status is ReadStatus.READ
    assert ing.read_value.startswith("bột mì") and "bột nở" in ing.read_value and "Chứa" not in ing.read_value
    assert ing.box is not None and ing.box[2] > 0 and ing.box[3] > 30  # spans two lines
    assert ing.confidence == Decimal("0.9")
    assert by_name[OcrFieldName.WARNING].read_value.startswith("Chứa lúa mì")
    assert "Thành phần" in text


def test_front_photo_reads_pack_size_and_vegan_claim_but_never_guesses_name_or_brand():
    _, fields = label.read_fields("FRONT", _result("CÔ BA\nBánh quy bơ đậu phộng\n180 g\nTHUẦN CHAY"))
    by_name = {f.field_name: f for f in fields}
    assert by_name[OcrFieldName.PACK_SIZE].read_value == "180 g"
    assert by_name[OcrFieldName.VEGAN_CLAIM].read_value == "THUẦN CHAY"
    assert by_name[OcrFieldName.NAME].read_status is ReadStatus.UNREADABLE
    assert by_name[OcrFieldName.BRAND].read_status is ReadStatus.UNREADABLE


def test_barcode_needs_a_valid_check_digit():
    _, ok = label.read_fields("BARCODE", _result("2001234567893"))
    assert ok[0].read_value == "2001234567893"
    _, bad = label.read_fields("BARCODE", _result("2001234567890"))
    assert bad[0].read_status is ReadStatus.UNREADABLE


@pytest.mark.parametrize("face", ["FRONT", "INGREDIENTS", "BARCODE"])
def test_without_an_engine_every_expected_field_is_unreadable(face):
    text, fields = label.read_fields(face, None)
    assert text is None
    assert [f.field_name for f in fields] == label.EXPECTED_FIELDS[face]
    assert all(f.read_status is ReadStatus.UNREADABLE and f.read_value is None and f.box is None for f in fields)


def test_parse_tesseract_tsv_keeps_words_and_boxes():
    tsv = ("level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
           "4\t1\t1\t1\t1\t0\t10\t20\t300\t30\t-1\t\n"
           "5\t1\t1\t1\t1\t1\t10\t20\t80\t30\t95.5\tBột\n"
           "5\t1\t1\t1\t1\t2\t95\t20\t60\t30\t91\tsữa\n"
           "5\t1\t1\t1\t2\t1\t10\t60\t60\t30\t-1\t \n")
    words = parse_tsv(tsv)
    assert [(w.text, w.left, w.conf) for w in words] == [("Bột", 10, 95.5), ("sữa", 95, 91.0)]
    assert OcrResult(words=words, engine="tesseract").text == "Bột sữa"
