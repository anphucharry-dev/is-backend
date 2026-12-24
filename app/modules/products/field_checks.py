"""What is wrong with a product version, field by field, in words the seller can act on.

`version_issues` is the one entry point, used by the seller's page, the moderator's page and the check while typing.
It reads the version into a Snapshot; `run` is pure. Severities:

- ERROR    submitting (or saving) is refused today by the rules of §8; nothing here adds a rule.
- NEEDED   a mandatory paper that still blocks approval; submitting stays possible (Decision A).
- SERIOUS  a word for meat, fish, gelatin, ... (products/meat.py): shown strongly, whatever the diet; never blocks.
- WARNING  worth a second look; never blocks.
- INFO     the photo could not be read, so nothing was compared. Never presented as a mistake.

A suggested value is only offered; the seller applies it with a click. Text is compared word by word with short lists
(products/label.py), so silence is no proof that a declaration is right.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import (
    AvoidItem,
    Batch,
    Category,
    Document,
    DocumentType,
    OcrField,
    Product,
    ProductVersion,
    Seller,
    VersionAvoidStatus,
    VersionDocument,
    VersionImage,
)
from app.models.enums import AvoidStatus, OcrFieldName, ReviewStatus, SellingStatus
from app.modules.products import label, meat, rules

ERROR, NEEDED, SERIOUS, WARNING, INFO = "ERROR", "NEEDED", "SERIOUS", "WARNING", "INFO"

CONTENT_LABELS = {
    "product_name": "Tên sản phẩm", "brand": "Thương hiệu", "manufacturer": "Nhà sản xuất", "origin": "Xuất xứ",
    "pack_size": "Quy cách đóng gói", "barcode": "Mã vạch (EAN)", "diet_type": "Loại chay", "ingredients_text": "Thành phần",
    "warnings_text": "Cảnh báo", "storage_instructions": "Hướng dẫn bảo quản",
}
REQUIRED = ("product_name", "manufacturer", "origin", "pack_size", "diet_type", "ingredients_text", "storage_instructions")
FACE_LABELS = {"FRONT": "Ảnh mặt trước", "INGREDIENTS": "Ảnh bảng thành phần", "BARCODE": "Ảnh mã vạch", "OTHER": "Ảnh mặt khác"}
OTHER_LABELS = {"category": "Ngành hàng", "price": "Giá bán", "shop": "Cửa hàng"}
STATUS_WORDS = {"PRESENT": "Có", "MAY_CONTAIN": "Có thể chứa", "ABSENT": "Không có", "UNKNOWN": "Chưa rõ"}

MIN_READ = 0.6  # a label field read with less certainty than this is treated as unread
HIGH_PRICE_FACTOR = 5  # times the median price of the products on sale in the category
HIGH_PRICE_ALONE = 2_000_000  # used while the category has too few products to compare with
MIN_COMPARED = 5


@dataclass(frozen=True)
class Avoid:
    avoid_item_id: int
    name: str
    is_animal: bool
    is_mandatory: bool
    status: str | None  # None: not declared
    is_active: bool = True


@dataclass(frozen=True)
class Photo:
    face: str
    text: str | None
    fields: list[tuple[str, str, float]]  # (OCR_FIELD name, value, confidence 0-1) of the values that were READ


@dataclass(frozen=True)
class Need:
    doc_type_id: int
    name: str
    state: str  # seller_rules.need_state
    reason: str | None


@dataclass(frozen=True)
class Lot:
    batch_id: int
    code: str
    expiry: date
    quantity: int


@dataclass(frozen=True)
class Snapshot:
    values: dict[str, str | None]
    avoid: list[Avoid]
    photos: list[Photo]
    needs: list[Need]
    expired_papers: list[tuple[int, str, date]]  # papers past their date that approval does not need
    batches: list[Lot]
    category: str
    categories: dict[str, int]  # every category, name -> id
    granted: frozenset[str]  # names of the categories the shop may sell in
    category_lock: str | None  # rules.category_lock: why the category cannot be changed now
    selling_status: str
    price: int
    usual_price: int | None  # median of the other products on sale in the category; None: too few to say
    today: date
    can_submit: bool  # the seller's next step is submitting (not on sale, not replaced)


@dataclass(frozen=True)
class Issue:
    field: str
    label: str
    severity: str
    message: str
    suggestion: str
    suggested_value: str | None = None
    waiting: bool = False  # the next step is the moderator's, not the seller's


# --- what a text says about an item ------------------------------------------------------------------------------

_any = meat.any_of
_PUNGENT_WORDS = {w for name in label.FIVE_PUNGENT for w in label.OTHER_KEYWORDS[name]} | {"ngũ vị tân"}
_AVOID_WORDS = _PUNGENT_WORDS | {w for group in (label.ANIMAL_KEYWORDS, label.OTHER_KEYWORDS) for ws in group.values() for w in ws}
_WORDS = _AVOID_WORDS | set(meat.WORDS)
_NO = r"(?<!\w)(?:không|chẳng|no|free from|without)(?!\w)"
_GLUE = r"[\s,&/()+-]+|(?:và|hoặc|hay|and|or)(?!\w)"
# "không chứa A, B và C" denies the whole list, "không hành, tỏi" the pungent ones; "không gluten, sữa bột" only the first.
_DENIED = re.compile(
    rf"{_NO}\s+(?:(?:có\s+)?(?:chứa|sử dụng|dùng|thêm|bổ sung|ăn|phải(?:\s+là)?|làm từ|contain)|có)(?!\w)(?:{_GLUE}|(?:{_any(_WORDS)})(?!\w))*"
    rf"|{_NO}\s+(?:{_any(meat.WORDS)})(?!\w)(?:{_GLUE}|(?:{_any(meat.WORDS)})(?!\w))*"
    rf"|{_NO}\s+(?:{_any(_PUNGENT_WORDS)})(?!\w)(?:{_GLUE}|(?:{_any(_PUNGENT_WORDS)})(?!\w))*"
    rf"|{_NO}\s+(?:{_any(_WORDS)})(?!\w)")
_FLAVOUR = re.compile(rf"(?<!\w)(?<!gia )(?:hương|mùi|vị)(?:\s+(?:liệu|vị))*\s+(?:{_any(_AVOID_WORDS)})(?!\w)")
_CASSAVA = re.compile(r"(?<!\w)bột mì tinh(?!\w)")  # tapioca starch, not wheat
_MAY = re.compile(r"(?:có thể\s+(?:còn\s+)?(?:có\s+)?(?:chứa|lẫn|nhiễm|có)|may contain)(?!\w).*")
_SHARED_LINE = re.compile(r"dây chuyền|cùng (?:nhà máy|cơ sở|xưởng)")
_CONTAINS = re.compile(r"(?<!\w)(?:chứa|contains?)(?!\w).*")


@dataclass(frozen=True)
class Said:
    present: str = ""
    may: str = ""
    denied: str = ""


def _read(text: str | None, only_contains: bool = False) -> Said:
    """Splits a text into what it says is inside, may be inside and is not inside. In a warnings text
    (only_contains) an item counts as inside only after "chứa"."""
    flat = re.sub(r"\s+", " ", label.norm(text or ""))  # a label wraps its sentences over several lines
    present, may, denied = [], [], []
    for sentence in re.split(r"[.;]|(?=(?<!\w)thành phần\s*:)", flat):
        denied += _DENIED.findall(sentence)
        rest = _CASSAVA.sub(" ", _FLAVOUR.sub(" ", _DENIED.sub(" ", sentence)))
        if _SHARED_LINE.search(rest):
            may.append(rest)
            continue
        if (m := _MAY.search(rest)) is not None:
            may.append(m.group(0))
            rest = rest[:m.start()]
        if only_contains:
            rest = m.group(0) if (m := _CONTAINS.search(rest)) else ""
        present.append(rest)
    return Said(" . ".join(present), " . ".join(may), " . ".join(denied))


def _read_field(photos: list[Photo], name: OcrFieldName, face: str | None = None) -> str | None:
    """The most certain reading of a label field, None when no photo gives a reliable one."""
    found = [(conf, value) for p in photos if face in (None, p.face) for f, value, conf in p.fields if f == name.value and conf >= MIN_READ]
    return max(found)[1] if found else None


_NEXT_PART = (r"\n\W*(?:cảnh báo|lưu ý|dị ứng|nhà sản xuất|nơi sản xuất|xuất xứ|bảo quản|hướng dẫn|khối lượng|quy cách|nsx|hsd|hạn sử dụng|"
              r"dữ liệu mô phỏng)(?!\w)|\n\s*\n")
_LIST_ON_LABEL = re.compile(rf"(?:^|\n)\W*thành phần\W*\n(.+?)(?={_NEXT_PART}|$)", re.S)
# "Chay (có trứng/sữa/mật ong)" names the kind of diet, it does not say that all three are inside.
_DIET_CLASS = re.compile(r"(?<!\w)chay\s*\([^)\n]*\)?")


def _label_ingredients(photos: list[Photo]) -> str | None:
    """The ingredient list of the label: the OCR field, or the lines under a heading that has no colon."""
    field = _read_field(photos, OcrFieldName.INGREDIENTS)
    if field is not None:
        return field
    for p in photos:
        sure = [conf for name, _, conf in p.fields if name != OcrFieldName.INGREDIENTS.value]
        doubtful = any(name == OcrFieldName.INGREDIENTS.value for name, _, _ in p.fields) or (sure and sum(sure) / len(sure) < MIN_READ)
        if not doubtful and (m := _LIST_ON_LABEL.search(label.norm(p.text or ""))) is not None:
            return m.group(1)
    return None


# --- the label against the declaration: one reading for the seller's checks, the moderator's table and the conflict flag ----

@dataclass(frozen=True)
class LabelSays:
    listed: list[str]  # words in the ingredient list
    present: list[str]  # words that show the item is inside, anywhere on the label
    may: list[str]


def _label_says(photos: list[Photo], avoid: list[Avoid]) -> dict[int, LabelSays]:
    """The whole label text is used only for the animal items: words such as "hành" and "lạc" also stand in addresses and
    brand names."""
    in_list = _read(_label_ingredients(photos))
    whole = _read(_DIET_CLASS.sub(" ", label.norm("\n".join(p.text for p in photos if p.text))))
    says = {}
    for a in avoid:
        words = label.item_keywords(a.name)
        listed = label.mentions(in_list.present, words)
        says[a.avoid_item_id] = LabelSays(listed, listed or (label.mentions(whole.present, words) if a.is_animal else []),
                                          label.mentions(whole.may, words))
    return says


def label_readings(photos: list[Photo], avoid: list[Avoid]) -> dict[int, tuple[str, list[str]]]:
    """Per item: SEEN or MAY_CONTAIN with the words, NOT_SEEN, or UNREAD when the ingredient list could not be read."""
    unread = _label_ingredients(photos) is None
    return {k: ("SEEN", s.present) if s.present else ("MAY_CONTAIN", s.may) if s.may else ("UNREAD" if unread else "NOT_SEEN", [])
            for k, s in _label_says(photos, avoid).items()}


@dataclass
class LabelCheck:
    avoid_conflicts: list[label.AvoidConflict] = field(default_factory=list)
    vegetarian_claims: list[str] = field(default_factory=list)  # set only when diet_type is VEGAN

    @property
    def conflict_flag(self) -> bool:
        return bool(self.avoid_conflicts or self.vegetarian_claims)


def label_check(photos: list[Photo], diet_type: str, avoid: list[Avoid]) -> LabelCheck:
    """#22: an animal item the label names although it is declared ABSENT or UNKNOWN, or a vegetarian-only claim on a VEGAN product."""
    says = _label_says(photos, avoid)
    conflicts = [label.AvoidConflict(a.avoid_item_id, a.name, a.status, words) for a in avoid
                 if a.is_animal and a.status in (AvoidStatus.ABSENT.value, AvoidStatus.UNKNOWN.value)
                 and (words := says[a.avoid_item_id].present or says[a.avoid_item_id].may)]
    return LabelCheck(conflicts, label.vegetarian_claims([p.text for p in photos if p.text]) if diet_type == "VEGAN" else [])


