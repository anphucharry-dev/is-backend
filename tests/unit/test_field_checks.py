"""Every field check of a product version, one case that must speak and one that must stay silent."""

from dataclasses import replace
from datetime import date, timedelta

import pytest

from app.modules.products import field_checks as fc

TODAY = date(2026, 12, 24)
CATEGORIES = ("Gia vị và nước chấm", "Thực phẩm ăn liền", "Đồ hộp", "Đạm thực vật và thực phẩm khô", "Đồ uống", "Bánh và đồ ăn vặt")
ITEMS = [(1, "Trứng", True, True), (2, "Sữa", True, True), (3, "Mật ong", True, True), (4, "Hành", False, True), (5, "Tỏi", False, True),
         (9, "Đậu nành", False, False), (10, "Gluten (lúa mì)", False, False)]
EGG, MILK, HONEY, ONION, GARLIC, SOY, GLUTEN = (i[0] for i in ITEMS)


def avoid(**status):
    """avoid(MILK="PRESENT"): the others are ABSENT; None leaves an item undeclared."""
    given = {globals()[k]: v for k, v in status.items()}
    return [fc.Avoid(i, name, animal, mandatory, given.get(i, "ABSENT")) for i, name, animal, mandatory in ITEMS]


def photo(face="INGREDIENTS", text="Thành phần: nước, muối", **fields):
    return fc.Photo(face, text, [(k.upper(), v, conf) for k, (v, conf) in fields.items()])


def read(value, conf=0.9):
    return (value, conf)


GOOD = fc.Snapshot(
    values={"product_name": "Nước mắm chay", "brand": "An Lạc", "manufacturer": "Cơ sở An Lạc", "origin": "Việt Nam", "barcode": "2000000000015",
            "pack_size": "Chai 500 ml", "ingredients_text": "Nước, muối, đường", "warnings_text": None,
            "storage_instructions": "Nơi khô ráo", "diet_type": "VEGAN"},
    avoid=avoid(),
    photos=[photo("FRONT", "AN LẠC\nNước mắm chay\n500 ml", pack_size=read("500 ml")), photo(ingredients=read("nước, muối, đường"))],
    needs=[], expired_papers=[], batches=[], category="Gia vị và nước chấm", categories={c: n for n, c in enumerate(CATEGORIES, 1)}, granted=frozenset(CATEGORIES),
    category_lock=None,
    selling_status="ACTIVE", price=30_000, usual_price=32_000, today=TODAY, can_submit=True)


def values(**changes):
    return replace(GOOD, values={**GOOD.values, **changes})


def found(snapshot, field=None, severity=None):
    return [i for i in fc.run(snapshot) if (field is None or i.field == field) and (severity is None or i.severity == severity)]


def one(snapshot, field):
    hits = found(snapshot, field)
    assert len(hits) == 1, hits
    assert hits[0].message and hits[0].suggestion and hits[0].label
    return hits[0]


def test_a_correct_product_says_nothing():
    assert fc.run(GOOD) == []


# --- ERROR: only what the rules already refuse ----------------------------------------------------------

@pytest.mark.parametrize("field", ["product_name", "manufacturer", "origin", "pack_size", "ingredients_text", "storage_instructions", "diet_type"])
def test_empty_mandatory_field(field):
    assert one(values(**{field: "  "}), field).severity == "ERROR"


@pytest.mark.parametrize("field", ["brand", "barcode", "warnings_text"])
def test_empty_optional_field_is_fine(field):
    assert fc.run(values(**{field: ""})) == []


@pytest.mark.parametrize("face", ["FRONT", "INGREDIENTS"])
def test_missing_label_photo(face):
    s = replace(GOOD, photos=[p for p in GOOD.photos if p.face != face])
    assert one(s, f"image:{face}").severity == "ERROR"
    assert found(GOOD, f"image:{face}") == []


def test_undeclared_mandatory_item_is_an_error_and_an_optional_one_is_not():
    i = one(replace(GOOD, avoid=avoid(MILK=None, SOY=None)), f"avoid:{MILK}")
    assert i.severity == "ERROR" and i.suggested_value is None  # nothing on the label: nothing to suggest
    assert found(replace(GOOD, avoid=avoid(SOY=None))) == []


def test_undeclared_item_gets_the_status_the_text_shows():
    s = replace(values(ingredients_text="Bột mì, sữa bột"), avoid=avoid(MILK=None, GLUTEN="PRESENT"))
    assert one(s, f"avoid:{MILK}").suggested_value == "PRESENT"


def test_shop_and_category_block_only_a_version_that_can_be_submitted():
    assert one(replace(GOOD, granted=frozenset()), "category").severity == "ERROR"
    assert one(replace(GOOD, selling_status="TEMP_SUSPENDED"), "shop").severity == "ERROR"
    assert fc.run(replace(GOOD, granted=frozenset(), selling_status="SUSPENDED", can_submit=False)) == []


