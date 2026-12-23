"""Fill the seller's product form from photos of a label (front, ingredients side, or both on one photo).

Each photo is levelled and cleaned like an image-search photo, its barcode is decoded, and Tesseract gives every word
with its box. Facts are found by their heading ("Thành phần:", "Bảo quản:", ...) and run on over the following lines
until the next heading; the product name is the largest text on the front. Values read from several photos are merged,
the most certain reading of each field wins.

Everything returned is a suggestion the seller must check. A field read with too little confidence is left out and
listed in `unread`; nothing is guessed. Avoid items: PRESENT only when the ingredient list names the item, MAY_CONTAIN
when a "có thể chứa" warning names it, ABSENT only when the label says so in words ("không chứa ..."); silence gives
UNKNOWN. Category and price are not on a label.
"""

import difflib
import functools
import io
import json
import re
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

import numpy as np
import zxingcpp
from PIL import Image, ImageDraw, ImageFilter

from app.integrations import ocr
from app.modules.imagesearch.service import barcodes, level, open_photo
from app.modules.products import label
from app.shared.storage import IncomingFile

FIELDS = ("product_name", "brand", "manufacturer", "origin", "pack_size", "barcode", "diet_type", "ingredients_text", "warnings_text",
          "storage_instructions")
MAX_LENGTH = {"product_name": 150, "brand": 100, "manufacturer": 150, "origin": 100, "pack_size": 50, "warnings_text": 500,
              "storage_instructions": 255}
MIN_CONFIDENCE = 65.0  # mean Tesseract word confidence of a value; below this the field is left empty
MIN_WORD = 25.0  # a word below this is noise (edge of the pack, a bar of the barcode)
NAME_TO_BODY = 1.45  # the product name is at least this much taller than the ordinary text of the photo


def fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


@dataclass
class Line:
    words: list[ocr.OcrWord]

    def __post_init__(self) -> None:
        self.words.sort(key=lambda w: w.left)
        self.text = unicodedata.normalize("NFC", " ".join(w.text for w in self.words))
        self.folded = fold(self.text)
        self.left = min(w.left for w in self.words)
        self.right = max(w.left + w.width for w in self.words)
        self.top = min(w.top for w in self.words)
        self.bottom = max(w.top + w.height for w in self.words)
        self.size = median(w.height for w in self.words)
        self.conf = sum(w.conf * len(w.text) for w in self.words) / sum(len(w.text) for w in self.words)


@dataclass
class Reading:
    value: str
    confidence: float


@dataclass
class Scan:
    fields: dict[str, Reading] = field(default_factory=dict)
    uncertain: set[str] = field(default_factory=set)  # seen but below the confidence limit
    free_from: str = ""  # "Không chứa ..." sentences
    engine: str = "none"


def lines_of(result: ocr.OcrResult) -> list[Line]:
    """Text lines from top to bottom, pieces standing on the same row joined unless a wide gap separates them.
    A line where no word is certain is noise and is dropped; a doubtful word inside a good line is kept, because losing
    it could change what a warning says."""
    grouped: dict[tuple[int, int, int], list[ocr.OcrWord]] = {}
    for w in result.words:
        if re.search(r"\w", w.text):
            grouped.setdefault(w.line, []).append(w)
    pieces = [Line(ws) for ws in grouped.values() if max(w.conf for w in ws) >= MIN_WORD * 2]
    rows: list[Line] = []
    for piece in sorted(pieces, key=lambda ln: (ln.top + ln.bottom) / 2):
        for row in rows[-3:]:
            middle = abs((row.top + row.bottom) - (piece.top + piece.bottom)) / 2
            gap = max(piece.left - row.right, row.left - piece.right)
            if middle <= 0.4 * min(row.size, piece.size) and 0 <= gap <= 2.5 * max(row.size, piece.size):
                row.words.extend(piece.words)
                row.__post_init__()
                break
        else:
            rows.append(piece)
    return rows