# --- words for meat, fish and the like -----------------------------------------------------------------------------------

# Advice on what to eat it with, whom it does not suit and who makes it say nothing about the contents.
_USAGE = re.compile(rf"(?<!\w)(?:(?:dùng|ăn|nấu|chế biến|kết hợp|phục vụ)(?:\s+\w+)?\s+(?:kèm|với|cho|để|cùng|chung)|(?<!nước )(?:ướp|chấm)|(?:thích|phù) hợp)(?!\w)"
                    rf".*?(?=\.|\n\W*thành phần|{_NEXT_PART}|$)", re.S)
_PEOPLE = re.compile(r"(?<!\w)(?:người|trẻ em|dị ứng với)(?!\w)")
_MAKER = re.compile(r"(?<!\w)(?:nhà sản xuất|nơi sản xuất|sản xuất bởi|địa chỉ|nhà phân phối|phân phối bởi|nhập khẩu|công ty)(?!\w)[^\n]*")


def _animal_words(text: str | None, contents_only: bool = True) -> tuple[list[str], list[str]]:
    """(words that name such an ingredient, words that only may be inside). contents_only: the text is an ingredient list."""
    text = label.norm(text or "")
    if not contents_only:
        text = _MAKER.sub(" ", _USAGE.sub(" ", _DIET_CLASS.sub(" ", text)))
        text = ".".join(s for s in re.split(r"[.;]", text) if not _PEOPLE.search(s))
    said = _read(text)
    present = meat.find(re.sub(r"\s+", " ", said.present))
    return present, [w for w in meat.find(re.sub(r"\s+", " ", said.may)) if w not in present]


