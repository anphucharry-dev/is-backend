"""Make the round menu pictures of "DANH MỤC SẢN PHẨM": python -m scripts.build_category_thumbs

Reads the product keys from frontend/src/constants/categoryThumbnails.ts (the only place to edit them), takes each product's
existing photo in frontend/public/img/products/, crops a centred square (80 % of the short side, so the subject reads at
44 px) and writes a 96x96 WebP under 15 KB to frontend/public/img/categories/. Pictures no longer named are removed.
Safe to run again. Downloads and generates nothing."""

import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "frontend" / "src" / "constants" / "categoryThumbnails.ts"
PHOTOS = ROOT / "frontend" / "public" / "img" / "products"
OUT = ROOT / "frontend" / "public" / "img" / "categories"
SIZE, ZOOM, LIMIT = 96, 0.8, 15 * 1024


def keys() -> list[str]:
    found = re.findall(r"^\s*'?[\w-]+'?\s*:\s*'(p\d{2})'", CONFIG.read_text(encoding="utf-8"), re.M)
    return sorted(set(found))


def thumb(key: str) -> Path:
    with Image.open(PHOTOS / f"{key}.jpg") as src:
        img = src.convert("RGB")
    side = int(min(img.size) * ZOOM)
    left, top = (img.width - side) // 2, (img.height - side) // 2
    img = img.crop((left, top, left + side, top + side)).resize((SIZE, SIZE), Image.LANCZOS)
    out = OUT / f"{key}.webp"
    for quality in (82, 74, 66, 58):
        img.save(out, "WEBP", quality=quality, method=6)
        if out.stat().st_size < LIMIT:
            return out
    sys.exit(f"{out.name} is still over 15 KB")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = keys()
    for old in OUT.glob("*.webp"):
        if old.stem not in wanted:
            old.unlink()
    for key in wanted:
        out = thumb(key)
        print(f"{out.relative_to(ROOT).as_posix()}  {out.stat().st_size} bytes")


if __name__ == "__main__":
    main()
