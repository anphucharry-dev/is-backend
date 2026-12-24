"""Simulated paperwork for the demo sellers and products (docs/demo-data/documents). Nothing here is a real document.

    .venv\\Scripts\\python -m scripts.demo_documents                       write every PDF, PNG and manifest.csv again
    .venv\\Scripts\\python -m scripts.demo_documents --near-expiry 10      only the "about to expire" certificate,
                                                                       expiring 10 days from today (var/demo-documents)
    .venv\\Scripts\\python -m scripts.demo_documents --oversize            a file above the upload limit (var/demo-documents)

The same code serves scripts/load_demo_data.py, which renders the papers with dates counted from the day it runs, so
what is printed on a file always equals the number, issuer and dates sent to the API. The committed files use fixed
dates (FIXED_DAY). Every page carries the watermark and the footer below, no emblem, seal, signature or logo.
Fields follow the forms listed in docs/demo-data/documents/README.md."""

import argparse
import csv
import functools
import io
import json
import random
import struct
import sys
import zlib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "demo-data"
OUT = DATA / "documents"
LOCAL_OUT = ROOT / "var" / "demo-documents"
FIXED_DAY = date(2026, 12, 21)
VALID_THROUGH = date(2027, 12, 31)
WATERMARK = "DỮ LIỆU MÔ PHỎNG"
FOOTER = "Không có giá trị pháp lý"
SEED = 20261224

HOUSEHOLD = "Giấy chứng nhận đăng ký hộ kinh doanh"
ENTERPRISE = "Giấy chứng nhận đăng ký doanh nghiệp"
ATTP = "Giấy chứng nhận cơ sở đủ điều kiện ATTP"
DECLARATION = "Bản tự công bố sản phẩm"
RECEIPT = "Giấy tiếp nhận đăng ký bản công bố"
TEST_REPORT = "Phiếu kết quả kiểm nghiệm"
INVOICE = "Hóa đơn / chứng từ nguồn hàng"
AUTHORISATION = "Giấy ủy quyền phân phối"
VEGAN = "Chứng nhận chay / thuần chay"
HALAL = "Chứng nhận Halal"
FSSC = "Chứng nhận FSSC 22000"
SLUG = {HOUSEHOLD: "dang-ky-ho-kinh-doanh", ENTERPRISE: "dang-ky-doanh-nghiep", ATTP: "attp", DECLARATION: "tu-cong-bo",
        RECEIPT: "tiep-nhan-cong-bo", TEST_REPORT: "kiem-nghiem", INVOICE: "hoa-don-nguon-hang", AUTHORISATION: "uy-quyen",
        VEGAN: "chung-nhan-chay", HALAL: "halal", FSSC: "fssc-22000"}
CODE = {HOUSEHOLD: "HKD", ENTERPRISE: "DN", ATTP: "ATTP", DECLARATION: "TCB", RECEIPT: "DKSP", TEST_REPORT: "KN", INVOICE: "HD",
        AUTHORISATION: "UQ", VEGAN: "CHAY", HALAL: "HALAL", FSSC: "FSSC"}
HAS_EXPIRY = {ATTP, TEST_REPORT, AUTHORISATION, VEGAN, HALAL, FSSC}

# Two sellers that are NOT loaded: register them by hand (TEST_CASES.md).
HAND_SELLERS = [
    {"key": "moclan", "shop_name": "Tiệm Chay Mộc Lan", "email": "moclan@demo.example.com", "phone": "0900000011",
     "legal_name": "Hộ kinh doanh Tiệm Chay Mộc Lan", "tax_code": "9900000011", "business_type": "HOUSEHOLD",
     "representative_name": "Đỗ Thị Mộc Lan", "representative_id_no": "000000000011",
     "address": "27 Đường Mô Phỏng 3, P. An Bình, TP. Cần Thơ",
     "attp_exempt_basis": "Kinh doanh thực phẩm bao gói sẵn, bảo quản ở điều kiện thường (căn cứ mô phỏng)",
     "scopes": ["Gia vị và nước chấm", "Thực phẩm ăn liền", "Đạm thực vật và thực phẩm khô", "Bánh và đồ ăn vặt"]},
    {"key": "sontra", "shop_name": "Sơn Trà Vegan", "email": "sontra@demo.example.com", "phone": "0900000012",
     "legal_name": "Công ty TNHH Thực phẩm Chay Sơn Trà (mô phỏng)", "tax_code": "9900000012", "business_type": "ENTERPRISE",
     "representative_name": "Huỳnh Quốc Sơn", "representative_id_no": "000000000012",
     "address": "Lô M7, Khu Mô Phỏng Hòa Khánh, TP. Đà Nẵng", "attp_exempt_basis": None,
     "scopes": ["Đồ hộp", "Đồ uống", "Đạm thực vật và thực phẩm khô"]},
]

