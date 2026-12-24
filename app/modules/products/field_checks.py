"""What is wrong with a product version, field by field, in words the seller can act on.

`version_issues` is the one entry point, used by the seller's page, the moderator's page and the check while typing.
It reads the version into a Snapshot; `run` is pure. Severities:

- ERROR    submitting (or saving) is refused today by the rules of §8; nothing here adds a rule.
- NEEDED   a mandatory paper that still blocks approval; submitting stays possible (Decision A).
- WARNING  worth a second look; never blocks.
- INFO     the photo could not be read, so nothing was compared. Never presented as a mistake.

A suggested value is only offered; the seller applies it with a click. Text is compared word by word with short lists
(products/label.py), so silence is no proof that a declaration is right.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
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
from app.models.enums import OcrFieldName, ReviewStatus, SellingStatus
from app.modules.products import label, rules

ERROR, NEEDED, WARNING, INFO = "ERROR", "NEEDED", "WARNING", "INFO"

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
    categories: tuple[str, ...]
    category_granted: bool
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

def _any(words: Iterable[str]) -> str:
    return "|".join(re.escape(w) for w in sorted(set(words), key=len, reverse=True))


_PUNGENT_WORDS = {w for name in label.FIVE_PUNGENT for w in label.OTHER_KEYWORDS[name]} | {"ngũ vị tân"}
_WORDS = _PUNGENT_WORDS | {w for group in (label.ANIMAL_KEYWORDS, label.OTHER_KEYWORDS) for ws in group.values() for w in ws}
_NO = r"(?<!\w)(?:không|chẳng|no|free from|without)(?!\w)"
_GLUE = r"[\s,&/()+-]+|(?:và|hoặc|hay|and|or)(?!\w)"
# "không chứa A, B và C" denies the whole list, "không hành, tỏi" the pungent ones; "không gluten, sữa bột" only the first.
_DENIED = re.compile(
    rf"{_NO}\s+(?:(?:có\s+)?(?:chứa|sử dụng|dùng|thêm|bổ sung|contain)|có)(?!\w)(?:{_GLUE}|(?:{_any(_WORDS)})(?!\w))*"
    rf"|{_NO}\s+(?:{_any(_PUNGENT_WORDS)})(?!\w)(?:{_GLUE}|(?:{_any(_PUNGENT_WORDS)})(?!\w))*"
    rf"|{_NO}\s+(?:{_any(_WORDS)})(?!\w)")
_FLAVOUR = re.compile(rf"(?<!\w)(?<!gia )(?:hương|mùi|vị)(?:\s+(?:liệu|vị))*\s+(?:{_any(_WORDS)})(?!\w)")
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


_LIST_ON_LABEL = re.compile(r"(?:^|\n)\W*thành phần\W*\n(.+?)(?=\n\W*(?:cảnh báo|lưu ý|dị ứng|nhà sản xuất|nơi sản xuất|xuất xứ|bảo quản|hướng dẫn|"
                            r"khối lượng|quy cách|nsx|hsd|hạn sử dụng|dữ liệu mô phỏng)(?!\w)|\n\s*\n|$)", re.S)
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
    claims = label.check([p.text for p in s.photos if p.text], "VEGAN", []).vegetarian_claims
    if claims:
        return [Issue("diet_type", name, WARNING, f"Đang khai Thuần chay nhưng nhãn ghi “{claims[0]}”.",
                      "Đổi thành “Chay” nếu sản phẩm có trứng, sữa hoặc mật ong.", "VEGETARIAN")]
    return []


def _avoid_checks(s: Snapshot) -> list[Issue]:
    ingredients, warnings = _read(s.values.get("ingredients_text")), _read(s.values.get("warnings_text"), only_contains=True)
    label_list = _read(_label_ingredients(s.photos))
    whole_label = _read(_DIET_CLASS.sub(" ", label.norm("\n".join(p.text for p in s.photos if p.text))))
    issues, left_out = [], []
    for a in s.avoid:
        words = label.item_keywords(a.name)
        in_list = label.mentions(label_list.present, words)
        if in_list and (s.values.get("ingredients_text") or "").strip() and not label.mentions(ingredients.present, words):
            left_out += in_list[:1]
        # (words, where they stand, status they show); the first with a hit speaks. The whole label text is used only for
        # the animal items: words such as "hành" and "lạc" also stand in addresses and brand names.
        sources = [(label.mentions(ingredients.present, words), "Thành phần có ghi", "PRESENT"),
                   (label.mentions(warnings.present, words), "Phần Cảnh báo ghi có chứa", "PRESENT"),
                   (in_list or (label.mentions(whole_label.present, words) if a.is_animal else []), "Ảnh nhãn có ghi", "PRESENT"),
                   (label.mentions(ingredients.may + " . " + warnings.may, words), "Phần chữ khai báo ghi có thể chứa", "MAY_CONTAIN"),
                   (label.mentions(whole_label.may, words), "Ảnh nhãn ghi có thể chứa", "MAY_CONTAIN")]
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


def _product_checks(s: Snapshot) -> list[Issue]:
    issues = []
    if s.can_submit and s.selling_status != SellingStatus.ACTIVE.value:
        issues.append(Issue("shop", OTHER_LABELS["shop"], ERROR, "Cửa hàng chưa ở trạng thái được bán nên chưa nộp được sản phẩm.",
                            "Xem trạng thái hồ sơ ở trang Tổng quan của cửa hàng."))
    name = label.norm(s.values.get("product_name") or "").strip()
    if s.can_submit and not s.category_granted:
        issues.append(Issue("category", OTHER_LABELS["category"], ERROR, "Cửa hàng chưa được cấp quyền bán ngành hàng này nên chưa nộp được.",
                            "Xin thêm ngành hàng trong hồ sơ nhà bán."))
    else:
        allowed = next((a for pattern, a in _NAME_CATEGORIES if pattern.match(name)), None)
        if allowed and "hộp" in name:
            allowed = (*allowed, _CANNED)
        known = [c for c in allowed or () if c in s.categories]
        if known and s.category not in known:
            issues.append(Issue("category", OTHER_LABELS["category"], WARNING, f"Tên sản phẩm giống hàng thuộc nhóm “{known[0]}”, trong khi đang chọn “{s.category}”.",
                                "Ngành hàng không đổi được sau khi tạo. Nếu chọn nhầm, tạo sản phẩm mới ở đúng ngành hàng."))
    limit = s.usual_price * HIGH_PRICE_FACTOR if s.usual_price else HIGH_PRICE_ALONE
    if s.price > limit:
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
    found = _product_checks(s) + _text_checks(s) + _avoid_checks(s) + _photo_checks(s) + _paper_checks(s) + _batch_checks(s)
    return sorted(found, key=lambda i: order[i.field] if i.field in order else 100 + groups.index(i.field.split(":")[0]))


# --- reading a version ---------------------------------------------------------------------------------------------------

def _usual_price(session: Session, product: Product) -> int | None:
    prices = [int(p) for p in session.scalars(
        select(Product.current_price).join(ProductVersion, ProductVersion.product_id == Product.product_id)
        .where(Product.category_id == product.category_id, Product.product_id != product.product_id,
               ProductVersion.review_status == ReviewStatus.APPROVED.value))]
    return round(median(prices)) if len(prices) >= MIN_COMPARED else None


def snapshot(session: Session, version: ProductVersion, product: Product, values: dict[str, str | None] | None = None,
             statuses: dict[int, str] | None = None) -> Snapshot:
    """The version as saved, or with the values and statuses still being typed."""
    today = clock.today()
    declared = dict(session.execute(select(VersionAvoidStatus.avoid_item_id, VersionAvoidStatus.status)
                                    .where(VersionAvoidStatus.version_id == version.version_id)).all())
    declared.update(statuses or {})
    items = session.scalars(select(AvoidItem).order_by(AvoidItem.avoid_item_id))
    photos = []
    for image in session.scalars(select(VersionImage).where(VersionImage.version_id == version.version_id).order_by(VersionImage.image_id)).all():
        fields = session.execute(select(OcrField.field_name, OcrField.read_value, OcrField.confidence)
                                 .where(OcrField.image_id == image.image_id, OcrField.read_value.is_not(None))).all()
        photos.append(Photo(image.face, image.ocr_text, [(f, v, float(c or 0)) for f, v, c in fields]))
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
        avoid=[Avoid(i.avoid_item_id, i.item_name, i.is_animal_product, i.is_mandatory, declared.get(i.avoid_item_id))
               for i in items if i.is_active],
        photos=photos, needs=needs, expired_papers=list(expired.values()),
        batches=[Lot(b.batch_id, b.batch_code, b.expiry_date, b.quantity_on_hand)
                 for b in session.scalars(select(Batch).where(Batch.product_id == product.product_id).order_by(Batch.batch_id))],
        category=session.get(Category, product.category_id).category_name,
        categories=tuple(session.scalars(select(Category.category_name))),
        category_granted=rules.category_granted(session, product.seller_id, product.category_id),
        selling_status=session.get(Seller, product.seller_id).selling_status,
        price=int(product.current_price), usual_price=_usual_price(session, product), today=today,
        can_submit=version.review_status not in (ReviewStatus.APPROVED.value, ReviewStatus.SUPERSEDED.value))


def version_issues(session: Session, version: ProductVersion, product: Product, values: dict[str, str | None] | None = None,
                   statuses: dict[int, str] | None = None) -> list[Issue]:
    return run(snapshot(session, version, product, values, statuses))