def _blurred(photo: Photo) -> bool:
    sure = [conf for _, _, conf in photo.fields]
    return bool(sure) and sum(sure) / len(sure) < MIN_READ


def _animal_sources(values: dict[str, str | None], photos: list[Photo]) -> list[tuple[str, str, str, list[str], list[str]]]:
    """(field, label, where, words, words that only may be inside) for each place that names such an ingredient."""
    places = [(f, CONTENT_LABELS[f], where, *_animal_words(values.get(f), f == "ingredients_text"))
              for f, where in (("ingredients_text", "Thành phần"), ("warnings_text", "Phần Cảnh báo"))]
    for face, name in FACE_LABELS.items():
        texts = [p for p in photos if p.face == face and p.text and not _blurred(p)]
        read = [_animal_words(p.text, False) for p in texts] + [_animal_words(_label_ingredients([p])) for p in texts]
        words = list(dict.fromkeys(w for present, _ in read for w in present))
        places.append((f"image:{face}", name, "Ảnh nhãn", words, list(dict.fromkeys(w for _, may in read for w in may if w not in words))))
    return [p for p in places if p[3] or p[4]]


def _animal_ingredients(s: Snapshot) -> list[Issue]:
    issues = []
    for where_field, name, where, words, may in _animal_sources(s.values, s.photos):
        fix = "kiểm tra lại ảnh và thành phần" if where_field.startswith("image:") else "ghi rõ, ví dụ “nước mắm chay”"
        if words:
            named = ", ".join(f"“{w}”" for w in words)
            issues.append(Issue(where_field, name, SERIOUS, f"{where} có ghi {named}, là tên nguyên liệu không chay.",
                                f"Nếu là đồ chay, {fix}. Nếu đúng là thịt, cá hoặc chế phẩm từ động vật, sản phẩm không phù hợp với sàn chay."))
        else:
            named = ", ".join(f"“{w}”" for w in may)
            issues.append(Issue(where_field, name, WARNING, f"{where} ghi có thể lẫn {named}.", "Kiểm tra lại dây chuyền sản xuất và giữ đúng lời cảnh báo in trên nhãn."))
    return issues