# Test cases that end in an approval need a tax code of their own: a tax code belongs to one approved shop only.
CASE_SELLERS = [
    {**HAND_SELLERS[base], "key": key, "shop_name": f"{HAND_SELLERS[base]['shop_name']} {key.upper()}",
     "email": HAND_SELLERS[base]["email"].replace("@", f".{key}@"), "legal_name": legal, "tax_code": tax}
    for base, key, legal, tax in ((1, "tc06", "Công ty TNHH Thực phẩm Chay Sơn Trà Sáu (mô phỏng)", "9900000016"),
                                  (0, "tc13", "Hộ kinh doanh Tiệm Chay Mộc Lan Mười Ba", "9900000023"),
                                  (0, "tc14", "Hộ kinh doanh Tiệm Chay Mộc Lan Mười Bốn", "9900000024"))]


@dataclass
class Paper:
    """One simulated document: the metadata typed in the form, and what is printed on the page."""
    type_name: str
    owner: str  # seller or product key
    number: str
    issuer: str
    issue_date: date
    expiry_date: date | None
    title: str
    body: list = field(default_factory=list)  # ("h", text) | ("f", label, value) | ("p", text) | ("t", header, rows, widths)
    subtitle: str = ""
    expected: str = "VALID"
    reason: str = "Đủ thông tin, khớp hồ sơ, còn hạn"
    variant: str = ""

    @property
    def stem(self) -> str:
        return "_".join(x for x in (self.owner, SLUG[self.type_name], self.variant) if x)


@functools.lru_cache(maxsize=1)
def catalog() -> dict:
    return json.loads((DATA / "demo_catalog.json").read_text(encoding="utf-8"))


@functools.lru_cache(maxsize=1)
def hand_products() -> list[dict]:
    return json.loads((DATA / "ocr-labels" / "products.json").read_text(encoding="utf-8"))


def sellers() -> dict[str, dict]:
    return {s["key"]: s for s in [*catalog()["sellers"], *HAND_SELLERS, *CASE_SELLERS]}


def products() -> dict[str, dict]:
    return {p["key"]: p for p in [*catalog()["products"], *hand_products()]}


def vn(d: date) -> str:
    return f"{d:%d/%m/%Y}"


def long_date(d: date) -> str:
    return f"ngày {d.day:02d} tháng {d.month:02d} năm {d.year}"


def _number(type_name: str, key: str, day: date) -> str:
    return f"MP-{CODE[type_name]}-{key.upper()}-{day.year}"


# --- what each paper says (field names: see README.md, "Nguồn biểu mẫu") -------------------------------------------------

