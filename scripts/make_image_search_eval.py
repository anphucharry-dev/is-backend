"""Build the image-search evaluation set in tests/fixtures/image_search_eval/ (FR-018, open issue #13).

Every query image imitates a buyer's webcam shot of a demo product: the FRONT label or the product
photo, placed on a cluttered desk, tilted by up to ±15°, seen in perspective, lit unevenly, blurred,
shrunk to 640x480 and saved as JPEG quality 40. Some shots show only part of the label.
Five "not on the marketplace" shots (an unknown label in the same design, a label in another design,
dish photos from the blog) must get no confident match.

Deterministic (fixed seed), safe to run again:

    .venv\\Scripts\\python scripts\\make_image_search_eval.py

expected.csv: file, product_id, key, kind (product_id empty = must not match).
product_id follows the demo loader's order (p01 = 1 ... p42 = 42).
"""

import csv
import json
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs" / "demo-data"
OUT = ROOT / "tests" / "fixtures" / "image_search_eval"
FRAME = (640, 480)
PRODUCTS = [f"p{n:02d}" for n in range(1, 31)]  # 30 buyable demo products
FONT_BOLD = "C:/Windows/Fonts/arialbd.ttf"
FONT = "C:/Windows/Fonts/arial.ttf"


def desk(rng: random.Random) -> Image.Image:
    """A cluttered table: wood-like stripes, noise and a few random objects (cups, papers, a phone)."""
    w, h = FRAME
    base = np.array([rng.randint(90, 170), rng.randint(70, 130), rng.randint(40, 100)], dtype=np.float32)
    y = np.linspace(0, 1, h)[:, None]
    x = np.linspace(0, 1, w)[None, :]
    stripes = 18 * np.sin(2 * math.pi * (x * rng.uniform(3, 9) + 0.3 * np.sin(y * rng.uniform(2, 6))))
    noise = np.random.default_rng(rng.randint(0, 10**6)).normal(0, 8, (h, w))
    arr = np.clip(base[None, None, :] + (stripes + noise)[:, :, None], 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, "RGB")
    d = ImageDraw.Draw(img)
    for _ in range(rng.randint(2, 5)):
        x0, y0 = rng.randint(-60, w - 40), rng.randint(-60, h - 40)
        x1, y1 = x0 + rng.randint(60, 220), y0 + rng.randint(40, 180)
        colour = tuple(rng.randint(30, 240) for _ in range(3))
        (d.ellipse if rng.random() < 0.4 else d.rectangle)((x0, y0, x1, y1), fill=colour)
    return img


def perspective_coeffs(src: list[tuple[float, float]], dst: list[tuple[float, float]]) -> list[float]:
    """Coefficients for Image.transform(PERSPECTIVE) mapping dst corners back to src corners."""
    rows = []
    for (x, y), (u, v) in zip(dst, src, strict=True):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    a = np.array(rows, dtype=np.float64)
    b = np.array([c for p in src for c in p], dtype=np.float64)
    return np.linalg.solve(a, b).tolist()


def place(item: Image.Image, rng: random.Random, fill: float) -> Image.Image:
    """Put item on a desk, scaled to ~fill of the frame height, tilted ±15° and in mild perspective."""
    frame = desk(rng)
    w, h = FRAME
    scale = fill * h / item.height
    iw, ih = int(item.width * scale), int(item.height * scale)
    item = item.convert("RGB").resize((iw, ih), Image.Resampling.LANCZOS)
    angle = math.radians(rng.uniform(-15, 15))
    cx, cy = w / 2 + rng.uniform(-60, 60), h / 2 + rng.uniform(-30, 30)
    corners = []
    for px, py in [(-iw / 2, -ih / 2), (iw / 2, -ih / 2), (iw / 2, ih / 2), (-iw / 2, ih / 2)]:
        px *= rng.uniform(0.92, 1.08)  # perspective: each corner moves a little
        py *= rng.uniform(0.92, 1.08)
        corners.append((cx + px * math.cos(angle) - py * math.sin(angle), cy + px * math.sin(angle) + py * math.cos(angle)))
    coeffs = perspective_coeffs([(0, 0), (iw, 0), (iw, ih), (0, ih)], corners)
    warped = item.transform(FRAME, Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC)
    mask = Image.new("L", (iw, ih), 255).transform(FRAME, Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BILINEAR)
    frame.paste(warped, (0, 0), mask)
    return frame