# --- the checks ------------------------------------------------------------------------------------------------------

def _text_checks(s: Snapshot) -> list[Issue]:
    issues = [Issue(f, CONTENT_LABELS[f], ERROR, "Ô này đang để trống nhưng bắt buộc phải có.",
                    "Chọn một loại." if f == "diet_type" else "Nhập đúng như trên nhãn sản phẩm.")
              for f in REQUIRED if not (s.values.get(f) or "").strip()]
    return issues + _barcode(s) + _pack_size(s) + _diet(s)


def _barcode(s: Snapshot) -> list[Issue]:
    code = (s.values.get("barcode") or "").strip()
    if not code:
        return []
    name = CONTENT_LABELS["barcode"]
    if not re.fullmatch(r"[0-9]{8,14}", code):
        return [Issue("barcode", name, ERROR, "Mã vạch chỉ gồm 8 đến 14 chữ số.", "Nhập lại dãy số in dưới mã vạch, hoặc để trống nếu sản phẩm không có mã.")]
    on_label = _read_field(s.photos, OcrFieldName.BARCODE)
    on_label = on_label if on_label and on_label.isdigit() and label.ean_ok(on_label) else None
    if len(code) not in (8, 12, 13, 14) or not label.ean_ok(code):
        return [Issue("barcode", name, WARNING, "Số kiểm tra cuối mã vạch không khớp, có thể mã bị gõ nhầm một chữ số.",
                      f"Mã đọc được trên ảnh nhãn là {on_label}." if on_label else "So lại từng số với mã in trên bao bì.", on_label)]
    if on_label and on_label.lstrip("0") != code.lstrip("0"):
        return [Issue("barcode", name, WARNING, f"Mã vạch đọc được trên ảnh nhãn là {on_label}, khác với mã đang khai.",
                      "So lại với bao bì rồi dùng mã đúng.", on_label)]
    return []


_AMOUNT = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(kg|gram|gam|gr|g|ml|lít|l)(?!\w)")
_UNIT = {"kg": ("g", 1000), "g": ("g", 1), "gr": ("g", 1), "gram": ("g", 1), "gam": ("g", 1), "ml": ("ml", 1), "l": ("ml", 1000), "lít": ("ml", 1000)}


def _amounts(text: str) -> set[tuple[str, float]]:
    return {(_UNIT[u][0], round(float(n.replace(",", ".")) * _UNIT[u][1], 3)) for n, u in _AMOUNT.findall(label.norm(text))}


