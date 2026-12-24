"""Words for meat, poultry, fish, seafood, their sauces, gelatin, lard and bone broth: for every word a case that must
speak and the look-alikes that must stay silent."""

from dataclasses import replace

import pytest

from app.modules.products import field_checks as fc
from app.modules.products import meat
from tests.unit.test_field_checks import GOOD, photo, read, values

VIETNAMESE = [w for w in meat.WORDS if w not in meat.ENGLISH]


def serious(snapshot, field="ingredients_text"):
    return [i for i in fc.run(snapshot) if i.field == field and i.severity == "SERIOUS"]


@pytest.mark.parametrize("diet", ["VEGAN", "VEGETARIAN"])
@pytest.mark.parametrize("word", meat.WORDS)
def test_every_word_speaks_whatever_the_diet(word, diet):
    s = values(ingredients_text=f"Nước, {word}, muối", diet_type=diet)
    (issue,) = serious(s)
    assert f"“{word}”" in issue.message and issue.suggested_value is None


@pytest.mark.parametrize("word", VIETNAMESE)
@pytest.mark.parametrize("pattern", ["{} chay", "{} (chay)", "{} viên chay", "Không chứa {}", "Không có {}", "Hương {} (thực vật)", "{} giả"])
def test_every_vietnamese_word_is_silent_when_it_is_vegetarian(word, pattern):
    assert serious(values(ingredients_text=f"Nước, muối. {pattern.format(word)}")) == []


@pytest.mark.parametrize("word", sorted(meat.ENGLISH))
@pytest.mark.parametrize("pattern", ["vegan {}", "no {}", "plant-based {}", "{}-free", "{} flavour"])
def test_every_english_word_is_silent_when_it_is_vegetarian(word, pattern):
    assert serious(values(ingredients_text=f"Water, salt. {pattern.format(word)}")) == []


@pytest.mark.parametrize("text", [
    "Thịt gà 60%, muối", "Đường, nước mắm cá cơm", "Mắm tôm, ớt", "Muối, dầu hào", "Đường, gelatin (từ da heo)", "Mỡ heo, hành phi",
    "Nước hầm xương, muối", "Bột tôm", "Cá ngừ ngâm dầu thực vật", "Thịt heo và nấm", "Trứng cá muối", "Nấm, thịt bò", "Nước tương không gluten, cá cơm",
    "Đậu nành, chả cá", "Gia vị (bột thịt gà)", "Cá cơm, bột rau củ chay", "Chicken powder, salt", "Beef, vegan cheese"])
def test_real_ingredients_speak(text):
    assert serious(values(ingredients_text=text))


@pytest.mark.parametrize("text", [
    "chả cá chay", "nấm đùi gà", "ruốc nấm", "nước mắm chay", "dầu hào chay", "không chứa thịt", "hương bò (thực vật)",
    "Nấm bào ngư, nấm sò, nấm mỡ", "Rau diếp cá, rau chân vịt, rau càng cua", "Hoa mào gà", "Trứng gà, trứng vịt", "Sữa bò tươi", "Tép tỏi, ốc quế",
    "Không chứa thịt, cá và hải sản", "Không thịt, cá", "Không dùng gelatin, mỡ động vật", "Gelatin thực vật", "Thịt nấm, thịt quả xoài, thịt dừa",
    "Xúc xích đậu nành", "Đạm đậu nành thay thế thịt", "Hương vị thịt bò", "Dành cho người không ăn thịt", "Cà phê, cà chua", "Xương rồng, lá xương sông",
    "Chà bông (nấm, đậu nành)", "Oyster mushroom, coconut milk", "Hạt tiêu, đậu bắp", "Gà lát chay từ đậu nành", "Chả\ncá\nchay"])
def test_look_alikes_are_silent(text):
    assert serious(values(ingredients_text=text)) == []


def test_warnings_text():
    field = "warnings_text"
    assert serious(values(warnings_text="Chứa cá và tôm"), field)
    assert serious(values(warnings_text="Thông tin dị ứng: hải sản"), field)
    for silent in ("Không chứa thịt, cá", "Không dùng cho người dị ứng với hải sản", "Dùng kèm thịt nướng", "Để xa tầm tay trẻ em"):
        assert serious(values(warnings_text=silent), field) == [], silent
    (trace,) = [i for i in fc.run(values(warnings_text="Có thể chứa cá")) if i.field == field]
    assert trace.severity == "WARNING" and "“cá”" in trace.message


def test_label_photos_speak_under_the_photo():
    front = photo("FRONT", "AN LẠC\nCá ngừ xốt cà\n500 ml", pack_size=read("500 ml"))
    assert serious(replace(GOOD, photos=[front, GOOD.photos[1]]), "image:FRONT")
    back = photo(text="Thành phần: nước, nước mắm, muối", ingredients=read("nước, nước mắm, muối"))
    assert serious(replace(GOOD, photos=[GOOD.photos[0], back]), "image:INGREDIENTS")
    assert serious(GOOD, "image:FRONT") == []  # "Nước mắm chay" is its name


@pytest.mark.parametrize("text", [
    "AN LẠC\nCHẢ CÁ\nCHAY\n500 ml", "AN LẠC\nNước tương\nDùng để ướp thịt, cá\n500 ml", "Nước tương\nNhà sản xuất: Công ty Hải Sản Xanh\n500 ml",
    "Nước tương\nThay thế nước mắm\n500 ml"])
def test_label_text_that_is_not_about_the_contents(text):
    s = replace(GOOD, photos=[photo("FRONT", text, pack_size=read("500 ml")), GOOD.photos[1]])
    assert serious(s, "image:FRONT") == []


def test_a_doubtful_label_reading_accuses_nobody():
    blurred = photo("FRONT", "bò cá gà", pack_size=read("500 ml", 0.3))
    assert serious(replace(GOOD, photos=[blurred, GOOD.photos[1]]), "image:FRONT") == []


def test_it_never_blocks():
    assert {i.severity for i in fc.run(values(ingredients_text="Thịt bò, nước mắm, gelatin"))} == {"SERIOUS"}
