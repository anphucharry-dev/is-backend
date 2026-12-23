"""Every demo product has a photo whose source and licence are recorded and shown (page /nguon-anh)."""

import json
from pathlib import Path

from PIL import Image

from scripts import build_photo_credits as build

ROWS = json.loads(build.PHOTOS.read_text(encoding="utf-8"))


def test_every_catalogue_product_has_one_square_photo():
    catalog = json.loads((build.ROOT / "docs" / "demo-data" / "demo_catalog.json").read_text(encoding="utf-8"))
    assert [r["key"] for r in ROWS] == [p["key"] for p in catalog["products"]] and len(ROWS) == 42
    for r in ROWS:
        with Image.open(build.ROOT / r["file"]) as im:
            assert im.width == im.height >= 480, r["key"]


def test_the_generated_credits_are_up_to_date():
    rows = build.credits(ROWS)
    assert Path(build.MARKDOWN).read_text(encoding="utf-8") == build.markdown(rows)
    assert json.loads(build.PAGE_DATA.read_text(encoding="utf-8")) == rows


def test_the_attribution_licence_names_author_licence_and_changes():
    p39 = next(r for r in build.credits(ROWS) if r["key"] == "p39")
    assert p39["licence"] == "CC BY-SA 3.0" and "creativecommons.org/licenses/by-sa/3.0" in p39["licence_url"]
    assert "Serenity" in p39["author"] and "cropped" in p39["changes"] and "minh họa" in p39["note"]
    assert all(r["author"] for r in build.credits(ROWS) if r["licence"] != "Pexels")
