"""Labels for the product-scan test (docs/demo-data/ocr-labels): 10 simulated products that are not in the catalogue.

    .venv\\Scripts\\python -m scripts.make_ocr_labels

From products.json: <key>_front.png, <key>_ingredients.png, <key>_combined.png (8 designs that differ in fonts, colours,
layout, capitals and where each fact stands), three spoiled copies of the combined label (tilted, blurred, dim) and
expected.json, the right value of every form field. Fixed seed: running it again gives the same pictures."""

import json
import random
from pathlib import Path

import numpy as np
import zxingcpp
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parents[1] / "docs" / "demo-data" / "ocr-labels"
SEED = 20261225
MARK = "DỮ LIỆU MÔ PHỎNG"
W, H = 900, 1200
CLAIM = {"VEGAN": "THUẦN CHAY", "VEGETARIAN": "CHAY"}
FIELDS = ["product_name", "brand", "manufacturer", "origin", "pack_size", "barcode", "diet_type", "ingredients_text", "warnings_text",
          "storage_instructions"]

# font family (regular, bold), paper, ink, accent, layout and wording of each design
DESIGNS = {
    "A": dict(font=("arial", "arialbd"), paper="#fffdf5", ink="#1c2321", accent="#1b7f3b", layout="band", caps_name=False, caps_body=False,
              words=dict(ing="Thành phần", warn="Cảnh báo", store="Bảo quản", man="Nhà sản xuất", origin="Xuất xứ", pack="Khối lượng tịnh")),
    "B": dict(font=("times", "timesbd"), paper="#fbeedd", ink="#3a1d0c", accent="#8c2f0d", layout="frame", caps_name=True, caps_body=False,
              words=dict(ing="THÀNH PHẦN", warn="Lưu ý", store="Hướng dẫn bảo quản", man="Sản xuất bởi", origin="Xuất xứ", pack="KLT")),
    "C": dict(font=("verdana", "verdanab"), paper="#ffffff", ink="#222222", accent="#c2185b", layout="left", caps_name=False, caps_body=False,
              words=dict(ing="Thành phần", warn="Thông tin dị ứng", store="Bảo quản", man="Nhà SX", origin="Xuất xứ", pack="Quy cách")),
    "D": dict(font=("tahoma", "tahomabd"), paper="#e7f3fb", ink="#0d2b45", accent="#0b5fa5", layout="center", caps_name=True, caps_body=True,
              words=dict(ing="Thành phần", warn="Cảnh báo", store="Bảo quản", man="Nhà sản xuất", origin="Xuất xứ", pack="Thể tích thực")),
    "E": dict(font=("consola", "consolab"), paper="#f4f0e6", ink="#2d2a24", accent="#6b4f1d", layout="table", caps_name=False, caps_body=False,
              words=dict(ing="Thành phần", warn="Cảnh báo", store="Bảo quản", man="Nhà sản xuất", origin="Xuất xứ", pack="Khối lượng")),
    "F": dict(font=("calibri", "calibrib"), paper="#fff7e0", ink="#33240a", accent="#d35400", layout="frame", caps_name=False, caps_body=False,
              words=dict(ing="Thành phần cấu tạo", warn="Cảnh báo dị ứng", store="Cách bảo quản", man="Sản xuất tại", origin="Nước sản xuất",
                         pack="Khối lượng tịnh")),
    "G": dict(font=("segoeui", "segoeuib"), paper="#fdeff2", ink="#40121d", accent="#a01c3f", layout="center", caps_name=True, caps_body=False,
              words=dict(ing="Thành phần", warn="Dị ứng", store="Điều kiện bảo quản", man="NSX", origin="Xuất xứ", pack="Trọng lượng tịnh")),
    "H": dict(font=("cambria", "cambriab"), paper="#eef6ea", ink="#18301a", accent="#2e6b2f", layout="band", caps_name=False, caps_body=False,
              words=dict(ing="Thành phần", warn="Cảnh báo", store="HDBQ", man="Đơn vị sản xuất", origin="Xuất xứ", pack="Quy cách")),
}


