"""Product types for "similar products" image search (FR-018, open issue #13).

A product's type is found from its name (first matching rule wins, accents ignored), so no column is needed. Each
type has 2-3 English descriptions; the CLIP text encoder turns them into "text prototypes" that a photo is compared
with (app/integrations/image_embedding.py). A product whose name matches no rule has no type and is found by its
photo only.
"""

import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class ProductType:
    key: str
    keywords: tuple[str, ...]  # Vietnamese, folded (no accents, lower case), matched inside the product name
    prompts: tuple[str, ...]  # English, for the CLIP text encoder


# Order matters: "bánh quy bơ sữa" is a cookie, not milk; "bột nêm nấm hương" a seasoning, not mushrooms;
# "nước tương đậu nành" soy sauce, not bean paste; "nước tương nấm" soy sauce, not mushrooms; "chao đậu hũ" tofu,
# not porridge.
TYPES: tuple[ProductType, ...] = (
    ProductType("candy", ("keo",), ("a photo of candy", "a photo of peanut brittle or ginger candy")),
    ProductType("cookies", ("banh quy",), ("a photo of cookies", "a photo of biscuits on a plate")),
    ProductType("crackers", ("banh trang", "banh gao"), ("a photo of rice crackers", "a photo of crispy rice cakes")),
    ProductType("pastry", ("banh pia", "banh trung thu"), ("a photo of mooncakes", "a photo of chinese pastry")),
    ProductType("coffee", ("ca phe",), ("a photo of instant coffee", "a cup of coffee")),
    ProductType("curry", ("ca ri",), ("a photo of curry", "a bowl of coconut curry")),
    ProductType("coconut_water", ("nuoc dua",), ("a photo of coconut water", "a photo of fresh green coconuts")),
    ProductType("plant_milk", ("sua dau nanh", "sua hanh nhan", "sua hat", "sua gao"),
                ("a glass of soy milk", "a glass of almond milk", "a bottle of plant milk")),
    ProductType("tea", ("tra ",), ("a cup of herbal tea", "a photo of dried tea flowers")),
    ProductType("cereal", ("ngu coc", "yen mach"), ("a photo of cereal powder", "a bowl of oatmeal")),
    ProductType("seasoning", ("bot nem", "hat nem", "muoi tieu", "muoi ot"),
                ("a photo of seasoning powder", "a photo of salt and pepper", "a photo of spices in small bowls")),
    ProductType("seitan", ("mi can",), ("a photo of seitan", "a dish of fried wheat gluten")),
    ProductType("chili_sauce", ("tuong ot",), ("a photo of chili sauce", "a jar of red chili paste")),
    ProductType("soy_sauce", ("nuoc tuong", "xi dau"), ("a photo of soy sauce", "a bottle of soy sauce")),
    ProductType("bean_paste", ("tuong hot", "tuong dau"), ("a photo of fermented soybean paste", "a bowl of bean paste")),
    ProductType("fish_sauce", ("nuoc mam",), ("a bowl of fish sauce", "a dipping sauce with chili and lime")),
    ProductType("cooking_oil", ("dau me", "dau an", "dau dau", "dau oliu"),
                ("a bottle of sesame oil", "a bottle of cooking oil")),
    ProductType("tofu", ("dau hu", "tau hu", "chao dau"), ("a photo of tofu", "a dish of tofu cubes")),
    ProductType("porridge", ("chao an lien", "chao "), ("a bowl of rice porridge", "a photo of congee")),
    ProductType("noodles", ("mi ", "bun ", "pho ", "mien ", "hu tieu"),
                ("a photo of noodles", "a photo of instant noodles", "a bowl of noodle soup")),
    ProductType("mushrooms", ("nam ", "moc nhi"), ("a photo of mushrooms", "a photo of dried shiitake mushrooms")),
    ProductType("seaweed", ("rong bien",), ("a photo of nori seaweed", "a photo of dried seaweed sheets")),
    ProductType("nuts_seeds", ("hat ", "me ", "dau phong"), ("a photo of nuts", "a photo of cashews", "a photo of sesame seeds")),
    ProductType("dried_fruit", ("say",), ("a photo of banana chips", "a photo of dried fruit")),
)
BY_KEY = {t.key: t for t in TYPES}


def fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def type_of(product_name: str) -> str | None:
    """The type key of a product name, or None."""
    name = fold(product_name) + " "
    for t in TYPES:
        if any(k in name for k in t.keywords):
            return t.key
    return None