@pytest.mark.parametrize("barcode,bad", [("12AB5678", True), ("1234", True), ("2000000000015", False)])
def test_barcode_that_cannot_be_saved(barcode, bad):
    assert bool(found(values(barcode=barcode), "barcode", "ERROR")) is bad


# --- NEEDED: papers before approval ------------------------------------------------------------------------

@pytest.mark.parametrize("state,word,waiting", [("NOT_SUBMITTED", "Chưa có", False), ("INVALID", "không hợp lệ", False),
                                                ("EXPIRED", "hết hạn", False), ("UNCHECKED", "chưa kiểm tra", True)])
def test_required_paper(state, word, waiting):
    s = replace(GOOD, needs=[fc.Need(7, "Phiếu kết quả kiểm nghiệm", state, "Sai tên sản phẩm" if state == "INVALID" else None)])
    i = one(s, "doc:7")
    assert (i.severity, i.waiting, i.label) == ("NEEDED", waiting, "Phiếu kết quả kiểm nghiệm") and word in i.message
    assert ("Sai tên sản phẩm" in i.message) is (state == "INVALID")


def test_optional_paper_past_its_date_is_only_a_warning():
    assert one(replace(GOOD, expired_papers=[(8, "Chứng nhận chay", date(2026, 1, 2))]), "doc:8").severity == "WARNING"


# --- WARNING: declaration against the text ----------------------------------------------------------------------

@pytest.mark.parametrize("ingredients,item,declared,wanted", [
    ("Bột mì, đường, muối", "GLUTEN", "ABSENT", "PRESENT"),
    ("Nước, đậu nành (28%), muối", "SOY", "UNKNOWN", "PRESENT"),
    ("Đường, bột sữa, muối", "MILK", "MAY_CONTAIN", "PRESENT"),
    ("Muối, bột tỏi", "GARLIC", "ABSENT", "PRESENT"),
    ("Muối, gia vị (hành, tiêu)", "ONION", "ABSENT", "PRESENT"),
    ("Đường. Có thể chứa sữa", "MILK", "ABSENT", "MAY_CONTAIN"),
    ("Đường, muối. Không chứa sữa", "MILK", "PRESENT", "ABSENT"),
    ("Đường, muối. Không ngũ vị tân", "GARLIC", "PRESENT", "ABSENT"),
])
def test_ingredients_differ_from_declaration(ingredients, item, declared, wanted):
    s = replace(values(ingredients_text=ingredients, diet_type="VEGETARIAN"), avoid=avoid(**{item: declared}))
    i = one(s, f"avoid:{globals()[item]}")
    assert (i.severity, i.suggested_value) == ("WARNING", wanted)
    assert found(replace(s, avoid=avoid(**{item: wanted})), f"avoid:{globals()[item]}") == []  # the suggestion settles it


@pytest.mark.parametrize("ingredients", [
    "Nước, sữa đậu nành", "Sữa dừa, đường", "Muối, hương sữa", "Bột khoai mì, bột mì tinh", "Muối. Không hành, tỏi",
    "Đường. Không chứa trứng, sữa và mật ong", "Đường, không sử dụng sữa", "Muối tiêu chanh, gluten-free", "Bánh gạo, dầu cọ",
    "Đậu xanh không biến đổi gen", "Đường, soy milk"])
def test_words_that_do_not_name_the_item(ingredients):
    s = replace(values(ingredients_text=ingredients), avoid=avoid(SOY="PRESENT"))
    assert found(s) == []


def test_a_denied_item_does_not_hide_the_next_ingredient():
    s = replace(values(ingredients_text="Nước tương không gluten, sữa bột"), avoid=avoid())
    assert [i.field for i in fc.run(s)] == [f"avoid:{MILK}"]


@pytest.mark.parametrize("warning,wanted", [
    ("Có thể chứa sữa", "MAY_CONTAIN"), ("Chứa sữa", "PRESENT"), ("Sản xuất trên dây chuyền có chế biến sữa", "MAY_CONTAIN"),
    ("Không chứa sữa", None), ("Để xa tầm tay trẻ em", None)])
def test_warnings_text_differs_from_declaration(warning, wanted):
    hits = found(values(warnings_text=warning), f"avoid:{MILK}")
    assert [i.suggested_value for i in hits] == ([wanted] if wanted else [])


def test_present_without_a_known_word_is_not_questioned():
    s = replace(values(ingredients_text="Mì căn, tàu hũ, muối"), avoid=avoid(GLUTEN="PRESENT", SOY="PRESENT"))
    assert fc.run(s) == []


# --- WARNING: against the label photo -----------------------------------------------------------------------------