class Sheet:
    def __init__(self, design: dict, width: int = W, height: int = H):
        self.d, self.w = design, width
        self.im = Image.new("RGB", (width, height), design["paper"])
        self.draw = ImageDraw.Draw(self.im)

    def font(self, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
        name = self.d["font"][bold]
        for ext in (".ttf", ".ttc"):
            try:
                font = ImageFont.truetype(name + ext, size)
            except OSError:
                continue
            empty = bytes(font.getmask("\uffff"))  # a glyph no font has: the empty box
            assert all(bytes(font.getmask(c)) != empty for c in "ạảứữộềỹđ"), f"{name}: thiếu chữ tiếng Việt"
            return font
        raise SystemExit(f"Thiếu phông {name} (chạy trên Windows).")

    def lines(self, text: str, font, width: int) -> list[str]:
        out, line = [], ""
        for word in text.split():
            trial = f"{line} {word}".strip()
            if line and font.getlength(trial) > width:
                out.append(line)
                line = word
            else:
                line = trial
        return [*out, line]

    def text(self, x: int, y: int, text: str, size: int, bold=False, fill=None, width=None, anchor="la") -> int:
        font = self.font(size, bold)
        for line in self.lines(text, font, width or self.w - 2 * x):
            self.draw.text((self.w // 2 if anchor == "ma" else x, y), line, font=font, fill=fill or self.d["ink"], anchor=anchor)
            y += round(size * 1.36)
        return y

    def fact(self, x: int, y: int, label: str, value: str, size: int, width: int) -> int:
        """"Label: value" that wraps under the label, label in bold."""
        bold, normal = self.font(size, True), self.font(size)
        if self.d["caps_body"]:
            value = value.upper()
        self.draw.text((x, y), label + ":", font=bold, fill=self.d["accent"])
        cursor = x + bold.getlength(label + ": ")
        for word in value.split():
            if cursor + normal.getlength(word) > x + width:
                cursor, y = x, y + round(size * 1.36)
            self.draw.text((cursor, y), word, font=normal, fill=self.d["ink"])
            cursor += normal.getlength(word + " ")
        return y + round(size * 1.36) + 10

    def barcode(self, code: str, x: int, y: int) -> int:
        made = zxingcpp.create_barcode(code, zxingcpp.BarcodeFormat.EAN13)
        bars = Image.fromarray(zxingcpp.write_barcode_to_image(made, scale=3, add_hrt=True, add_quiet_zones=True)).convert("RGB")
        self.im.paste(bars, (x if x >= 0 else (self.w - bars.width) // 2, y))
        return y + bars.height + 12


def draw_front(s: Sheet, p: dict, top: int, height: int) -> None:
    d, layout = s.d, s.d["layout"]
    name = p["product_name"].upper() if d["caps_name"] else p["product_name"]
    pack = f"{d['words']['pack']}: {p['pack_size']}"
    brand = p["brand"].upper()
    if layout == "band":
        s.draw.rectangle((0, top, s.w, top + 130), fill=d["accent"])
        s.draw.text((s.w // 2, top + 65), brand, font=s.font(54, True), fill="white", anchor="mm")
        y = s.text(60, top + 185, name, 68, True, anchor="ma")
        y = s.text(60, y + 30, CLAIM[p["diet_type"]], 40, True, d["accent"], anchor="ma")
        y = s.text(60, y + 16, pack, 34, anchor="ma")
    elif layout == "frame":
        s.draw.rectangle((24, top + 24, s.w - 24, top + height - 20), outline=d["accent"], width=6)
        y = s.text(70, top + 65, brand, 44, True, d["accent"], anchor="ma")
        s.draw.line((s.w // 2 - 120, y + 8, s.w // 2 + 120, y + 8), fill=d["accent"], width=3)
        y = s.text(80, y + 45, name, 74, True, anchor="ma")
        y = s.text(70, y + 24, CLAIM[p["diet_type"]], 38, True, d["accent"], anchor="ma")
        y = s.text(70, y + 14, pack, 34, anchor="ma")
    elif layout == "left":
        s.draw.rectangle((0, top, 26, top + height), fill=d["accent"])
        y = s.text(70, top + 50, f"Thương hiệu: {p['brand']}", 32, False)
        y = s.text(70, y + 30, name, 62, True, d["accent"])
        y = s.text(70, y + 26, f"Sản phẩm {CLAIM[p['diet_type']].lower()}", 36, True)
        y = s.text(70, y + 14, pack, 34)
    elif layout == "center":
        y = s.text(60, top + 60, name, 64, True, d["accent"], anchor="ma")
        y = s.text(60, y + 22, f"Nhãn hiệu {p['brand']}", 34, anchor="ma")
        width = s.font(38, True).getlength(CLAIM[p["diet_type"]]) + 60
        s.draw.rounded_rectangle((s.w / 2 - width / 2, y + 24, s.w / 2 + width / 2, y + 92), 34, fill=d["accent"])
        s.draw.text((s.w // 2, y + 58), CLAIM[p["diet_type"]], font=s.font(38, True), fill="white", anchor="mm")
        y = s.text(60, y + 116, pack, 34, anchor="ma")
    else:  # table
        y = s.text(60, top + 50, brand, 46, True, d["accent"], anchor="ma")
        y = s.text(60, y + 24, name, 70, True, anchor="ma") + 30
        for left, right in (("Loại", CLAIM[p["diet_type"]].capitalize()), (d["words"]["pack"], p["pack_size"])):
            s.draw.rectangle((110, y, s.w - 110, y + 62), outline=d["ink"], width=2)
            s.draw.text((130, y + 31), f"{left}: {right}", font=s.font(34), fill=d["ink"], anchor="lm")
            y += 62
    s.barcode(p["barcode"], 60 if layout == "left" else -1, y + 24)


def draw_back(s: Sheet, p: dict, top: int, size: int) -> int:
    w = s.d["words"]
    x, width, y = 60, s.w - 120, top
    facts = [(w["ing"], p["ingredients_text"]), (w["warn"], p["warnings_text"]), (w["store"], p["storage_instructions"]),
             (w["man"], p["manufacturer"]), (w["origin"], p["origin"])]
    if s.d["layout"] in ("frame", "table"):  # who made it first, the ingredients after
        facts = facts[3:] + facts[:3]
    for label, value in facts:
        if value:
            y = s.fact(x, y, label, value + ("." if value != p["origin"] and value != p["manufacturer"] else ""), size, width)
        if label == w["ing"] and p["free_from_text"]:
            text = p["free_from_text"] + "."
            y = s.text(x, y, text.upper() if s.d["caps_body"] else text, size, True, width=width) + 10
    return y


def mark(s: Sheet, y: int) -> None:
    s.draw.text((s.w // 2, y), MARK, font=s.font(26, True), fill="#8a8a8a", anchor="mm")


def make(p: dict) -> dict[str, Image.Image]:
    design = DESIGNS[p["design"]]
    front, back, both = Sheet(design), Sheet(design), Sheet(design, 1000, 1700)
    draw_front(front, p, 0, 1100)
    mark(front, H - 40)
    draw_back(back, p, 90, 34)
    mark(back, H - 40)
    draw_front(both, p, 0, 960)
    draw_back(both, p, 990, 31)
    mark(both, 1670)
    return {"front": front.im, "ingredients": back.im, "combined": both.im}


def spoil(label: Image.Image, rng: random.Random) -> dict[str, Image.Image]:
    table = (118, 96, 74)
    angle = rng.choice([-1, 1]) * rng.uniform(5, 9)
    framed = Image.new("RGB", (label.width + 120, label.height + 120), table)
    framed.paste(label, (60, 60))
    tilted = framed.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=table)
    small = framed.resize((round(framed.width * 0.72), round(framed.height * 0.72)), Image.Resampling.LANCZOS)
    blurred = small.filter(ImageFilter.GaussianBlur(rng.uniform(1.0, 1.5)))
    dim = ImageEnhance.Contrast(ImageEnhance.Brightness(framed).enhance(rng.uniform(0.32, 0.42))).enhance(0.75)
    grain = np.random.default_rng(rng.getrandbits(32)).normal(0, 3, (dim.height, dim.width, 1))  # a dark sensor is noisy
    dim = Image.fromarray(np.clip(np.asarray(dim, dtype=np.float32) + grain, 0, 255).astype(np.uint8))
    return {"tilted": tilted, "blurred": blurred, "dim": dim}


def expected(p: dict) -> dict:
    return {**{f: p[f] for f in FIELDS}, "avoid_status": p["avoid_status"]}


def main() -> None:
    products = json.loads((OUT / "products.json").read_text(encoding="utf-8"))
    for i, p in enumerate(products):
        labels = make(p)
        for name, im in labels.items():
            path = OUT / f"{p['key']}_{name}.png"
            im.quantize(64, dither=Image.Dither.NONE).save(path, "PNG", optimize=True)
            if name != "ingredients":
                read = [b.text for b in zxingcpp.read_barcodes(Image.open(path).convert("RGB"))]
                assert read == [p["barcode"]], f"{path.name}: {read}"
        for name, im in spoil(labels["combined"], random.Random(SEED + i)).items():
            im.save(OUT / f"{p['key']}_combined_{name}.jpg", "JPEG", quality=80)
    answers = {p["key"]: {"split": p["split"], "design": p["design"], "fields": expected(p)} for p in products}
    (OUT / "expected.json").write_text(json.dumps(answers, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(products)} products, {len(list(OUT.glob('*_*.*')))} pictures")


if __name__ == "__main__":
    main()
