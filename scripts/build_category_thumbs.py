"""Make the round menu pictures of "DANH MỤC SẢN PHẨM": python -m scripts.build_category_thumbs [GROUP_DIR]

Reads the entries from frontend/src/constants/categoryThumbnails.ts (the only place to edit them). A 'demo-product' entry
uses the product's existing photo in frontend/public/img/products/<file>.jpg; a 'group-supplied' entry uses
GROUP_DIR/<file>.png (default: ../branding-assets next to the repo; the originals stay out of the repo, and when the folder
is missing the committed picture is kept). Each is cropped to a centred square (80 % of the short side, so the subject
reads at 44 px, which also leaves out the corners) and written as a 96x96 WebP under 15 KB to
frontend/public/img/categories/. Pictures no longer named are removed. Safe to run again. Downloads and generates nothing."""

import re
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "frontend" / "src" / "constants" / "categoryThumbnails.ts"
PHOTOS = ROOT / "frontend" / "public" / "img" / "products"
OUT = ROOT / "frontend" / "public" / "img" / "categories"
SIZE, ZOOM, LIMIT = 96, 0.8, 15 * 1024


def entries() -> dict[str, str]:
    """file -> source, from lines like  ovo: { file: 'cat-ovo', source: 'group-supplied' },"""
    found = re.findall(r"file:\s*'([\w-]+)',\s*source:\s*'(demo-product|group-supplied)'", CONFIG.read_text(encoding="utf-8"))
    return dict(found)


def thumb(key: str, src_path: Path) -> Path:
    with Image.open(src_path) as src:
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
    group_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "branding-assets"
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = entries()
    for old in OUT.glob("*.webp"):
        if old.stem not in wanted:
            old.unlink()
    for key, source in sorted(wanted.items()):
        src = PHOTOS / f"{key}.jpg" if source == "demo-product" else group_dir / f"{key}.png"
        if not src.exists():
            if source == "group-supplied" and (OUT / f"{key}.webp").exists():
                print(f"{key}: no original in {group_dir}, kept the committed picture")
                continue
            sys.exit(f"missing source picture {src}")
        out = thumb(key, src)
        print(f"{out.relative_to(ROOT).as_posix()}  {out.stat().st_size} bytes  ({source})")


if __name__ == "__main__":
    main()