def webcam(img: Image.Image, rng: random.Random) -> Image.Image:
    """Uneven light, a bit of blur and sensor noise, colour cast."""
    w, h = img.size
    gx, gy = rng.uniform(-1, 1), rng.uniform(-1, 1)
    yy, xx = np.mgrid[0:h, 0:w]
    light = 1.0 + 0.35 * ((xx / w - 0.5) * gx + (yy / h - 0.5) * gy) * 2
    arr = np.asarray(img, dtype=np.float32) * light[:, :, None]
    arr *= np.array([rng.uniform(0.9, 1.1) for _ in range(3)], dtype=np.float32)
    arr += np.random.default_rng(rng.randint(0, 10**6)).normal(0, 6, arr.shape)
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    out = ImageEnhance.Brightness(out).enhance(rng.uniform(0.75, 1.15))
    return out.filter(ImageFilter.GaussianBlur(rng.uniform(0.8, 1.8)))


def crop_part(img: Image.Image, rng: random.Random) -> Image.Image:
    """Part of the label: the brand band and the name, often without the barcode."""
    w, h = img.size
    top = int(h * rng.uniform(0.0, 0.08))
    bottom = int(h * rng.uniform(0.45, 0.62))
    left, right = int(w * rng.uniform(0, 0.1)), int(w * rng.uniform(0.9, 1.0))
    return img.crop((left, top, right, bottom))


def crop_photo(img: Image.Image, rng: random.Random) -> Image.Image:
    w, h = img.size
    f = rng.uniform(0.7, 0.9)
    cw, ch = int(w * f), int(h * f)
    x0, y0 = rng.randint(0, w - cw), rng.randint(0, h - ch)
    return img.crop((x0, y0, x0 + cw, y0 + ch))


def fake_label(brand: str, name_lines: list[str], size: str, header: tuple[int, int, int], paper: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGB", (700, 900), paper)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 700, 150), fill=header)
    big, mid, small = ImageFont.truetype(FONT_BOLD, 50), ImageFont.truetype(FONT_BOLD, 44), ImageFont.truetype(FONT, 36)
    d.text((350, 75), brand, font=big, fill="white", anchor="mm")
    for i, line in enumerate(name_lines):
        d.text((350, 230 + 62 * i), line, font=mid, fill=(30, 41, 59), anchor="mm")
    d.text((350, 395), size, font=small, fill=(60, 70, 80), anchor="mm")
    rng = random.Random(brand)
    for x in range(190, 510, 6):  # bars that are not a valid code
        if rng.random() < 0.55:
            d.rectangle((x, 440, x + rng.choice([2, 3, 4]), 590), fill="black")
    d.rounded_rectangle((110, 640, 590, 718), radius=18, outline=header, width=4)
    d.text((350, 679), "THUẦN CHAY", font=ImageFont.truetype(FONT_BOLD, 32), fill=header, anchor="mm")
    return img


def save(img: Image.Image, name: str) -> str:
    img.convert("RGB").resize(FRAME, Image.Resampling.BILINEAR).save(OUT / name, "JPEG", quality=40)
    return name


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.jpg"):
        old.unlink()
    rng = random.Random(20261223)
    photos = {p["key"]: ROOT / p["file"] for p in json.loads((DEMO / "product_photos.json").read_text(encoding="utf-8"))}
    rows = []
    for key in PRODUCTS:
        pid = int(key[1:])
        label = Image.open(DEMO / "labels" / f"{key}_front.png")
        rows.append((save(webcam(place(label, rng, rng.uniform(0.75, 0.95)), rng), f"{key}_cam_label.jpg"), pid, key, "label"))
        rows.append((save(webcam(place(crop_part(label, rng), rng, rng.uniform(0.55, 0.8)), rng), f"{key}_crop_label.jpg"),
                     pid, key, "label_crop"))
        photo = photos.get(key)
        if photo is not None and photo.is_file():
            shot = webcam(place(crop_photo(Image.open(photo), rng), rng, rng.uniform(0.75, 0.95)), rng)
            rows.append((save(shot, f"{key}_cam_photo.jpg"), pid, key, "photo"))
    negatives = [
        ("neg1_unknown_label.jpg", fake_label("MINH KHANG", ["Bánh quy yến mạch", "hạt chia"], "250 g", (31, 122, 76), (250, 246, 238))),
        ("neg2_other_design.jpg", fake_label("OATLY BLUE", ["Oat drink", "barista edition"], "1 L", (30, 64, 175), (255, 255, 255))),
    ]
    for name, img in negatives:
        rows.append((save(webcam(place(img, rng, 0.85), rng), name), "", "", "negative"))
    for i, blog in enumerate(["pho-chay-nam.jpg", "goi-cuon-chay.jpg", "com-chien-rau-cu-chay.jpg"], start=3):
        img = Image.open(ROOT / "frontend" / "public" / "blogs" / blog)
        rows.append((save(webcam(place(crop_photo(img, rng), rng, 0.9), rng), f"neg{i}_dish_{blog}"), "", "", "negative"))
    with (OUT / "expected.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["file", "product_id", "key", "kind"])
        writer.writerows(rows)
    print(f"{len(rows)} images in {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