def _pack_size(s: Snapshot) -> list[Issue]:
    declared, on_label = s.values.get("pack_size") or "", _read_field(s.photos, OcrFieldName.PACK_SIZE, "FRONT")
    own, seen = _amounts(declared), _amounts(on_label or "")
    if not own or not seen:  # "Hộp 4 cái", or nothing readable: nothing to compare
        return []
    counts = [int(n) for n in re.findall(r"(?<![\w.,])\d+(?![\w.,])", _AMOUNT.sub(" ", label.norm(declared)))]
    own |= {(unit, amount * n) for unit, amount in own for n in counts}  # 10 gói x 16 g = 160 g
    if own & seen:
        return []
    better = _AMOUNT.sub(on_label, label.norm(declared)) if len(_AMOUNT.findall(label.norm(declared))) == 1 else None
    better = better[:1].upper() + better[1:] if better else None
    return [Issue("pack_size", CONTENT_LABELS["pack_size"], WARNING, f"Ảnh mặt trước đọc được “{on_label}”, khác với quy cách đang khai.",
                  "So lại với khối lượng hoặc thể tích in trên nhãn.", better)]


def _diet(s: Snapshot) -> list[Issue]:
    if s.values.get("diet_type") != "VEGAN":
        return []
    name = CONTENT_LABELS["diet_type"]
    animals = [a.name.lower() for a in s.avoid if a.is_animal and a.status == "PRESENT"]
    if animals:
        return [Issue("diet_type", name, WARNING, f"Đang khai Thuần chay nhưng cũng khai có {', '.join(animals)}. Bản khai như vậy sẽ không được duyệt.",
                      "Đổi loại chay thành “Chay”, hoặc sửa lại mục nguyên liệu nếu khai nhầm.", "VEGETARIAN")]
    claims = label.vegetarian_claims([p.text for p in s.photos if p.text])
    if claims:
        return [Issue("diet_type", name, WARNING, f"Đang khai Thuần chay nhưng nhãn ghi “{claims[0]}”.",
                      "Đổi thành “Chay” nếu sản phẩm có trứng, sữa hoặc mật ong.", "VEGETARIAN")]
    return []