def label_photo(text, conf=0.9):
    return [GOOD.photos[0], photo(text=f"Thành phần: {text}", ingredients=read(text, conf))]


def test_label_names_something_the_declaration_leaves_out():
    s = replace(GOOD, photos=label_photo("nước, muối, bột mì"))
    assert one(s, f"avoid:{GLUTEN}").suggested_value == "PRESENT"
    assert "bột mì" in one(s, "ingredients_text").message
    ok = replace(values(ingredients_text="Nước, muối, bột mì"), photos=s.photos, avoid=avoid(GLUTEN="PRESENT"))
    assert fc.run(ok) == []


def test_heading_without_a_colon_is_read():
    text = "THÀNH PHẦN\nBột mì, đường, bơ (từ sữa), trứng\ngà, bột nở\nCảnh báo: Chứa lúa mì\nXuất xứ: Việt Nam"
    s = replace(GOOD, photos=[GOOD.photos[0], photo(text=text, warning=read("chứa lúa mì"))])
    assert {i.field for i in fc.run(s)} == {f"avoid:{GLUTEN}", f"avoid:{MILK}", f"avoid:{EGG}", "ingredients_text"}
    blurred = replace(GOOD, photos=[GOOD.photos[0], photo(text="THÀNH PHẦN\nBột mì\nXuất xứ: X", warning=read("x", 0.3))])
    assert {i.severity for i in fc.run(blurred)} == {"INFO"}


def test_the_diet_class_on_the_front_is_not_an_ingredient_list():
    front = photo("FRONT", "CÔ BA\nKẹo gừng mật ong\nCHAY (CÓ TRỨNG/SỮA/MẬT ONG)\n100 g")
    s = replace(values(diet_type="VEGETARIAN"), photos=[front, GOOD.photos[1]], avoid=avoid(HONEY="PRESENT"))
    assert fc.run(s) == []
    assert [i.field for i in fc.run(replace(s, avoid=avoid()))] == [f"avoid:{HONEY}"]  # the name still counts


def test_a_doubtful_reading_accuses_nobody():
    s = replace(GOOD, photos=label_photo("nước, muối, bột mì", conf=0.4))
    assert {i.severity for i in fc.run(s)} == {"INFO"}


def test_a_denial_that_wraps_over_two_lines_is_still_a_denial():
    s = replace(GOOD, photos=[GOOD.photos[0], photo(text="Thành phần: nước\nKhông chứa trứng,\nsữa", ingredients=read("nước"))])
    assert fc.run(s) == []


def test_unread_photo_says_unread_and_not_wrong():
    s = replace(GOOD, photos=[photo("FRONT", None), photo(text=None)])
    assert {(i.field, i.severity) for i in fc.run(s)} == {("image:FRONT", "INFO"), ("image:INGREDIENTS", "INFO")}
    assert all("không đọc được" in i.message.lower() for i in fc.run(s))


@pytest.mark.parametrize("read_value,declared,differs", [
    ("250 ml", "Chai 500 ml", True), ("500 ml", "Chai 0,5 lít", False), ("160 g", "Hộp 10 gói x 16 g", False), ("16 g", "Hộp 10 gói x 16 g", False),
    ("200 g", "Hộp 4 cái", False)])
def test_pack_size_against_the_front_label(read_value, declared, differs):
    s = replace(values(pack_size=declared), photos=[photo("FRONT", read_value, pack_size=read(read_value)), GOOD.photos[1]])
    hits = found(s, "pack_size")
    assert bool(hits) is differs
    if differs:
        assert hits[0].suggested_value == "Chai 250 ml"


def test_barcode_check_digit_and_label():
    wrong = one(values(barcode="2000000000016"), "barcode")
    assert wrong.severity == "WARNING" and wrong.suggested_value is None  # the right digit is never guessed
    with_code = [*GOOD.photos, photo("BARCODE", "2000000000022", barcode=read("2000000000022"))]
    assert one(replace(GOOD, photos=with_code), "barcode").suggested_value == "2000000000022"
    assert one(replace(values(barcode="2000000000016"), photos=with_code), "barcode").suggested_value == "2000000000022"
    assert found(replace(values(barcode="2000000000022"), photos=with_code)) == []


@pytest.mark.parametrize("item", ["EGG", "MILK", "HONEY"])
def test_vegan_with_an_animal_product(item):
    s = replace(GOOD, avoid=avoid(**{item: "PRESENT"}))
    i = one(s, "diet_type")
    assert (i.severity, i.suggested_value) == ("WARNING", "VEGETARIAN")
    assert found(replace(s, values={**s.values, "diet_type": "VEGETARIAN"}), "diet_type") == []
    assert found(replace(GOOD, avoid=avoid(**{item: "MAY_CONTAIN"})), "diet_type") == []


