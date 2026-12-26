"""Export the group's branding images to web size: python -m scripts.build_branding [SOURCE_DIR]

SOURCE_DIR holds the originals the group supplied (default: ../branding-assets next to the repo). The originals stay out
of the repo; only the files written here are committed:

- logo: frontend/public/img/brand/logo.webp (88x88, shown at 44 px), favicon-32.png, apple-touch-icon.png (180x180).
  The logo is cropped to its own area, which also leaves out the small sparkle in the bottom-right corner.
- trust icons: frontend/public/img/brand/icon-shield.png, icon-search-check.png (64x64, shown at 32 px), the plain white
  background around the drawing made transparent. "Minh bạch nguyên liệu" is an inline SVG in Home.tsx instead, because the
  supplied file carries a stock-site watermark.
- payment QR: frontend/public/img/pay/payment-qr.png, the white "scan to pay" card cut from the phone screenshot and
  doubled with nearest-neighbour (no smoothing, lossless PNG). The export is decoded again and must give exactly the same
  text as the original, also at its on-screen size; the text itself is never printed.

Category menu pictures are made by scripts/build_category_thumbs.py."""

import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "frontend" / "public" / "img"
BRAND, PAY = PUBLIC / "brand", PUBLIC / "pay"

LOGO_FILE = "logo-chay-collective-v2.png"  # yellow line art on dark green
LOGO_BOX = (242, 244, 782, 784)  # square around the wreath and the name; the sparkle starts at x, y = 880
QR_CARD = (120, 243, 376, 593)  # the white card, trimmed at the sides: bank logo, QR, VietQR / Napas


def save(img: Image.Image, path: Path, **options) -> None:
    img.save(path, **options)
    print(f"{path.relative_to(ROOT).as_posix()}  {img.width}x{img.height}  {path.stat().st_size} bytes")


def logo(src: Path) -> None:
    with Image.open(src / LOGO_FILE) as im:
        crop = im.convert("RGB").crop(LOGO_BOX)
    save(crop.resize((88, 88), Image.LANCZOS), BRAND / "logo.webp", quality=90, method=6)
    save(crop.resize((32, 32), Image.LANCZOS), BRAND / "favicon-32.png", optimize=True)
    save(crop.resize((180, 180), Image.LANCZOS), BRAND / "apple-touch-icon.png", optimize=True)


def transparent_icon(path: Path, out: Path, size: int = 64, tolerance: int = 40) -> None:
    """Flood the white background from the corners (white inside the drawing stays), trim, pad to a square, shrink."""
    with Image.open(path) as im:
        rgb = im.convert("RGB")
    mask = rgb.copy()
    for corner in ((0, 0), (rgb.width - 1, 0), (0, rgb.height - 1), (rgb.width - 1, rgb.height - 1)):
        ImageDraw.floodfill(mask, corner, (255, 0, 255), thresh=tolerance)
    alpha = Image.new("L", rgb.size, 255)
    m, a = mask.load(), alpha.load()
    for y in range(rgb.height):
        for x in range(rgb.width):
            if m[x, y] == (255, 0, 255):
                a[x, y] = 0
    rgba = rgb.copy()
    rgba.putalpha(alpha)
    box = alpha.getbbox()
    rgba = rgba.crop(box)
    side = int(max(rgba.size) * 1.06)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(rgba, ((side - rgba.width) // 2, (side - rgba.height) // 2))
    small = square.convert("RGBa").resize((size, size), Image.LANCZOS).convert("RGBA")  # premultiplied: no white halo
    save(small, out, optimize=True)


def qr_text(img: Image.Image) -> str | None:
    import zxingcpp

    found = zxingcpp.read_barcodes(img.convert("RGB"))
    return found[0].text if found else None


def payment_qr(src: Path) -> None:
    with Image.open(src / "payment-qr.png") as im:
        original = im.convert("RGB")
    card = original.crop(QR_CARD)
    big = card.resize((card.width * 2, card.height * 2), Image.NEAREST)
    out = PAY / "payment-qr.png"
    save(big, out, optimize=True)
    try:
        expected = qr_text(original)
    except ImportError:
        print("QR check skipped: zxing-cpp is not installed in this Python")
        return
    with Image.open(out) as again:
        exported = again.convert("RGB")
    on_screen = exported.resize((card.width, card.height), Image.LANCZOS)  # what a 1x screen shows
    checks = {"original decodes": expected is not None, "export decodes the same": qr_text(exported) == expected,
              "on-screen size decodes the same": qr_text(on_screen) == expected}
    for name, ok in checks.items():
        print(f"QR {name}: {'yes' if ok else 'NO'}")
    if not all(checks.values()):
        sys.exit("the exported QR does not scan like the original")


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "branding-assets"
    if not src.is_dir():
        sys.exit(f"no source folder {src}")
    BRAND.mkdir(parents=True, exist_ok=True)
    PAY.mkdir(parents=True, exist_ok=True)
    logo(src)
    transparent_icon(src / "icon-shield.png", BRAND / "icon-shield.png")
    transparent_icon(src / "icon-search-check.png", BRAND / "icon-search-check.png")
    payment_qr(src)


if __name__ == "__main__":
    main()
