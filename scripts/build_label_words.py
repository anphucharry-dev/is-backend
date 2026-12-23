"""Vocabulary of Vietnamese food labels, used to repair accents after OCR (app/modules/sellers/label_scan.py).

    .venv\\Scripts\\python -m scripts.build_label_words

Words and word pairs of the 42 catalogue labels (docs/demo-data/demo_catalog.json) and the 8 recipe posts
(blog_posts.json) with how often each occurs. The scan test labels (docs/demo-data/ocr-labels) are deliberately not used."""

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "app" / "modules" / "sellers" / "label_words.json"
FIELDS = ("product_name", "ingredients_text", "warnings_text", "storage_instructions")


def _strings(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for k, v in value.items() if "url" not in k for t in _strings(v)]
    return [t for v in value for t in _strings(v)] if isinstance(value, list) else []


def build() -> dict[str, dict[str, int]]:
    words, pairs = Counter(), Counter()
    data = ROOT / "docs" / "demo-data"
    products = json.loads((data / "demo_catalog.json").read_text(encoding="utf-8"))["products"]
    posts = json.loads((data / "blog_posts.json").read_text(encoding="utf-8"))
    texts = [p.get(f) or "" for p in products for f in FIELDS] + [t for post in posts for k, v in post.items() if "url" not in k and k != "slug"
                                                                 for t in _strings(v)]
    for text in texts:
        for clause in re.split(r"[^\w\s]|\n", unicodedata.normalize("NFC", text).lower()):
            tokens = re.findall(r"[^\W\d_]+", clause)
            words.update(tokens)
            pairs.update(f"{a} {b}" for a, b in zip(tokens, tokens[1:], strict=False))
    return {"words": dict(sorted(words.items())), "pairs": dict(sorted(pairs.items()))}


if __name__ == "__main__":
    data = build()
    TARGET.write_text(json.dumps(data, ensure_ascii=False, indent=0) + "\n", encoding="utf-8", newline="\n")
    print(len(data["words"]), "words,", len(data["pairs"]), "pairs")