def test_vegan_against_a_vegetarian_only_claim_on_the_label():
    s = replace(GOOD, photos=[photo("FRONT", "Bánh chay trứng sữa"), GOOD.photos[1]])
    assert one(s, "diet_type").suggested_value == "VEGETARIAN"


@pytest.mark.parametrize("name,category,odd", [
    ("Trà hoa cúc khô", "Bánh và đồ ăn vặt", True), ("Bánh quy yến mạch", "Đồ uống", True), ("Nước tương nấm", "Đồ uống", True),
    ("Trà hoa cúc khô", "Đồ uống", False), ("Bánh mì chay", "Bánh và đồ ăn vặt", False), ("Phở mai chay", "Bánh và đồ ăn vặt", False),
    ("Nước dừa đóng hộp", "Đồ hộp", False), ("Đậu hũ ky khô", "Đồ hộp", False), ("Món mới lạ", "Đồ uống", False)])
def test_name_suggests_another_category(name, category, odd):
    s = replace(values(product_name=name), category=category)
    assert [i.severity for i in found(s, "category")] == (["WARNING"] if odd else [])


def test_category_suggestion_only_when_it_can_be_followed():
    s = replace(values(product_name="Trà hoa cúc"), category="Bánh và đồ ăn vặt")
    assert one(s, "category").suggested_value == str(s.categories["Đồ uống"])
    not_granted = one(replace(s, granted=s.granted - {"Đồ uống"}), "category")
    assert not_granted.suggested_value is None and "chưa được cấp" in not_granted.suggestion
    approved = one(replace(s, category_lock="APPROVED"), "category")
    assert approved.suggested_value is None and "sản phẩm mới" in approved.suggestion
    waiting = one(replace(s, category_lock="PENDING"), "category")
    assert waiting.suggested_value is None and "Rút lại" in waiting.suggestion
    refused = one(replace(s, granted=s.granted - {s.category}), "category")  # an error, with the same way out
    assert refused.severity == "ERROR" and refused.suggested_value == str(s.categories["Đồ uống"])


# --- what the label says about each item: the moderator's table and the older conflict flag ----------------------------

def test_label_reading_per_item():
    s = replace(GOOD, photos=label_photo("nước, bột mì, sữa bột. Có thể chứa trứng"))
    says = fc.label_readings(s.photos, s.avoid)
    assert {says[i][0] for i in (MILK, GLUTEN)} == {"SEEN"} and says[MILK][1] == ["sữa"]
    assert says[EGG] == ("MAY_CONTAIN", ["trứng"]) and says[HONEY] == ("NOT_SEEN", [])
    unread = fc.label_readings([photo("FRONT", "AN LẠC"), photo(text=None)], s.avoid)
    assert {r for r, _ in unread.values()} == {"UNREAD"}


def test_conflict_flag_uses_the_same_reading():
    diet_class = photo("FRONT", "CÔ BA\nMứt gừng\nCHAY (CÓ TRỨNG/SỮA/MẬT ONG)")
    declared = avoid(HONEY="PRESENT")
    assert not fc.label_check([diet_class, GOOD.photos[1]], "VEGETARIAN", declared).conflict_flag
    assert fc.label_check([diet_class, GOOD.photos[1]], "VEGAN", declared).vegetarian_claims  # still odd for a vegan product
    assert fc.label_check(label_photo("bột mì, bơ, bột sữa"), "VEGAN", avoid()).avoid_conflicts[0].item_name == "Sữa"  # p41


@pytest.mark.parametrize("price,usual,odd", [(320_000, 32_000, True), (150_000, 32_000, False), (3_000_000, None, True), (900_000, None, False)])
def test_unusually_high_price(price, usual, odd):
    assert bool(found(replace(GOOD, price=price, usual_price=usual), "price")) is odd


def test_batch_past_its_expiry_date():
    past, today = fc.Lot(3, "AL-1", TODAY - timedelta(days=1), 5), fc.Lot(4, "AL-2", TODAY, 5)
    assert [i.field for i in fc.run(replace(GOOD, batches=[past, today]))] == ["batch:3"]
    assert fc.run(replace(GOOD, batches=[replace(past, quantity=0)])) == []  # nothing left of it


def test_only_the_rules_of_today_are_errors():
    """A product full of doubtful values still has no ERROR: warnings never block."""
    s = replace(values(product_name="Trà sữa", barcode="2000000000016", ingredients_text="Bột mì, sữa, trứng"), price=9_000_000,
                avoid=avoid(HONEY="PRESENT"), batches=[fc.Lot(1, "A", date(2020, 1, 1), 1)], needs=[fc.Need(7, "Phiếu", "INVALID", None)])
    assert {i.severity for i in fc.run(s)} == {"WARNING", "NEEDED"}