def seller_paper(type_name: str, s: dict, issue: date, expiry: date | None) -> Paper:
    n = _number(type_name, s["key"], issue)
    contact = [("f", "Điện thoại", s["phone"]), ("f", "Thư điện tử", s["email"])]
    if type_name == HOUSEHOLD:
        return Paper(type_name, s["key"], n, "Cơ quan đăng ký kinh doanh cấp xã (mô phỏng)", issue, None,
                     "GIẤY CHỨNG NHẬN ĐĂNG KÝ HỘ KINH DOANH", [
                         ("f", "Mã số hộ kinh doanh", s["tax_code"]), ("f", "Đăng ký lần đầu", long_date(issue)),
                         ("f", "1. Tên hộ kinh doanh viết bằng tiếng Việt", s["legal_name"].upper()),
                         ("f", "Tên cửa hàng trên sàn", s["shop_name"]),
                         ("f", "2. Trụ sở của hộ kinh doanh", s["address"]), *contact, ("h", "3. Ngành, nghề kinh doanh"),
                         ("t", ["STT", "Tên ngành", "Mã ngành"], [[str(i), f"Bán lẻ thực phẩm chay bao gói sẵn: {c}", f"MP-{i:02d}"]
                                                                 for i, c in enumerate(s["scopes"], 1)], [0.1, 0.7, 0.2]),
                         ("f", "4. Vốn kinh doanh", "100.000.000 đồng (số liệu mô phỏng)"),
                         ("f", "5. Chủ thể thành lập hộ kinh doanh", "Cá nhân"), ("h", "6. Thông tin về chủ hộ kinh doanh"),
                         ("f", "Họ và tên", s["representative_name"].upper()),
                         ("f", "Số định danh cá nhân", f"{s['representative_id_no']} (số giả)"), ("f", "Quốc tịch", "Việt Nam"),
                         ("f", "Nơi ở hiện tại", s["address"])])
    if type_name == ENTERPRISE:
        return Paper(type_name, s["key"], n, "Cơ quan đăng ký kinh doanh cấp tỉnh (mô phỏng)", issue, None,
                     "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP", [
                         ("f", "Mã số doanh nghiệp", s["tax_code"]), ("f", "Đăng ký lần đầu", long_date(issue)),
                         ("f", "1. Tên công ty viết bằng tiếng Việt", s["legal_name"].upper()),
                         ("f", "Tên cửa hàng trên sàn", s["shop_name"]), ("f", "2. Địa chỉ trụ sở chính", s["address"]), *contact,
                         ("f", "3. Vốn điều lệ", "1.000.000.000 đồng (Một tỷ đồng, số liệu mô phỏng)"),
                         ("h", "4. Thông tin về chủ sở hữu"), ("f", "Họ, chữ đệm và tên", s["representative_name"].upper()),
                         ("f", "Quốc tịch", "Việt Nam"), ("f", "Số định danh cá nhân", f"{s['representative_id_no']} (số giả)"),
                         ("f", "Địa chỉ liên lạc", s["address"]), ("h", "5. Người đại diện theo pháp luật của công ty"),
                         ("f", "Họ, chữ đệm và tên", s["representative_name"].upper()), ("f", "Chức danh", "Giám đốc"),
                         ("f", "Số định danh cá nhân", f"{s['representative_id_no']} (số giả)"),
                         ("f", "Địa chỉ liên lạc", s["address"])], subtitle="CÔNG TY TRÁCH NHIỆM HỮU HẠN MỘT THÀNH VIÊN")
    if type_name == ATTP:
        return Paper(type_name, s["key"], n, "Cơ quan quản lý an toàn thực phẩm (mô phỏng)", issue, expiry,
                     "GIẤY CHỨNG NHẬN CƠ SỞ ĐỦ ĐIỀU KIỆN AN TOÀN THỰC PHẨM", [
                         ("f", "Cơ sở", s["legal_name"]), ("f", "Loại hình sản xuất", "; ".join(s["scopes"]) + " (thực phẩm chay)"),
                         ("f", "Chủ cơ sở", s["representative_name"]), ("f", "Mã số thuế", s["tax_code"]),
                         ("f", "Địa chỉ sản xuất", s["address"]), ("f", "Điện thoại", s["phone"]),
                         ("h", "ĐỦ ĐIỀU KIỆN AN TOÀN THỰC PHẨM THEO QUY ĐỊNH (nội dung mô phỏng)"),
                         ("f", "Số cấp", n), ("f", "Ngày cấp", long_date(issue)),
                         ("f", "Giấy chứng nhận có hiệu lực đến ngày", vn(expiry))])
    raise KeyError(type_name)


_INDICATORS = [("Tổng số vi sinh vật hiếu khí", "CFU/g", 10_000, 900), ("Coliforms", "CFU/g", 10, 0), ("E. coli", "MPN/g", 3, 0),
               ("Salmonella", "/25 g", 0, 0), ("Nấm men, nấm mốc", "CFU/g", 100, 30), ("Chì (Pb)", "mg/kg", 0.2, 0.05),
               ("Cadimi (Cd)", "mg/kg", 0.1, 0.02)]


