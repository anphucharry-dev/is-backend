"""What the OCR text of the label photos says, compared with the seller's declaration
(UC02 step 3; Decisions 2026-12-15, #21 and #22).

Everything here is a hint for the moderator: it sets VERSION_AVOID_STATUS.label_conflict and
PRODUCT_VERSION.conflict_flag, which only warn. Nothing is approved, rejected or inferred
("vegan" is never inferred from a photo). A field that cannot be read is UNREADABLE, never guessed.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal

from app.integrations.ocr import OcrResult
from app.models.enums import AvoidStatus, DietType, ImageFace, OcrFieldName, ReadStatus

# Fields each photo face is expected to give. NAME and BRAND are not extracted automatically
# (the layout of a front label varies too much), so they stay UNREADABLE and the moderator reads the photo.
EXPECTED_FIELDS: dict[str, list[OcrFieldName]] = {
    ImageFace.FRONT.value: [OcrFieldName.NAME, OcrFieldName.BRAND, OcrFieldName.PACK_SIZE, OcrFieldName.VEGAN_CLAIM],
    ImageFace.INGREDIENTS.value: [OcrFieldName.INGREDIENTS, OcrFieldName.WARNING],
    ImageFace.BARCODE.value: [OcrFieldName.BARCODE],
    ImageFace.OTHER.value: [],
}

# Animal AVOID_ITEMs (seed names, db/seed/02_reference_data.sql) and the label words that show them.
ANIMAL_KEYWORDS: dict[str, list[str]] = {
    "Trứng": ["trứng", "lòng đỏ", "lòng trắng", "egg", "eggs", "albumin"],
    "Sữa": ["sữa", "bơ sữa", "kem sữa", "phô mai", "milk", "whey", "casein", "caseinate", "lactose", "butter", "cheese"],
    "Mật ong": ["mật ong", "sáp ong", "keo ong", "honey", "beeswax"],
}
# Label words of the other AVOID_ITEMs, used only to suggest declarations from a scan (sellers/label_scan.py).
OTHER_KEYWORDS: dict[str, list[str]] = {
    "Hành": ["hành", "onion", "onions"],
    "Tỏi": ["tỏi", "garlic"],
    "Hẹ": ["hẹ", "chive", "chives"],
    "Kiệu": ["kiệu"],
    "Đậu phộng": ["đậu phộng", "đậu phụng", "lạc", "peanut", "peanuts"],
    "Đậu nành": ["đậu nành", "đậu tương", "soy", "soya", "soybean", "soybeans"],
    "Gluten (lúa mì)": ["gluten", "lúa mì", "bột mì", "wheat"],
}
FIVE_PUNGENT = ("Hành", "Tỏi", "Hẹ", "Kiệu")  # "không ngũ vị tân" names these four

# Plant "milks" and "butters" are not animal products ("sữa đậu nành", "sữa dừa", "sữa hạt", p28/p29).
_PLANT_AFTER = {"sữa": ["đậu nành", "đậu", "dừa", "hạt", "hạnh nhân", "óc chó", "yến mạch", "gạo", "bắp", "ngô", "mè",
                        "vừng", "điều", "macca", "thực vật"]}
_PLANT_BEFORE = {"milk": ["soy", "soya", "coconut", "almond", "oat", "rice", "plant", "nut", "cashew"],
                 "butter": ["peanut", "cocoa", "nut", "shea", "almond", "cashew"]}
_NEGATIONS = {"không", "no", "free", "without"}

VEGAN_CLAIMS = ["thuần chay", "vegan", "100% thực vật"]
VEGETARIAN_ONLY_CLAIMS = ["chay trứng sữa", "chay có trứng", "chay có sữa", "lacto-ovo", "ovo-lacto", "lacto", "ovo",
                          "vegetarian"]


def norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower()


def _phrase(p: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)" + re.escape(p) + r"(?!\w)")


# --- reading fields from one photo -------------------------------------------------------

@dataclass
class FieldRead:
    field_name: OcrFieldName
    read_value: str | None
    read_status: ReadStatus
    confidence: Decimal | None = None
    box: tuple[int, int, int, int] | None = None


class _Located:
    """The OCR text with, for every character, the word it came from (to find boxes)."""

    def __init__(self, result: OcrResult):
        self.words = result.words
        parts: list[str] = []
        self.spans: list[tuple[int, int, int]] = []  # (start, end, word index)
        pos = 0
        previous_line = None
        for i, w in enumerate(result.words):
            if parts:
                sep = "\n" if w.line != previous_line else " "
                parts.append(sep)
                pos += 1
            word = unicodedata.normalize("NFC", w.text)
            parts.append(word)
            self.spans.append((pos, pos + len(word), i))
            pos += len(word)
            previous_line = w.line
        self.text = "".join(parts)
        lowered = self.text.lower()
        self.lower = lowered if len(lowered) == len(self.text) else self.text

    def read(self, name: OcrFieldName, start: int, end: int) -> FieldRead:
        used = [self.words[i] for s, e, i in self.spans if s < end and e > start]
        value = self.text[start:end].strip(" .,;:\n")
        if not used or not value:
            return FieldRead(name, None, ReadStatus.UNREADABLE)
        x0 = min(w.left for w in used)
        y0 = min(w.top for w in used)
        x1 = max(w.left + w.width for w in used)
        y1 = max(w.top + w.height for w in used)
        conf = Decimal(str(round(sum(w.conf for w in used) / len(used) / 100, 3)))
        return FieldRead(name, value, ReadStatus.READ, min(conf, Decimal(1)), (x0, y0, x1 - x0, y1 - y0))


_INGREDIENTS = re.compile(
    r"thành phần\s*[:：]\s*(.+?)(?=\.\s*(?:có thể chứa|chứa|cảnh báo|lưu ý|dị ứng)|\n\s*\n|"
    r"(?<!\w)(?:nhà sản xuất|xuất xứ|bảo quản|hướng dẫn|khối lượng|nsx|hsd)(?!\w)|$)", re.S)
_WARNING = re.compile(r"(?<!\w)((?:có thể chứa|chứa|cảnh báo|lưu ý|dị ứng)(?!\w)[^.\n]*)")
_PACK_SIZE = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?\s*(?:kg|g|gr|gram|ml|l|lít)(?!\w))")
_BARCODE = re.compile(r"(?<!\d)(\d{13}|\d{12}|\d{8})(?!\d)")


def ean_ok(code: str) -> bool:
    digits = [int(c) for c in code]
    body, check = digits[:-1], digits[-1]
    weights = [3 if (len(body) - i) % 2 == 1 else 1 for i in range(len(body))]
    return (10 - sum(d * w for d, w in zip(body, weights, strict=True)) % 10) % 10 == check


def _claims(lower: str) -> list[tuple[int, int]]:
    spans = []
    for p in VEGAN_CLAIMS + VEGETARIAN_ONLY_CLAIMS:
        spans += [(m.start(), m.end()) for m in _phrase(p).finditer(lower)]
    # keep the longest match where phrases overlap ("chay trứng sữa" over nothing shorter)
    spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    kept: list[tuple[int, int]] = []
    for s in spans:
        if not kept or s[0] >= kept[-1][1]:
            kept.append(s)
    return kept


def read_fields(face: str, result: OcrResult | None) -> tuple[str | None, list[FieldRead]]:
    """ocr_text and the OCR_FIELD rows for one photo. Without an engine (result None) or with no
    text read, every expected field is UNREADABLE."""
    expected = EXPECTED_FIELDS[face]
    if result is None or not result.words:
        return None, [FieldRead(f, None, ReadStatus.UNREADABLE) for f in expected]
    loc = _Located(result)
    found: dict[OcrFieldName, list[FieldRead]] = {}

    def add(name: OcrFieldName, start: int, end: int) -> None:
        r = loc.read(name, start, end)
        if r.read_status is ReadStatus.READ:
            found.setdefault(name, []).append(r)

    if (m := _INGREDIENTS.search(loc.lower)) is not None:
        add(OcrFieldName.INGREDIENTS, m.start(1), m.end(1))
    for m in list(_WARNING.finditer(loc.lower))[:3]:
        add(OcrFieldName.WARNING, m.start(1), m.end(1))
    if (m := _PACK_SIZE.search(loc.lower)) is not None:
        add(OcrFieldName.PACK_SIZE, m.start(1), m.end(1))
    for m in _BARCODE.finditer(loc.lower):
        if ean_ok(m.group(1)):
            add(OcrFieldName.BARCODE, m.start(1), m.end(1))
            break
    for start, end in _claims(loc.lower):
        add(OcrFieldName.VEGAN_CLAIM, start, end)

    rows: list[FieldRead] = []
    for name in expected:
        rows += found.pop(name, None) or [FieldRead(name, None, ReadStatus.UNREADABLE)]
    for name in OcrFieldName:  # values found on a face where they were not expected are kept too
        rows += found.pop(name, [])
    return loc.text, rows


# --- comparing the label with the declaration -------------------------------------------

@dataclass
class AvoidConflict:
    avoid_item_id: int
    item_name: str
    declared: str
    keywords: list[str]


@dataclass
class LabelCheck:
    avoid_conflicts: list[AvoidConflict] = field(default_factory=list)
    vegetarian_claims: list[str] = field(default_factory=list)  # set only when diet_type is VEGAN

    @property
    def conflict_flag(self) -> bool:
        return bool(self.avoid_conflicts or self.vegetarian_claims)


def _tokens_before(lower: str, start: int) -> list[str]:
    clause = re.split(r"[.;:\n]", lower[:start])[-1]
    return re.findall(r"\w+", clause)


_NEGATION_HELPERS = {"chứa", "có", "và", "hoặc", "hay", "contain", "contains", "and", "or"}
_KEYWORD_TOKENS = {t for kws in ANIMAL_KEYWORDS.values() for kw in kws for t in kw.split()}


def _negated(before: list[str]) -> bool:
    """A keyword is negated when a negation word precedes it in the same clause and only helper
    words or other animal keywords stand between them ("không chứa trứng, sữa và mật ong")."""
    positions = [i for i, t in enumerate(before) if t in _NEGATIONS]
    if not positions:
        return False
    return all(t in _NEGATION_HELPERS or t in _KEYWORD_TOKENS for t in before[positions[-1] + 1:])


def keyword_hits(lower: str, item_name: str) -> list[str]:
    """Keywords of one animal item found in the text, skipping plant milks and negations
    ("không chứa trứng, sữa", "egg-free")."""
    return mentions(lower, ANIMAL_KEYWORDS.get(item_name, []))


def item_keywords(item_name: str) -> list[str]:
    return ANIMAL_KEYWORDS.get(item_name) or OTHER_KEYWORDS.get(item_name, [])


def denied(lower: str, item_name: str) -> list[str]:
    """Label words that say the item is absent: named in a "không chứa ..." clause ("không gluten", "gluten-free")."""
    hits = []
    for clause in re.findall(r"(?<!\w)(?:không|chẳng|no|free from|without)\s([^.;:\n]*)", lower):
        hits += [kw for kw in item_keywords(item_name) if _phrase(kw).search(clause)]
        if item_name in FIVE_PUNGENT and "ngũ vị tân" in clause:
            hits.append("ngũ vị tân")
    hits += [kw for kw in item_keywords(item_name) if re.search(r"(?<!\w)" + re.escape(kw) + r"[-\s]free(?!\w)", lower)]
    return list(dict.fromkeys(hits))


def mentions(lower: str, keywords: list[str]) -> list[str]:
    """The keywords found in the text, skipping plant milks and negations."""
    hits = []
    for kw in keywords:
        for m in _phrase(kw).finditer(lower):
            after = lower[m.end():m.end() + 20].lstrip()
            if any(after.startswith(p) and not after[len(p):len(p) + 1].isalnum() for p in _PLANT_AFTER.get(kw, [])):
                continue
            before = _tokens_before(lower, m.start())
            if before and before[-1] in _PLANT_BEFORE.get(kw, []):
                continue
            if _negated(before) or re.match(r"[-\s]free(?!\w)", lower[m.end():]):
                continue
            hits.append(kw)
            break
    return hits


def check(texts: list[str], diet_type: str, declared: list[tuple[int, str, bool, str]]) -> LabelCheck:
    """texts: the ocr_text of every photo of the version. declared: (avoid_item_id, item_name,
    is_animal_product, status) for each VERSION_AVOID_STATUS row."""
    lower = norm("\n\n".join(t for t in texts if t))
    result = LabelCheck()
    if not lower:
        return result
    for item_id, name, is_animal, status in declared:
        if not is_animal or status not in (AvoidStatus.ABSENT.value, AvoidStatus.UNKNOWN.value):
            continue
        hits = keyword_hits(lower, name)
        if hits:
            result.avoid_conflicts.append(AvoidConflict(item_id, name, status, hits))
    if diet_type == DietType.VEGAN.value:
        for start, end in _claims(lower):
            claim = lower[start:end]
            if claim in VEGETARIAN_ONLY_CLAIMS:
                result.vegetarian_claims.append(claim)
    return result
