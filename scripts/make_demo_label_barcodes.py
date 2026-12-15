"""Stamp a real, scannable EAN-13 of the catalog barcode onto each front label in docs/demo-data/labels
(FR-018 image search by barcode). Safe to run again: the stamp area is repainted first.

    .venv\\Scripts\\python scripts\\make_demo_label_barcodes.py
"""

import json
from pathlib import Path

import zxingcpp
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1] / "docs" / "demo-data"
AREA = (60, 430, 640, 625)  # blank band between the pack size and the diet badge of the generated labels


def stamp(path: Path, ean13: str) -> None:
    label = Image.open(path).convert("RGB")
    paper = label.getpixel((5, 500))
    draw = ImageDraw.Draw(label)
    draw.rectangle(AREA, fill=paper)
    code = zxingcpp.create_barcode(ean13, zxingcpp.BarcodeFormat.EAN13)
    bars = Image.fromarray(zxingcpp.write_barcode_to_image(code, scale=3, add_hrt=True, add_quiet_zones=True)).convert("RGB")
    bars.thumbnail((AREA[2] - AREA[0], AREA[3] - AREA[1]))
    label.paste(bars, (AREA[0] + (AREA[2] - AREA[0] - bars.width) // 2, AREA[1] + (AREA[3] - AREA[1] - bars.height) // 2))
    label.save(path, "PNG", optimize=True)
    read = [b.text for b in zxingcpp.read_barcodes(Image.open(path))]
    assert read == [ean13], f"{path.name}: scanned {read}, expected {ean13}"


def main() -> None:
    catalog = json.loads((ROOT / "demo_catalog.json").read_text(encoding="utf-8"))
    for product in catalog["products"]:
        stamp(ROOT / "labels" / f"{product['key']}_front.png", product["barcode"])
    print(f"{len(catalog['products'])} front labels carry a scannable EAN-13")


if __name__ == "__main__":
    main()