def product_paper(type_name: str, p: dict, issue: date, expiry: date | None) -> Paper:
    s = sellers()[p["seller"]]
    n = _number(type_name, p["key"], issue)
    lot = p["batches"][0]["batch_code"] if p.get("batches") else p["batch_code"]
    who = [("f", "Tên tổ chức, cá nhân", s["legal_name"]), ("f", "Địa chỉ", s["address"]), ("f", "Mã số thuế", s["tax_code"])]
    what = [("f", "Tên sản phẩm", p["product_name"]), ("f", "Nhãn hiệu", p["brand"]), ("f", "Quy cách đóng gói", p["pack_size"]),
            ("f", "Mã vạch", f"{p['barcode']} (dải 2xx nội bộ)")]
    maker = ("f", "Cơ sở sản xuất, nước xuất xứ", f"{p['manufacturer']}, {p['origin']}")
    until = [("f", "Có giá trị đến ngày", vn(expiry))] if expiry else []

    def paper(issuer, title, body, subtitle=""):
        return Paper(type_name, p["key"], n, issuer, issue, expiry, title, body, subtitle)

    if type_name == DECLARATION:
        attp = [("f", "Số Giấy chứng nhận cơ sở đủ điều kiện ATTP", f"MP-ATTP-{s['key'].upper()} (mô phỏng)")] \
            if s["business_type"] == "ENTERPRISE" else [("f", "Giấy chứng nhận cơ sở đủ điều kiện ATTP", "Không thuộc diện phải cấp (căn cứ mô phỏng)")]
        warnings = [("f", "Cảnh báo trên nhãn", p["warnings_text"])] if p.get("warnings_text") else []
        return paper(f"{s['legal_name']}", "BẢN TỰ CÔNG BỐ SẢN PHẨM", [
            ("f", "Số", f"{n}/{s['key'].upper()}/{issue.year}"), ("h", "I. Thông tin về tổ chức, cá nhân tự công bố sản phẩm"), *who,
            ("f", "Điện thoại", s["phone"]), ("f", "E-mail", s["email"]), *attp, ("h", "II. Thông tin về sản phẩm"),
            ("f", "1. Tên sản phẩm", p["product_name"]), ("f", "2. Thành phần", p["ingredients_text"]), *warnings,
            ("f", "3. Thời hạn sử dụng sản phẩm", "12 tháng kể từ ngày sản xuất (mô phỏng)"),
            ("f", "4. Quy cách đóng gói và chất liệu bao bì", f"{p['pack_size']}; bao bì dùng cho thực phẩm (mô phỏng)"),
            ("f", "5. Tên và địa chỉ cơ sở sản xuất", f"{p['manufacturer']}, {s['address']}"),
            ("h", "III. Mẫu nhãn sản phẩm"), ("p", f"Nhãn đính kèm: {p['key']} (docs/demo-data)"),
            ("h", "IV. Yêu cầu về an toàn thực phẩm"),
            ("p", f"Tiêu chuẩn cơ sở mô phỏng MP-TCCS-{p['key'].upper()}. Tài liệu chỉ dùng để trình diễn phần mềm."),
            ("p", f"Lập {long_date(issue)}")])
    if type_name == TEST_REPORT:
        rng = random.Random(f"{SEED}-{p['key']}")
        rows = []
        for i, (name, unit, limit, typical) in enumerate(_INDICATORS, 1):
            if not typical:
                result = "Không phát hiện"
            elif isinstance(limit, float):
                result = f"{typical * rng.uniform(0.3, 1):.3f}".replace(".", ",")
            else:
                result = str(round(typical * rng.uniform(0.2, 1), -1) or 10).split(".")[0]
            rows.append([str(i), name, unit, result, f"≤ {limit}".replace(".", ",") if limit else "Không được có", "Đạt"])
        return paper("Phòng kiểm nghiệm MP-LAB (mô phỏng)", "PHIẾU KẾT QUẢ KIỂM NGHIỆM", [
            ("f", "Số phiếu", n), ("f", "Khách hàng gửi mẫu", s["legal_name"]), ("f", "Địa chỉ", s["address"]),
            ("f", "Tên mẫu", p["product_name"]), *what[1:], ("f", "Thành phần theo nhãn", p["ingredients_text"]), maker, ("f", "Số lô", lot),
            ("f", "Ngày nhận mẫu", vn(issue - timedelta(days=7))), ("f", "Ngày trả kết quả", vn(issue)),
            ("h", "Kết quả (số liệu và giới hạn đều là mô phỏng)"),
            ("t", ["STT", "Chỉ tiêu", "Đơn vị", "Kết quả", "Giới hạn", "Kết luận"], rows, [0.07, 0.33, 0.12, 0.2, 0.16, 0.12]), *until])
    if type_name == RECEIPT:
        return paper("Cơ quan tiếp nhận đăng ký bản công bố (mô phỏng)", "GIẤY TIẾP NHẬN ĐĂNG KÝ BẢN CÔNG BỐ SẢN PHẨM", [
            ("f", "Số", f"{n}/ĐKSP"), ("p", "Xác nhận (mô phỏng) đã nhận Bản công bố sản phẩm của:"), *who, ("f", "Điện thoại", s["phone"]),
            ("f", "Cho sản phẩm", p["product_name"]), ("f", "Thành phần", p["ingredients_text"]), *what[2:], maker,
            ("f", "Phù hợp tiêu chuẩn", f"MP-TCCS-{p['key'].upper()} (mô phỏng)"), ("f", "Ngày cấp", long_date(issue))])
    if type_name == INVOICE:
        quantity, price = 200, round(p["price_vnd"] * 0.6, -3)
        money = lambda v: f"{int(v):,}".replace(",", ".")  # noqa: E731
        return paper(f"{p['manufacturer']}", "HÓA ĐƠN / CHỨNG TỪ NGUỒN HÀNG", [
            ("f", "Số chứng từ", n), ("f", "Ngày lập", long_date(issue)), ("f", "Bên bán", p["manufacturer"]), ("f", "Bên mua", s["legal_name"]),
            ("f", "Mã số thuế bên mua", s["tax_code"]), ("f", "Địa chỉ bên mua", s["address"]), ("h", "Hàng hóa"),
            ("t", ["Tên hàng", "Quy cách", "Lô", "SL", "Đơn giá (đ)", "Thành tiền (đ)"],
             [[p["product_name"], p["pack_size"], lot, str(quantity), money(price), money(price * quantity)]], [0.32, 0.14, 0.16, 0.08, 0.14, 0.16]),
            ("f", "Tổng cộng", f"{money(price * quantity)} đồng (số liệu mô phỏng)")])
    if type_name == AUTHORISATION:
        return paper(f"{p['manufacturer']}", "GIẤY ỦY QUYỀN PHÂN PHỐI", [
            ("f", "Số", n), ("f", "Bên ủy quyền", p["manufacturer"]), ("f", "Bên được ủy quyền", s["legal_name"]),
            ("f", "Mã số thuế", s["tax_code"]), ("f", "Địa chỉ", s["address"]), ("h", "Sản phẩm được ủy quyền phân phối"), *what,
            ("f", "Phạm vi", "Bán lẻ trên Sàn Chay (trình diễn)"), ("f", "Ngày ký", long_date(issue)), *until])
    scheme = {VEGAN: ("Tổ chức chứng nhận chay MP-VEG (mô phỏng)", "GIẤY CHỨNG NHẬN SẢN PHẨM " + ("THUẦN CHAY" if p["diet_type"] == "VEGAN" else "CHAY"),
                      "Công thức không dùng nguyên liệu từ động vật (nội dung mô phỏng)"),
              HALAL: ("Tổ chức chứng nhận Halal MP-HAL (mô phỏng)", "GIẤY CHỨNG NHẬN HALAL", "Sản phẩm phù hợp yêu cầu Halal (nội dung mô phỏng)"),
              FSSC: ("Tổ chức chứng nhận MP-FS (mô phỏng)", "GIẤY CHỨNG NHẬN FSSC 22000",
                     "Hệ thống quản lý an toàn thực phẩm của cơ sở sản xuất (nội dung mô phỏng)")}[type_name]
    return paper(scheme[0], scheme[1], [("f", "Số chứng nhận", n), *who, *what, ("f", "Thành phần", p["ingredients_text"]), maker,
                                        ("f", "Phạm vi", scheme[2]), ("f", "Ngày cấp", long_date(issue)), *until])


