"""The label pictures for the scan test and their expected values agree with their source."""

import json

import zxingcpp
from PIL import Image

from scripts import build_label_words, make_ocr_labels

DIR = make_ocr_labels.OUT
PRODUCTS = json.loads((DIR / "products.json").read_text(encoding="utf-8"))


def test_ten_new_products_in_at_least_five_designs_split_in_halves():
    catalog = json.loads((DIR.parent / "demo_catalog.json").read_text(encoding="utf-8"))["products"]
    assert len(PRODUCTS) == 10 and len({p["design"] for p in PRODUCTS}) >= 5
    assert not {p["product_name"] for p in PRODUCTS} & {p["product_name"] for p in catalog}
    assert not {p["barcode"] for p in PRODUCTS} & {p["barcode"] for p in catalog}
    assert sorted(p["split"] for p in PRODUCTS) == ["test"] * 5 + ["tune"] * 5


def test_every_label_has_its_pictures_a_scannable_code_and_the_expected_values():
    answers = json.loads((DIR / "expected.json").read_text(encoding="utf-8"))
    for p in PRODUCTS:
        assert answers[p["key"]]["fields"] == make_ocr_labels.expected(p)
        for name in ("ingredients.png", "combined_tilted.jpg", "combined_blurred.jpg", "combined_dim.jpg"):
            assert (DIR / f"{p['key']}_{name}").is_file()
        for name in ("front", "combined"):
            with Image.open(DIR / f"{p['key']}_{name}.png") as im:
                assert [b.text for b in zxingcpp.read_barcodes(im.convert("RGB"))] == [p["barcode"]]
        assert p["barcode"].startswith("2")


def test_the_label_vocabulary_is_up_to_date():
    assert json.loads(build_label_words.TARGET.read_text(encoding="utf-8")) == build_label_words.build()
