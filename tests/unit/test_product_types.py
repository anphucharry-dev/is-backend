"""FR-018 similar products: product types from names, and the CLIP text encoder (open issue #13)."""

import csv
from pathlib import Path

import numpy as np
import pytest

from app.integrations import clip_text
from app.modules.imagesearch.product_types import BY_KEY, TYPES, type_of

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(("name", "key"), [
    ("Nước tương đậu nành lên men tự nhiên", "soy_sauce"),  # not bean paste
    ("Nước tương nấm", "soy_sauce"),  # not mushrooms
    ("Tương hột", "bean_paste"),
    ("Tương ớt không ngũ vị tân", "chili_sauce"),
    ("Bột nêm nấm hương", "seasoning"),  # not mushrooms
    ("Hạt điều rang muối", "nuts_seeds"),  # not seasoning
    ("Chao đậu hũ", "tofu"),  # not porridge
    ("Cháo ăn liền rau củ", "porridge"),
    ("Mì căn xào chay đóng hộp", "seitan"),  # not noodles
    ("Mì ăn liền chay vị nấm", "noodles"),
    ("Bánh quy bơ sữa", "cookies"),  # not milk
    ("Sữa đậu nành nguyên chất", "plant_milk"),
    ("Chuối sấy giòn", "dried_fruit"),
    ("ĐẬU HŨ KY KHÔ", "tofu"),
    ("Xe đạp", None),
])
def test_the_type_comes_from_the_product_name(name, key):
    assert type_of(name) == key


def test_every_type_has_english_descriptions_and_the_eval_labels_use_known_types():
    assert len({t.key for t in TYPES}) == len(TYPES) and all(2 <= len(t.prompts) <= 3 for t in TYPES)
    with (ROOT / "tests" / "fixtures" / "image_search_external" / "photos.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len({r["pexels_id"] for r in rows}) >= 40
    assert {k for r in rows for k in r["relevant_types"].split("|") if k} <= set(BY_KEY)
    assert sum(not r["relevant_types"] for r in rows) == 10 and {r["split"] for r in rows} == {"tune", "test"}


def test_the_eval_photos_are_not_catalogue_photos():
    import json

    catalogue = {p.get("pexels_id") for p in json.loads((ROOT / "docs" / "demo-data" / "product_photos.json").read_text("utf-8"))}
    with (ROOT / "tests" / "fixtures" / "image_search_external" / "photos.csv").open(encoding="utf-8") as f:
        assert not {int(r["pexels_id"]) for r in csv.DictReader(f)} & catalogue


def test_the_numpy_text_encoder_reproduces_the_reference_vector_of_the_original_model():
    if not clip_text.files_present():
        pytest.skip("text model not downloaded (python -m app.cli download-image-model)")
    d = Path(clip_text._dir())
    encoder = clip_text.ClipTextEncoder(d / clip_text.TEXT_MODEL_FILE, d / clip_text.VOCAB_FILE, d / clip_text.MERGES_FILE)
    assert encoder.tokenizer.encode(clip_text.REFERENCE_TEXT) == [49406, 320, 1125, 539, 15010, 5520, 49407]
    clip_text.check_reference(encoder)  # recorded with PyTorch/transformers at the pinned revision
    v = encoder.embed("a bottle of soy sauce")
    assert v.shape == (512,) and abs(float(np.linalg.norm(v)) - 1) < 1e-5