def _avoid_checks(s: Snapshot) -> list[Issue]:
    ingredients, warnings = _read(s.values.get("ingredients_text")), _read(s.values.get("warnings_text"), only_contains=True)
    says = _label_says(s.photos, s.avoid)
    issues, left_out = [], []
    for a in s.avoid:
        words = label.item_keywords(a.name)
        on_label = says[a.avoid_item_id]
        if on_label.listed and (s.values.get("ingredients_text") or "").strip() and not label.mentions(ingredients.present, words):
            left_out += on_label.listed[:1]
        # (words, where they stand, status they show); the first with a hit speaks.
        sources = [(label.mentions(ingredients.present, words), "Thành phần có ghi", "PRESENT"),
                   (label.mentions(warnings.present, words), "Phần Cảnh báo ghi có chứa", "PRESENT"),
                   (on_label.present, "Ảnh nhãn có ghi", "PRESENT"),
                   (label.mentions(ingredients.may + " . " + warnings.may, words), "Phần chữ khai báo ghi có thể chứa", "MAY_CONTAIN"),
                   (on_label.may, "Ảnh nhãn ghi có thể chứa", "MAY_CONTAIN")]
        hits, where, shown = next((x for x in sources if x[0]), ([], "", None))
        if a.status is None:
            if a.is_mandatory:
                hint = f"{where} “{hits[0]}”, có thể chọn “{STATUS_WORDS[shown]}”." if shown else "Chọn một trạng thái; chọn “Chưa rõ” nếu chưa xác định được."
                issues.append(Issue(f"avoid:{a.avoid_item_id}", a.name, ERROR, "Mục này bắt buộc nhưng chưa khai báo.", hint, shown))
                continue
        elif shown == a.status or (shown == "MAY_CONTAIN" and a.status == "PRESENT"):
            continue
        if shown is not None:
            now = f"đang khai “{STATUS_WORDS[a.status]}”" if a.status else "chưa được khai"
            issues.append(Issue(f"avoid:{a.avoid_item_id}", a.name, WARNING, f"{where} “{hits[0]}” nhưng mục này {now}.",
                                f"Nếu đúng như vậy, đổi thành “{STATUS_WORDS[shown]}”; nếu không, sửa lại phần chữ.", shown))
        elif a.status == "PRESENT":
            denied = ingredients.denied + " . " + warnings.denied
            extra = ["ngũ vị tân"] if a.name in label.FIVE_PUNGENT else []
            word = next((w for w in [*words, *extra] if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", denied)), None)
            if word:
                issues.append(Issue(f"avoid:{a.avoid_item_id}", a.name, WARNING, f"Phần chữ khai báo ghi không có “{word}” nhưng mục này đang khai “Có”.",
                                    "Đổi thành “Không có”, hoặc sửa lại phần chữ nếu gõ nhầm.", "ABSENT"))
    if left_out:
        named = ", ".join(f"“{w}”" for w in dict.fromkeys(left_out))
        issues.append(Issue("ingredients_text", CONTENT_LABELS["ingredients_text"], WARNING, f"Ảnh nhãn có ghi {named} nhưng ô này không có.",
                            "Chép lại đủ thành phần như trên nhãn."))
    return issues


def _photo_checks(s: Snapshot) -> list[Issue]:
    issues = []
    for face in ("FRONT", "INGREDIENTS"):
        mine = [p for p in s.photos if p.face == face]
        if not mine:
            issues.append(Issue(f"image:{face}", FACE_LABELS[face], ERROR, "Chưa có ảnh này nên chưa nộp được.", "Tải lên một ảnh chụp thẳng, rõ chữ."))
        elif not any(p.text for p in mine) or (face == "INGREDIENTS" and _label_ingredients(s.photos) is None):
            what = "bảng thành phần" if face == "INGREDIENTS" else "chữ"
            issues.append(Issue(f"image:{face}", FACE_LABELS[face], INFO, f"Máy không đọc được {what} trên ảnh nên chưa đối chiếu với bản khai. Đây không phải là lỗi.",
                                "Nếu ảnh mờ hoặc nghiêng, có thể chụp lại cho rõ hơn."))
    return issues


# Head words a Vietnamese product name starts with, and the categories such a product belongs in. Names that start
# otherwise are not judged ("Bánh mì" and "Phở mai" are left out on purpose).
_SAUCE, _INSTANT, _CANNED, _DRY, _DRINK, _SNACK = ("Gia vị và nước chấm", "Thực phẩm ăn liền", "Đồ hộp", "Đạm thực vật và thực phẩm khô", "Đồ uống",
                                                   "Bánh và đồ ăn vặt")
_NAME_CATEGORIES = [(re.compile(rf"(?:{p})(?!\w)"), allowed) for p, allowed in (
    (r"nước tương|xì dầu|tương ớt|tương hột|tương đậu|bột nêm|hạt nêm|muối tiêu|muối ớt|nước mắm|nước chấm|dầu mè|dầu ăn|dầu ô liu|giấm|sa tế", (_SAUCE,)),
    (r"mì ăn liền|mì gói|mì gạo|cháo ăn liền|phở khô|phở ăn liền|bún gạo|bún khô|miến|hủ tiếu", (_INSTANT, _DRY)),
    (r"trà|cà phê|nước dừa|nước ép|nước ngọt|sữa đậu nành|sữa hạt|sữa hạnh nhân|sữa gạo|sữa yến mạch", (_DRINK,)),
    (r"bánh quy|bánh tráng|bánh gạo|bánh pía|bánh trung thu|kẹo|mứt", (_SNACK,)))]


def price_limit(usual_price: int | None) -> int:
    """A price above this is called unusually high."""
    return usual_price * HIGH_PRICE_FACTOR if usual_price else HIGH_PRICE_ALONE


def _product_checks(s: Snapshot) -> list[Issue]:
    issues = []
    if s.can_submit and s.selling_status != SellingStatus.ACTIVE.value:
        issues.append(Issue("shop", OTHER_LABELS["shop"], ERROR, "Cửa hàng chưa ở trạng thái được bán nên chưa nộp được sản phẩm.",
                            "Xem trạng thái hồ sơ ở trang Tổng quan của cửa hàng."))
    name = label.norm(s.values.get("product_name") or "").strip()
    allowed = next((a for pattern, a in _NAME_CATEGORIES if pattern.match(name)), None)
    if allowed and "hộp" in name:
        allowed = (*allowed, _CANNED)
    known = [c for c in allowed or () if c in s.categories]
    better = next((c for c in known if c in s.granted), None) if s.category not in known else None  # one the shop may sell in
    value = str(s.categories[better]) if better and s.category_lock is None else None
    if s.can_submit and s.category not in s.granted:
        ask = "Xin thêm ngành hàng trong hồ sơ nhà bán"
        issues.append(Issue("category", OTHER_LABELS["category"], ERROR, "Cửa hàng chưa được cấp quyền bán ngành hàng này nên chưa nộp được.",
                            f"{ask}, hoặc đổi sang “{better}” nếu chọn nhầm." if value else
                            f"{ask}." if s.category_lock else f"{ask}, hoặc đổi sang ngành hàng đã được cấp nếu chọn nhầm.", value))
    elif known and s.category not in known:
        hint = {"APPROVED": "Sản phẩm đã từng được duyệt nên không đổi được ngành hàng. Nếu chọn nhầm, tạo sản phẩm mới ở đúng ngành hàng.",
                "PENDING": "Nếu chọn nhầm, bấm “Rút lại để sửa” rồi đổi ngành hàng."}.get(s.category_lock or "")
        if hint is None:
            hint = (f"Nếu chọn nhầm, đổi sang “{better}”. Giấy tờ cần nộp sẽ được tính lại." if better else
                    f"Ngành “{known[0]}” chưa được cấp cho cửa hàng. Nếu chọn nhầm, xin thêm ngành hàng trong hồ sơ nhà bán rồi đổi.")
        issues.append(Issue("category", OTHER_LABELS["category"], WARNING,
                            f"Tên sản phẩm giống hàng thuộc nhóm “{better or known[0]}”, trong khi đang chọn “{s.category}”.", hint, value))
    if s.price > price_limit(s.usual_price):
        usual = f"Giá thường gặp của ngành hàng này khoảng {s.usual_price:,}đ.".replace(",", ".") if s.usual_price else "Giá này rất cao so với thực phẩm đóng gói."
        issues.append(Issue("price", OTHER_LABELS["price"], WARNING, f"Giá {s.price:,}đ cao bất thường. ".replace(",", ".") + usual,
                            "Kiểm tra xem có gõ thừa số 0 không. Nếu giá đúng thì không cần sửa."))
    return issues


def _paper_checks(s: Snapshot) -> list[Issue]:
    issues = []
    for n in s.needs:
        waiting = n.state == "UNCHECKED"
        message, suggestion = {
            "NOT_SUBMITTED": ("Chưa có giấy này.", "Tải giấy lên, hoặc gắn giấy cửa hàng đã tải trước đó."),
            "INVALID": ("Giấy đã nộp bị đánh dấu không hợp lệ." + (f" Lý do của kiểm duyệt viên: {n.reason}" if n.reason else ""),
                        "Nộp một giấy khác đã sửa đúng lý do này."),
            "EXPIRED": ("Giấy đã nộp hết hạn.", "Nộp giấy còn hạn."),
            "UNCHECKED": ("Giấy đã nộp, kiểm duyệt viên chưa kiểm tra.", "Người bán chưa cần làm gì, chỉ chờ kết quả kiểm tra."),
        }[n.state]
        issues.append(Issue(f"doc:{n.doc_type_id}", n.name, NEEDED, message, suggestion, waiting=waiting))
    for type_id, name, expiry in s.expired_papers:
        issues.append(Issue(f"doc:{type_id}", name, WARNING, f"Giấy này đã hết hạn ngày {expiry:%d/%m/%Y}.", "Thay bằng giấy còn hạn, hoặc gỡ khỏi phiên bản."))
    return issues


def _batch_checks(s: Snapshot) -> list[Issue]:
    return [Issue(f"batch:{b.batch_id}", f"Lô {b.code}", WARNING, f"Lô này đã quá hạn sử dụng ngày {b.expiry:%d/%m/%Y} nên không bán được.",
                  "Kiểm tra lại ngày nếu gõ nhầm; nếu đúng, đặt số lượng về 0 và nhập lô mới.") for b in s.batches if b.expiry < s.today and b.quantity > 0]


def run(s: Snapshot) -> list[Issue]:
    """Every issue in the order of the page."""
    order = {f: i for i, f in enumerate(["shop", "category", "price", *CONTENT_LABELS])}
    groups = ["avoid", "image", "doc", "batch"]
    found = _product_checks(s) + _text_checks(s) + _animal_ingredients(s) + _avoid_checks(s) + _photo_checks(s) + _paper_checks(s) + _batch_checks(s)
    return sorted(found, key=lambda i: order[i.field] if i.field in order else 100 + groups.index(i.field.split(":")[0]))


# --- reading a version ---------------------------------------------------------------------------------------------------

def usual_price(session: Session, category_id: int, except_product_id: int | None = None) -> int | None:
    """Median price of the other approved products of a category; None while there are too few to say."""
    prices = [int(p) for p in session.scalars(
        select(Product.current_price).join(ProductVersion, ProductVersion.product_id == Product.product_id)
        .where(Product.category_id == category_id, Product.product_id != (except_product_id or 0),
               ProductVersion.review_status == ReviewStatus.APPROVED.value))]
    return round(median(prices)) if len(prices) >= MIN_COMPARED else None


def _photos(session: Session, version: ProductVersion) -> list[Photo]:
    photos = []
    for image in session.scalars(select(VersionImage).where(VersionImage.version_id == version.version_id).order_by(VersionImage.image_id)).all():
        fields = session.execute(select(OcrField.field_name, OcrField.read_value, OcrField.confidence)
                                 .where(OcrField.image_id == image.image_id, OcrField.read_value.is_not(None))).all()
        photos.append(Photo(image.face, image.ocr_text, [(f, v, float(c or 0)) for f, v, c in fields]))
    return photos


def _avoid(session: Session, version: ProductVersion, statuses: dict[int, str] | None = None) -> list[Avoid]:
    """Every active item, and the retired ones this version still declares."""
    declared = dict(session.execute(select(VersionAvoidStatus.avoid_item_id, VersionAvoidStatus.status)
                                    .where(VersionAvoidStatus.version_id == version.version_id)).all())
    declared.update(statuses or {})
    return [Avoid(i.avoid_item_id, i.item_name, i.is_animal_product, i.is_mandatory, declared.get(i.avoid_item_id), i.is_active)
            for i in session.scalars(select(AvoidItem).order_by(AvoidItem.avoid_item_id)) if i.is_active or i.avoid_item_id in declared]


def version_label_check(session: Session, version: ProductVersion) -> tuple[LabelCheck, dict[int, tuple[str, list[str]]]]:
    """The conflict flag with its reasons, and what the label says about each item."""
    photos, avoid = _photos(session, version), _avoid(session, version)
    return label_check(photos, version.diet_type, avoid), label_readings(photos, avoid)


def animal_words(session: Session, version: ProductVersion) -> list[str]:
    """For the moderator's queue: every word of a SERIOUS issue, each once."""
    values = {f: getattr(version, f) for f in ("ingredients_text", "warnings_text")}
    return list(dict.fromkeys(w for _, _, _, words, _ in _animal_sources(values, _photos(session, version)) for w in words))


def snapshot(session: Session, version: ProductVersion, product: Product, values: dict[str, str | None] | None = None,
             statuses: dict[int, str] | None = None) -> Snapshot:
    """The version as saved, or with the values and statuses still being typed."""
    today = clock.today()
    papers = session.execute(select(Document, DocumentType).join(VersionDocument, VersionDocument.document_id == Document.document_id)
                             .join(DocumentType, DocumentType.doc_type_id == Document.doc_type_id)
                             .where(VersionDocument.version_id == version.version_id).order_by(Document.document_id)).all()
    reasons = rules.seller_rules.check_reasons(session, [d for d, _ in papers])
    needs = []
    for t, state in rules.document_needs(session, version.version_id, product.category_id, today):
        refused = [reasons.get(d.document_id) for d, _ in papers if d.doc_type_id == t.doc_type_id and d.document_id in reasons]
        needs.append(Need(t.doc_type_id, t.type_name, state, refused[-1] if state == "INVALID" and refused else None))
    needed = {n.doc_type_id for n in needs}
    current = {t.doc_type_id for d, t in papers if d.expiry_date is None or d.expiry_date >= today}
    expired = {t.doc_type_id: (t.doc_type_id, t.type_name, d.expiry_date) for d, t in papers
               if t.doc_type_id not in needed | current}
    return Snapshot(
        values=values if values is not None else {f: getattr(version, f) for f in CONTENT_LABELS},
        avoid=[a for a in _avoid(session, version, statuses) if a.is_active], photos=_photos(session, version), needs=needs, expired_papers=list(expired.values()),
        batches=[Lot(b.batch_id, b.batch_code, b.expiry_date, b.quantity_on_hand)
                 for b in session.scalars(select(Batch).where(Batch.product_id == product.product_id).order_by(Batch.batch_id))],
        category=session.get(Category, product.category_id).category_name,
        categories={name: i for name, i in session.execute(select(Category.category_name, Category.category_id).order_by(Category.category_id))},
        granted=frozenset(c.category_name for c in rules.seller_rules.granted_categories(session, product.seller_id)),
        category_lock=rules.category_lock(session, product.product_id),
        selling_status=session.get(Seller, product.seller_id).selling_status,
        price=int(product.current_price), usual_price=usual_price(session, product.category_id, product.product_id), today=today,
        can_submit=version.review_status not in (ReviewStatus.APPROVED.value, ReviewStatus.SUPERSEDED.value))


def version_issues(session: Session, version: ProductVersion, product: Product, values: dict[str, str | None] | None = None,
                   statuses: dict[int, str] | None = None) -> list[Issue]:
    return run(snapshot(session, version, product, values, statuses))