# --- the picture -------------------------------------------------------------------------------------------------------

SPARSE = 11  # Tesseract --psm: single words and short lines anywhere on the page
# (evenly lit?, long side in pixels, page mode): readings that fail in different ways, so they can vote
READINGS = ((False, 1600, None), (True, 1600, None), (True, 2200, None), (True, 1300, SPARSE))


def even_light(gray: Image.Image) -> Image.Image:
    """Dark text on an even white ground: the local background is divided out (shadow, dim light) and light text on a
    coloured band is turned dark."""
    pixels = np.asarray(gray, dtype=np.float32)
    small = gray.resize((max(1, gray.width // 8), max(1, gray.height // 8)), Image.Resampling.BOX)
    middle = small.filter(ImageFilter.MedianFilter(15)).filter(ImageFilter.GaussianBlur(2))  # text is thin: the median is the ground
    ground = np.asarray(middle.resize(gray.size, Image.Resampling.BILINEAR), dtype=np.float32)
    typical = float(np.median(ground))
    dark = ground < 0.62 * typical
    light_text = np.where(dark, 255 - (pixels - ground) / np.maximum(255 - ground, 40) * 255, pixels / np.maximum(ground, 8) * 255)
    return Image.fromarray(np.clip(light_text, 0, 255).astype(np.uint8))


def sharp_barcodes(image: Image.Image) -> list[str]:
    """Another try for a blurred code: sharpened at two sizes."""
    gray = image.convert("L")
    for scale in (1, 2):
        sized = gray if scale == 1 else gray.resize((gray.width * scale, gray.height * scale), Image.Resampling.LANCZOS)
        found = [c.text for c in zxingcpp.read_barcodes(sized.filter(ImageFilter.UnsharpMask(2 * scale, 200, 0)))]
        if found:
            return found
    return []


def clean(image: Image.Image) -> tuple[Image.Image, Image.Image]:
    """The levelled photo and an evenly lit copy, both with the barcode painted over (its bars read as letters)."""
    page = level(image)
    boxes = [c.position for c in zxingcpp.read_barcodes(page)]
    even = even_light(page)
    for b in boxes:
        xs, ys = zip(*((p.x, p.y) for p in (b.top_left, b.top_right, b.bottom_right, b.bottom_left)), strict=True)
        pad = (max(xs) - min(xs)) // 12
        for copy in (page, even):
            ImageDraw.Draw(copy).rectangle((min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + 2 * pad), fill=255)
    return page, even


def _sized(page: Image.Image, long_side: int) -> Image.Image:
    scale = long_side / max(page.size)
    return page.resize((round(page.width * scale), round(page.height * scale)), Image.Resampling.LANCZOS)


def _png(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, "PNG", compress_level=1)
    return buf.getvalue()


# --- headings ----------------------------------------------------------------------------------------------------------

_HEADINGS = {
    "ingredients_text": r"thanh phan(?: cau tao| nguyen lieu)?|nguyen lieu|ingredients?",
    "warnings_text": r"canh bao(?: di ung)?|thong tin di ung|di ung|luu y|chu y|allergens?|warnings?",
    "storage_instructions": r"(?:huong dan |cach |dieu kien )?bao quan|hdbq|storage",
    "manufacturer": r"(?:nha|don vi|co so) san xuat|nha sx|nsx|san xuat (?:boi|tai)|manufacture[rd](?: by)?",
    "origin": r"xuat xu(?: hang hoa)?|nuoc san xuat|noi san xuat|(?:country of )?origin|made in",
    "pack_size": r"(?:khoi|trong) luong(?: tinh)?|the tich(?: thuc)?|dung tich|quy cach(?: dong goi)?|klt|net (?:wt|weight|contents?)",
    "brand": r"thuong hieu|nhan hieu|brand",
    # headings of facts the form does not ask for: they only end the value before them
    "": r"hsd|han su dung|ngay san xuat|han dung|so lo|huong dan su dung|cach dung|hdsd|cong dung|dia chi|dien thoai|hotline|website|"
        r"so cong bo|so tcb|gia tri dinh duong|loai|phan phoi boi|nha phan phoi|nhap khau boi",
}
_ANY = "|".join(f"(?P<h{i}>{p})" for i, p in enumerate(_HEADINGS.values()))
_WITH_COLON = re.compile(rf"(?:^|(?<=[\s.|]))(?:{_ANY})\s*[:;]")
_AT_START = re.compile(rf"^\W*(?:{_ANY})(?!\w)")
_COLONLESS = {"brand", "pack_size", "origin"}  # "Nhãn hiệu Sơn Trà", "Khối lượng tịnh 200 g"
_ONE_LINE = _COLONLESS  # the others wrap over several lines
_FREE_FROM = re.compile(r"^\W*(?:khong (?:co |chua )|free from|no )")
_CLAIM = re.compile(r"thua+n chay|(?<!\w)vegan(?!\w)|100% thuc vat|(?<!\w)chay(?!\w)|vegetarian")
_MARK = re.compile(r"du lieu mo phong|khong phai san pham that")


def _headings_in(line: Line) -> list[tuple[int, int, str]]:
    """(start, end of the heading, field) in a line; a colon makes any heading, without one only a few at the start."""
    keys = list(_HEADINGS)

    def key_of(m: re.Match) -> str:
        return next(keys[i] for i in range(len(keys)) if m.group(f"h{i}"))
    found = [(m.start(), m.end(), key_of(m)) for m in _WITH_COLON.finditer(line.folded)]
    if not found and (m := _AT_START.match(line.folded)) and key_of(m) in _COLONLESS and len(line.words) <= 8:
        found = [(m.start(), m.end(), key_of(m))]
    return found


def _slice(line: Line, start: int, end: int | None) -> tuple[str, list[ocr.OcrWord]]:
    """Text and words of part of a line (folding keeps one character per character of NFC text)."""
    end = len(line.text) if end is None else end
    words, at = [], 0
    for w in line.words:
        size = len(unicodedata.normalize("NFC", w.text))
        if at < end and at + size > start:
            words.append(w)
        at += size + 1
    return line.text[start:end], words


def _facts(lines: list[Line]) -> tuple[dict[str, Reading], str]:
    values: dict[str, tuple[list[str], list[ocr.OcrWord]]] = {}
    free_from: list[str] = []
    current: str | None = None
    previous: Line | None = None
    in_free_from = False
    for line in lines:
        if _MARK.search(line.folded):
            current, in_free_from = None, False
            continue
        heads = _headings_in(line) if len(line.folded) == len(line.text) else []
        if previous is not None and line.top - previous.bottom > 1.6 * max(line.size, previous.size):
            current, in_free_from = None, False  # a wide gap ends a paragraph
        if not heads and _FREE_FROM.match(line.folded):
            in_free_from, current = True, None
        if current in _ONE_LINE:
            current = None
        before = heads[0][0] if heads else None
        text, words = _slice(line, 0, before)
        if in_free_from:
            free_from.append(text)
        elif current and text.strip(" .,;|"):
            values[current][0].append(text)
            values[current][1].extend(words)
        for i, (_, end, key) in enumerate(heads):
            in_free_from = False
            stop = heads[i + 1][0] if i + 1 < len(heads) else None
            text, words = _slice(line, end, stop)
            current = key if key and key not in values else None  # the first statement of a fact wins
            if current:
                values[current] = ([text], list(words))
        previous = line
    readings = {}
    for key, (texts, words) in values.items():
        value = re.sub(r"\s+", " ", " ".join(texts)).strip(" .,;:|-–")
        if value and words:
            readings[key] = Reading(value, sum(w.conf * len(w.text) for w in words) / sum(len(w.text) for w in words))
    return readings, " ".join(free_from)


# --- the front of the pack ---------------------------------------------------------------------------------------------

def _plain(line: Line) -> bool:
    """A line that can be a name or a brand: words, not a heading, a claim, a number or the simulation mark."""
    letters = sum(c.isalpha() for c in line.text)
    claim_only = _CLAIM.search(line.folded) and len(line.words) <= 4 and re.fullmatch(
        r"(?:\W|san pham|loai|thua+n|chay|vegan|vegetarian|trung|sua|100%|thuc vat)*", line.folded)
    return (letters >= 3 and letters >= 0.6 * len(line.text.replace(" ", "")) and line.conf >= 40 and not claim_only
            and not _headings_in(line) and not _MARK.search(line.folded) and not _FREE_FROM.match(line.folded))


def _name_and_brand(lines: list[Line]) -> tuple[Reading | None, Reading | None]:
    if len(lines) < 2:
        return None, None
    body = median(w.height for ln in lines for w in ln.words)
    plain = [ln for ln in lines if _plain(ln)]
    # Height of the capitals and tall letters: accents and tails make single boxes unreliable, so the median is used.
    big = [ln for ln in plain if ln.size >= NAME_TO_BODY * body or (len(lines) <= 6 and ln.size >= 1.2 * body)]
    if not big:
        return None, None
    lead = max(big, key=lambda ln: (ln.size, len(ln.text)))
    block = [lead]
    for ln in sorted(big, key=lambda ln: ln.top):  # a long name wraps: same size, right above or below
        if ln is lead:
            continue
        near = min(abs(ln.top - b.bottom) for b in block) <= 0.9 * lead.size or min(abs(b.top - ln.bottom) for b in block) <= 0.9 * lead.size
        overlap = min(ln.right, lead.right) - max(ln.left, lead.left)
        if near and 0.82 <= ln.size / lead.size <= 1.22 and overlap > 0:
            block.append(ln)
    block.sort(key=lambda ln: ln.top)
    letters = sum(len(ln.text) for ln in block)
    name = Reading(" ".join(ln.text for ln in block).strip(" .,;:|-–"), sum(ln.conf * len(ln.text) for ln in block) / letters)
    above = [ln for ln in plain if ln.bottom <= block[0].top + 2 and ln not in block and len(ln.words) <= 4 and ln.size >= 0.9 * body]
    brand = max(above, key=lambda ln: ln.size, default=None)
    return name, Reading(brand.text.strip(" .,;:|-–"), brand.conf) if brand is not None else None


# --- tidying -----------------------------------------------------------------------------------------------------------

_COUNTRIES = ["Việt Nam", "Thái Lan", "Nhật Bản", "Hàn Quốc", "Trung Quốc", "Đài Loan", "Malaysia", "Singapore", "Indonesia", "Ấn Độ", "Mỹ",
              "Hoa Kỳ", "Úc", "Pháp", "Đức", "Ý", "Tây Ban Nha", "Hà Lan", "Canada", "New Zealand", "Philippines", "Lào", "Campuchia"]
_ACRONYMS = {"tnhh", "cp", "mtv", "sx", "tm", "dv", "xnk", "tp.", "hcm", "kcn"}
_PACK = re.compile(r"\d+(?:[.,]\d+)?\s*(?:kg|gam|gram|gr|g|ml|lít|lit|l|cl|túi|gói|viên|hộp|chai|lon|hũ|cái|miếng)(?!\w)"
                   r"(?:\s*[x×*]\s*\d+(?:[.,]\d+)?\s*(?:kg|gam|gram|gr|g|ml|lít|lit|l|túi|gói|viên|hộp|chai|lon|hũ|cái|miếng)(?!\w))?", re.I)


def _shouting(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    return len(letters) >= 4 and sum(c.isupper() for c in letters) >= 0.8 * len(letters)


def _sentence_case(text: str) -> str:
    """ALL CAPITALS to a normal sentence; mixed text is left alone."""
    if not _shouting(text):
        return text
    return re.sub(r"(^|[.!?]\s+)(\w)", lambda m: m.group(1) + m.group(2).upper(), text.lower())


def _title_case(text: str) -> str:
    if not _shouting(text):
        return text
    return " ".join(w.upper() if w in _ACRONYMS else w[:1].upper() + w[1:] if w[:1] != "(" else w for w in text.lower().split())


@functools.lru_cache(maxsize=1)
def _vocabulary() -> tuple[dict[str, int], dict[str, int], dict[str, list[str]]]:
    data = json.loads((Path(__file__).parent / "label_words.json").read_text(encoding="utf-8"))
    by_skeleton: dict[str, list[str]] = {}
    for word in data["words"]:
        by_skeleton.setdefault(_skeleton(word), []).append(word)
    return data["words"], data["pairs"], by_skeleton


def _skeleton(word: str) -> str:
    """Letters without accents, doubled vowels once: OCR sometimes reads one accented vowel as two."""
    return re.sub(r"([aeiouy])\1+", r"\1", fold(word))


def _impossible(word: str) -> bool:
    """Not a Vietnamese syllable: a doubled vowel, or a final p / t / c / ch without the sắc or nặng tone it needs."""
    marks = unicodedata.normalize("NFD", word)
    doubled = re.search(r"([aeiuy])\1", fold(word)) is not None
    stopped = re.search(r"[aeiouy](?:p|t|c|ch)$", fold(word)) is not None and "\u0301" not in marks and "\u0323" not in marks
    return doubled or stopped


def repair_accents(text: str) -> str:
    """Put back the accents of common label words ("Đề nơi khô ráo" -> "Để nơi khô ráo"). Letters never change: a word
    is replaced only by one with the same letters, and only when a neighbour is known to stand next to that word and
    none is known to stand next to the word as read, or when the word as read cannot be Vietnamese and only one label word
    fits; a word standing alone ("..., muôi") becomes the label word that is far more common than its look-alikes. A word
    without that evidence stays as read."""
    words, pairs, by_skeleton = _vocabulary()
    tokens = re.split(r"([^\W\d_]+)", text)  # odd positions are words
    for i in range(1, len(tokens), 2):
        word = tokens[i]
        low = word.lower()
        options = by_skeleton.get(_skeleton(low), [])
        if not options:
            continue
        before = tokens[i - 2].lower() if i >= 3 and not tokens[i - 1].strip() else None
        after = tokens[i + 2].lower() if i + 2 < len(tokens) and not tokens[i + 1].strip() else None

        def support(w: str, before=before, after=after) -> int:
            return (pairs.get(f"{before} {w}", 0) if before else 0) + (pairs.get(f"{w} {after}", 0) if after else 0)
        best = max(options, key=lambda w: (support(w), words[w]))
        if best == low:
            continue
        by_neighbour = support(low) == 0 and support(best) >= (3 if low in words else 1)
        others = [words[w] for w in options if w != best]
        alone = before is None and after is None and low not in words and words[best] >= 5 * max(others, default=1)
        if by_neighbour or alone or (len(options) == 1 and _impossible(low)):
            tokens[i] = best.upper() if word.isupper() and len(word) > 1 else best[:1].upper() + best[1:] if word[:1].isupper() else best
    return "".join(tokens)


def _tidy(key: str, r: Reading) -> Reading | None:
    value = re.sub(r"\s+([,.;:)])", r"\1", re.sub(r"\(\s+", "(", r.value)).strip()
    if key == "origin":
        folded = fold(value)
        known = [c for c in _COUNTRIES if re.search(rf"(?<!\w){re.escape(fold(c))}(?!\w)", folded)]
        value = known[0] if known else _title_case(value)
    elif key in ("brand", "manufacturer"):
        value = _title_case(value)
    elif key == "pack_size":
        m = _PACK.search(value)
        if m is None:
            return None
        value = re.sub(r"\s*[x×*]\s*", " x ", re.sub(r"(\d)\s*([a-zđ])", r"\1 \2", m.group(0).lower()))
    else:
        value = _sentence_case(value)
    if not value or len(value) > MAX_LENGTH.get(key, 5000):
        return None
    letters = sum(c.isalnum() or c in " ,.;:()%-/'x" for c in value)
    return Reading(value, r.confidence) if letters >= 0.93 * len(value) else None


def _diet(lines: list[Line]) -> Reading | None:
    found: dict[str, float] = {}
    for ln in lines:
        if _FREE_FROM.match(ln.folded):
            continue
        for m in _CLAIM.finditer(ln.folded):
            strict = re.search(r"thua+n chay|vegan|thuc vat", m.group(0))
            diet = "VEGAN" if strict else "VEGETARIAN"
            found[diet] = max(found.get(diet, 0.0), ln.conf)
    for diet in ("VEGAN", "VEGETARIAN"):  # "THUẦN CHAY" says more than the "chay" in a name
        if diet in found:
            return Reading(diet, found[diet])
    return None


# --- several readings of one photo ---------------------------------------------------------------------------------------

def vote(readings: list[Reading]) -> Reading:
    """Word by word, what most readings say; the most certain reading decides a tie."""
    readings = sorted(readings, key=lambda r: -r.confidence)
    if len(readings) < 3:
        return readings[0]
    base = readings[0].value.split()
    ballots = [Counter({w: 1.5}) for w in base]
    for other in readings[1:]:
        words = other.value.split()
        for op, a0, a1, b0, b1 in difflib.SequenceMatcher(None, [fold(w) for w in base], [fold(w) for w in words], autojunk=False).get_opcodes():
            if op in ("equal", "replace") and a1 - a0 == b1 - b0:
                for a, b in zip(range(a0, a1), range(b0, b1), strict=True):
                    ballots[a][words[b]] += 1
    return Reading(" ".join(b.most_common(1)[0][0] for b in ballots), readings[0].confidence)


# --- photos to form ----------------------------------------------------------------------------------------------------

def _read_page(result: ocr.OcrResult | None) -> tuple[dict[str, Reading], str]:
    lines = lines_of(result) if result is not None else []
    if not lines:
        return {}, ""
    facts, free_from = _facts(lines)
    name, brand = _name_and_brand(lines)
    if name is not None:
        facts["product_name"] = name
        if brand is not None:
            facts.setdefault("brand", brand)
    diet = _diet(lines)
    if diet is not None:
        facts["diet_type"] = diet
    for ln in lines:  # digits printed under a code that could not be decoded: only with a right check digit
        digits = re.sub(r"\D", "", ln.text)
        if len(digits) == 13 and label.ean_ok(digits):
            facts["barcode"] = Reading(digits, ln.conf)
    return facts, free_from


def read_photo(image: Image.Image) -> Scan:
    scan = Scan()
    codes = [c for c in barcodes(image) or sharp_barcodes(image) if len(c) in (8, 12, 13) and label.ean_ok(c)]
    engine = ocr.get_engine()
    scan.engine = engine.name
    pages: list[tuple[dict[str, Reading], str]] = []
    if engine.name != "none":
        copies = clean(image)

        def read(how: tuple[bool, int, int | None]) -> ocr.OcrResult | None:
            even, long_side, mode = how
            return ocr.get_engine(page_mode=mode).read(_png(_sized(copies[even], long_side)), ".png")
        with ThreadPoolExecutor(max_workers=len(READINGS)) as pool:
            pages = [_read_page(r) for r in pool.map(read, READINGS)]
    for key in FIELDS:
        readings = [facts[key] for facts, _ in pages if key in facts]
        if key == "diet_type":
            readings = [r for r in readings if r.value == "VEGAN"] or readings
        elif key != "barcode":
            readings = [t for t in (_tidy(key, r) for r in readings) if t is not None]
        if not readings:
            if any(key in facts for facts, _ in pages):
                scan.uncertain.add(key)
            continue
        best = vote(readings)
        if key in ("product_name", "ingredients_text", "warnings_text", "storage_instructions"):
            best.value = repair_accents(best.value)
        if best.confidence < MIN_CONFIDENCE:
            scan.uncertain.add(key)
        else:
            scan.fields[key] = best
    if codes:
        scan.fields["barcode"] = Reading(next((c for c in codes if len(c) == 13), codes[0]), 100.0)
    scan.free_from = max((free for _, free in pages), key=len, default="")
    return scan


def merge(scans: list[Scan]) -> Scan:
    """One result from several photos of the same pack: the most certain reading of each field."""
    out = Scan(engine=scans[0].engine if scans else "none")
    for key in FIELDS:
        readings = [s.fields[key] for s in scans if key in s.fields]
        if key == "diet_type" and any(r.value == "VEGAN" for r in readings):
            readings = [r for r in readings if r.value == "VEGAN"]
        if readings:
            out.fields[key] = max(readings, key=lambda r: r.confidence)
        elif any(key in s.uncertain for s in scans):
            out.uncertain.add(key)
    brand, maker = out.fields.get("brand"), out.fields.get("manufacturer")
    if brand is not None and maker is not None:  # "Mọc Lan" by "Tiệm Chay Mộc Lan": the smaller, regular type reads better
        at = _skeleton(maker.value).find(_skeleton(brand.value))
        if at >= 0 and len(_skeleton(maker.value)) == len(maker.value):
            brand.value = maker.value[at:at + len(brand.value)]
    out.free_from = " ".join(s.free_from for s in scans if s.free_from)
    return out


def avoid_suggestions(scan: Scan, items: list[tuple[int, str]]) -> list[dict]:
    """(avoid_item_id, name) -> status with the words of the label it rests on. Never ABSENT from silence."""
    def text(key: str) -> str:
        return scan.fields[key].value if key in scan.fields else ""
    ingredients, warnings = label.norm(text("ingredients_text")), label.norm(text("warnings_text"))
    may = " . ".join(re.findall(r"có thể (?:có )?(?:chứa|lẫn)[^.\n]*", warnings))
    free = label.norm(scan.free_from) + " . " + " . ".join(re.findall(r"không (?:chứa|có)[^.;\n]*", ingredients + " . " + warnings))
    out = []
    for item_id, name in items:
        words = label.item_keywords(name)
        if hits := label.mentions(ingredients, words):
            status = "PRESENT"
        elif hits := label.mentions(may, words):
            status = "MAY_CONTAIN"
        elif hits := label.denied(free, name):
            status = "ABSENT"
        else:
            status = "UNKNOWN"
        out.append({"avoid_item_id": item_id, "item_name": name, "status": status, "evidence": hits})
    return out


def scan_label(files: list[IncomingFile], items: list[tuple[int, str]]) -> dict:
    scan = merge([read_photo(open_photo(f)) for f in files])
    notes = []
    if scan.engine == "none":
        notes.append("Máy chủ chưa có chương trình đọc chữ (Tesseract): chỉ đọc được mã vạch.")
    elif not scan.fields:
        notes.append("Chưa đọc được chữ nào rõ ràng. Hãy chụp thẳng, đủ sáng, lấy trọn nhãn rồi thử lại.")
    return {"fields": {k: {"value": r.value, "confidence": round(r.confidence / 100, 2)} for k, r in scan.fields.items()},
            "unread": [k for k in FIELDS if k not in scan.fields],
            "avoid_items": avoid_suggestions(scan, items), "engine_used": scan.engine, "notes": notes}