def make(type_name: str, key: str, issue: date, expiry: date | None = None) -> Paper:
    if type_name in HAS_EXPIRY and expiry is None:
        raise ValueError(f"{type_name}: cần ngày hết hạn")
    if type_name in (HOUSEHOLD, ENTERPRISE, ATTP):
        return seller_paper(type_name, sellers()[key], issue, expiry)
    return product_paper(type_name, products()[key], issue, expiry if type_name in HAS_EXPIRY else None)


# --- drawing -------------------------------------------------------------------------------------------------------------

W, H, MARGIN = 1000, 1414, 80  # A4 at ~121 dpi: small files that OCR still reads
INK, FAINT = (25, 30, 40), (232, 214, 214)


@functools.lru_cache(maxsize=16)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    names = ("timesbd.ttf", "DejaVuSerif-Bold.ttf") if bold else ("times.ttf", "DejaVuSerif.ttf")
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    raise SystemExit("Cần phông Times New Roman (Windows) hoặc DejaVu Serif (Linux).")


def wrap(text: str, f: ImageFont.FreeTypeFont, width: float) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and f.getlength(trial) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return [*lines, line]


@functools.lru_cache(maxsize=1)
def _blank_page() -> Image.Image:
    page = Image.new("RGB", (W, H), "white")
    stamp = Image.new("L", (1300, 150), 0)
    ImageDraw.Draw(stamp).text((650, 75), WATERMARK, font=font(118, True), fill=255, anchor="mm")
    stamp = stamp.rotate(45, expand=True, resample=Image.Resampling.BICUBIC)
    for cx, cy in ((W // 2, H // 2), (W // 2 - 330, H // 2 - 420), (W // 2 + 330, H // 2 + 420)):
        page.paste(FAINT, (cx - stamp.width // 2, cy - stamp.height // 2), stamp)
    d = ImageDraw.Draw(page)
    d.rectangle((30, 30, W - 30, H - 30), outline=(150, 150, 150), width=2)
    d.line((MARGIN, H - 96, W - MARGIN, H - 96), fill=(150, 150, 150))
    d.text((W // 2, H - 68), f"{WATERMARK} · {FOOTER}", font=font(24, True), fill=(170, 30, 30), anchor="mm")
    return page


def draw(paper: Paper) -> Image.Image:
    page = _blank_page().copy()
    d = ImageDraw.Draw(page)
    inner = W - 2 * MARGIN
    y = 62
    for line in wrap(paper.issuer, font(22, True), inner * 0.52):
        d.text((MARGIN, y), line, font=font(22, True), fill=INK)
        y += 27
    d.text((W - MARGIN, 62), "Biểu mẫu mô phỏng", font=font(22), fill=INK, anchor="ra")
    d.text((W - MARGIN, 89), "Bài tập môn Hệ thống thông tin", font=font(20), fill=INK, anchor="ra")
    y = max(y, 130) + 22
    for text, size in ((paper.title, 32), (paper.subtitle, 25)):
        for line in wrap(text, font(size, True), inner) if text else []:
            d.text((W // 2, y), line, font=font(size, True), fill=INK, anchor="ma")
            y += size + 8
    d.text((W // 2, y), f"Số: {paper.number}", font=font(22), fill=INK, anchor="ma")
    y += 44
    body, bold = font(24), font(24, True)
    for block in paper.body:
        kind = block[0]
        if kind == "h":
            y += 6
            for line in wrap(block[1], bold, inner):
                d.text((MARGIN, y), line, font=bold, fill=INK)
                y += 32
        elif kind == "p":
            for line in wrap(block[1], body, inner):
                d.text((MARGIN, y), line, font=body, fill=INK)
                y += 32
        elif kind == "f":
            label = f"{block[1]}: "
            x = MARGIN + d.textlength(label, font=body)
            d.text((MARGIN, y), label, font=body, fill=INK)
            first, rest = wrap(block[2], bold, MARGIN + inner - x), []
            if len(first) > 1:
                rest = wrap(block[2][len(first[0]):], bold, inner - 24)
            d.text((x, y), first[0], font=bold, fill=INK)
            y += 32
            for line in rest:
                d.text((MARGIN + 24, y), line, font=bold, fill=INK)
                y += 32
        else:
            _, header, rows, widths = block
            small = font(20)
            for i, row in enumerate([header, *rows]):
                f = font(20, True) if i == 0 else small
                cells = [wrap(c, f, w * inner - 12) for c, w in zip(row, widths, strict=True)]
                height = max(len(c) for c in cells) * 25 + 10
                x = MARGIN
                for cell, w in zip(cells, widths, strict=True):
                    d.rectangle((x, y, x + w * inner, y + height), outline=(120, 120, 120))
                    for k, line in enumerate(cell):
                        d.text((x + 6, y + 5 + 25 * k), line, font=f, fill=INK)
                    x += w * inner
                y += height
            y += 10
    y += 22
    if y > H - 150:
        raise ValueError(f"{paper.stem}: nội dung dài quá một trang ({y})")
    d.text((W - MARGIN, y), "(Không ký tên, không đóng dấu: tài liệu mô phỏng)", font=font(20), fill=INK, anchor="ra")
    return page


@functools.lru_cache(maxsize=1)
def _palette() -> Image.Image:
    """16 fixed colours (white to ink, watermark, footer red): the same on every page, and quick to apply."""
    def mix(a, b, t):
        return tuple(round(x + (y - x) * t) for x, y in zip(a, b, strict=True))
    white, red = (255, 255, 255), (170, 30, 30)
    colours = [mix(white, INK, i / 7) for i in range(8)] + [mix(white, FAINT, 0.5), FAINT, mix(FAINT, INK, 0.33), mix(FAINT, INK, 0.66)]
    colours += [red, mix(white, red, 0.33), mix(white, red, 0.66), (150, 150, 150)]
    image = Image.new("P", (1, 1))
    image.putpalette([v for c in colours for v in c])
    return image


def _reduce(page: Image.Image) -> Image.Image:
    return page.quantize(palette=_palette(), dither=Image.Dither.NONE)


def png_bytes(page: Image.Image) -> bytes:
    buf = io.BytesIO()
    _reduce(page).save(buf, "PNG", optimize=True, bits=4)
    return buf.getvalue()


def pdf_bytes(page: Image.Image, title: str) -> bytes:
    """A one-page A4 PDF of the picture (palette image, Flate compressed). Written by hand so the bytes never change."""
    small = _reduce(page)
    palette = bytes(small.getpalette()[:48]).ljust(48, b"\0")
    data = zlib.compress(small.tobytes(), 6)
    content = b"q 595.28 0 0 841.89 0 0 cm /Im0 Do Q"
    info = "<FEFF" + title.encode("utf-16-be").hex().upper() + ">"
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595.28 841.89] /Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>",
               b"<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content),
               b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace [/Indexed /DeviceRGB 15 <%s>] /BitsPerComponent 8 "
               b"/Filter /FlateDecode /Length %d >>\nstream\n" % (small.width, small.height, palette.hex().encode(), len(data)) + data + b"\nendstream",
               f"<< /Title {info} >>".encode()]
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    for i, obj in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + obj + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets))
    out.write(b"trailer\n<< /Size %d /Root 1 0 R /Info 6 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    return out.getvalue()


@functools.lru_cache(maxsize=512)
def pdf_for(type_name: str, key: str, issue: date, expiry: date | None) -> tuple[Paper, bytes]:
    """The paper and its PDF, for the loader (cached: a second load in the same process does not draw again)."""
    paper = make(type_name, key, issue, expiry)
    return paper, pdf_bytes(draw(paper), f"{paper.title} - {WATERMARK}")


# --- the committed set ---------------------------------------------------------------------------------------------------

def standard_papers() -> list[Paper]:
    """Papers of the 5 demo sellers and 42 demo products, and of the two sellers to register by hand."""
    issue, papers = FIXED_DAY - timedelta(days=60), []
    for s in [*catalog()["sellers"], *HAND_SELLERS]:
        papers.append(make(HOUSEHOLD if s["business_type"] == "HOUSEHOLD" else ENTERPRISE, s["key"], issue))
        if s["key"] == "phoco":
            papers[-1].reason = "Dùng để bổ sung ở vòng 2 (vòng 1 cố ý không nộp)"
        if s["business_type"] == "ENTERPRISE":
            papers.append(make(ATTP, s["key"], issue, date(2029, 10, 21)))
            if s["key"] == "hatsen":
                papers[-1].reason += "; bản do loader nạp hết hạn sau 10 ngày kể từ ngày nạp"
    for p in catalog()["products"]:
        for type_name in dict.fromkeys([DECLARATION, TEST_REPORT, *p["documents"]]):
            papers.append(make(type_name, p["key"], issue, VALID_THROUGH if type_name in HAS_EXPIRY else None))
        if p["key"] == "p41":
            for paper in papers[-2:]:
                paper.expected, paper.reason = "INVALID", "Thành phần khai không có sữa, nhãn ghi bơ và bột sữa"
    return papers


def case_papers() -> list[Paper]:
    """Papers for TEST_CASES.md: products of the two hand-registered sellers, and papers that must be refused."""
    issue = FIXED_DAY - timedelta(days=30)
    papers = []
    for p in hand_products():
        papers.append(make(DECLARATION, p["key"], issue))
        papers.append(make(TEST_REPORT, p["key"], issue, VALID_THROUGH))
    by_key = {(p.owner, p.type_name): p for p in papers}
    by_key["q02", TEST_REPORT].reason = "Chỉ nộp ở lần bổ sung (ca thiếu phiếu kiểm nghiệm)"

    def case(paper: Paper, variant: str, expected: str, reason: str, **changes) -> Paper:
        for k, v in changes.items():
            setattr(paper, k, v)
        paper.variant, paper.expected, paper.reason = variant, expected, reason
        papers.append(paper)
        return paper

    case(make(ATTP, "sontra", date(2023, 6, 30), date(2026, 6, 30)), "het-han", "EXPIRED", "Hết hạn ngày 30/06/2026")
    case(make(ATTP, "tc06", date(2024, 1, 15), date(2027, 1, 15)), "sap-het-han", "VALID", "Còn hạn đến 15/01/2027: hợp lệ nhưng sắp hết hạn")
    papers.append(make(ENTERPRISE, "tc06", issue))
    papers += [make(HOUSEHOLD, key, issue) for key in ("tc13", "tc14")]
    home = sellers()["moclan"]
    case(seller_paper(HOUSEHOLD, {**home, "legal_name": "Hộ kinh doanh Tiệm Chay Hoa Mộc"}, issue, None), "sai-ten", "INVALID",
         "Tên trên giấy khác tên pháp lý trong hồ sơ")
    case(seller_paper(HOUSEHOLD, {**home, "tax_code": "9900000099"}, issue, None), "sai-ma-so-thue", "INVALID",
         "Mã số trên giấy khác mã số thuế trong hồ sơ")
    case(make(HOUSEHOLD, "moclan", issue), "mo-khong-doc-duoc", "INVALID", "Bản quét mờ, không đọc được")
    case(make(TEST_REPORT, "q03", date(2025, 5, 20), date(2026, 5, 20)), "het-han", "EXPIRED", "Phiếu hết hạn ngày 20/05/2026")
    q04 = products()["q04"]
    case(product_paper(DECLARATION, {**q04, "ingredients_text": "Nước, hạt sen (8%), sữa bột (3%), đường thốt nốt, muối"}, issue, None),
         "khac-thanh-phan", "INVALID", "Thành phần trên bản công bố khác nhãn: có sữa bột, thiếu hạnh nhân")
    return papers


def write(paper: Paper, folder: Path) -> list[Path]:
    page = draw(paper)
    if paper.variant.startswith("mo-"):  # the unreadable scan
        page = page.resize((W // 9, H // 9)).filter(ImageFilter.GaussianBlur(1)).resize((W, H))
    folder.mkdir(parents=True, exist_ok=True)
    files = [folder / f"{paper.stem}.pdf", folder / f"{paper.stem}.png"]
    files[0].write_bytes(pdf_bytes(page, f"{paper.title} - {WATERMARK}"))
    files[1].write_bytes(png_bytes(page))
    return files


MANIFEST = ["file", "type", "owner", "number", "issuer", "issue_date", "expiry_date", "expected_result", "reason"]


def write_all(out: Path = OUT) -> list[dict]:
    rows = []
    for folder, papers in (("sellers", [p for p in standard_papers() if p.owner in sellers()]),
                           ("products", [p for p in standard_papers() if p.owner in products()]), ("cases", case_papers())):
        for paper in papers:
            for file in write(paper, out / folder):
                rows.append(dict(zip(MANIFEST, [file.relative_to(out).as_posix(), paper.type_name, paper.owner, paper.number, paper.issuer,
                                                paper.issue_date.isoformat(), paper.expiry_date.isoformat() if paper.expiry_date else "",
                                                paper.expected, paper.reason], strict=True)))
    # An unsupported type: a valid GIF, a format the upload refuses.
    source = Image.open(out / "sellers" / "moclan_dang-ky-ho-kinh-doanh.png").convert("P").resize((W // 2, H // 2))
    source.save(out / "cases" / "moclan_dang-ky-ho-kinh-doanh_khong-ho-tro.gif")
    paper = make(HOUSEHOLD, "moclan", FIXED_DAY - timedelta(days=60))
    rows.append(dict(zip(MANIFEST, ["cases/moclan_dang-ky-ho-kinh-doanh_khong-ho-tro.gif", HOUSEHOLD, "moclan", paper.number, paper.issuer,
                                    paper.issue_date.isoformat(), "", "REFUSED_BY_UPLOAD", "GIF không thuộc PDF, JPG, PNG, WEBP"], strict=True)))
    with (out / "manifest.csv").open("w", encoding="utf-8-sig", newline="") as f:  # BOM: Excel shows Vietnamese correctly
        writer = csv.DictWriter(f, MANIFEST, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return rows


def oversize(folder: Path = LOCAL_OUT) -> Path:
    """A readable PNG slightly above the 10 MB upload limit (an extra private chunk); too big to commit."""
    folder.mkdir(parents=True, exist_ok=True)
    data = (OUT / "sellers" / "moclan_dang-ky-ho-kinh-doanh.png").read_bytes()
    filler = b"mpFl" + bytes(10 * 1024 * 1024 + 1000)
    chunk = struct.pack(">I", len(filler) - 4) + filler + struct.pack(">I", zlib.crc32(filler))
    target = folder / "moclan_dang-ky-ho-kinh-doanh_qua-dung-luong.png"
    target.write_bytes(data[:-12] + chunk + data[-12:])
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tạo giấy tờ mô phỏng.")
    parser.add_argument("--near-expiry", type=int, metavar="NGÀY", help="chỉ tạo giấy ATTP của ca TC06 hết hạn sau số ngày này, tính từ hôm nay")
    parser.add_argument("--oversize", action="store_true", help="chỉ tạo tệp vượt giới hạn 10 MB")
    args = parser.parse_args(argv)
    if args.near_expiry is not None:
        today = datetime.now().date()
        paper = make(ATTP, "tc06", today - timedelta(days=1000), today + timedelta(days=args.near_expiry))
        paper.variant = "sap-het-han"
        for file in write(paper, LOCAL_OUT):
            print(file)
        print(f"Số: {paper.number} | Ngày cấp: {vn(paper.issue_date)} | Hết hạn: {vn(paper.expiry_date)}")
        return 0
    if args.oversize:
        print(oversize())
        return 0
    rows = write_all()
    print(f"{len(rows)} tệp trong {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
