"""Download the external image-search evaluation photos (FR-018 "similar products", open issue #13).

tests/fixtures/image_search_external/photos.csv lists Pexels photo ids (Pexels licence: free to use, no attribution
required), none of them a catalogue photo or from the same shoot as one (docs/demo-data/product_photos.json).
The photos themselves stay out of git: they are saved in var/eval/image_search_external/ (git-ignored), 640 px wide.

    .venv\\Scripts\\python scripts\\fetch_image_search_external.py

relevant_types: product types (app/modules/imagesearch/product_types.py) that count as relevant, "|"-separated;
empty = unrelated photo (car, dog, ...), for which the search should return nothing. split: tune (pick the floor)
or test (report).
"""

import csv
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIST = ROOT / "tests" / "fixtures" / "image_search_external" / "photos.csv"
OUT = ROOT / "var" / "eval" / "image_search_external"
URL = "https://images.pexels.com/photos/{id}/pexels-photo-{id}.jpeg?auto=compress&cs=tinysrgb&w=640"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(LIST.open(encoding="utf-8")))
    fetched = 0
    for row in rows:
        target = OUT / row["file"]
        if target.is_file():
            continue
        req = urllib.request.Request(URL.format(id=row["pexels_id"]), headers={"User-Agent": "is-backend-image-search-eval"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        if not data.startswith(b"\xff\xd8"):
            print(f"{row['pexels_id']}: not a JPEG, skipped", file=sys.stderr)
            continue
        target.write_bytes(data)
        fetched += 1
    print(f"{fetched} downloaded, {len(rows)} listed, in {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
