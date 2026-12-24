"""Pack the demo dataset for someone outside the project: var/export/san-chay-dataset.zip.

    .venv\\Scripts\\python -m scripts.export_dataset

Catalogue (JSON, CSV, Excel), product photos with credits, labels, simulated papers with manifest, blog posts, test
cases, a Vietnamese README and a data dictionary. Read from docs/demo-data only: no account, password or database."""

import csv
import io
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "demo-data"
TARGET = ROOT / "var" / "export" / "san-chay-dataset.zip"
STAMP = (2026, 12, 21, 0, 0, 0)  # fixed, so the same data gives the same zip

PRODUCT_COLUMNS = {
    "key": "Mã sản phẩm trong bộ dữ liệu (p01–p42)", "seller": "Mã nhà bán (bảng nha_ban)", "category": "Ngành hàng",
    "product_name": "Tên sản phẩm trên nhãn", "brand": "Thương hiệu (giả)", "manufacturer": "Nhà sản xuất (giả)", "origin": "Xuất xứ",
    "barcode": "Mã vạch EAN-13, dải 2xx dùng nội bộ, không trùng hàng thật", "pack_size": "Quy cách đóng gói",
    "ingredients_text": "Thành phần đúng như trên nhãn", "warnings_text": "Cảnh báo dị ứng trên nhãn (trống nếu không có)",
    "storage_instructions": "Hướng dẫn bảo quản", "diet_type": "VEGAN = thuần chay; VEGETARIAN = chay, có thể có trứng, sữa, mật ong",
    "price_vnd": "Giá bán, đồng", "documents": "Các loại giấy tờ kèm theo, cách nhau bằng dấu |",
    "photo": "Ảnh minh họa trong thư mục anh-san-pham", "expected_review": "Kết quả duyệt mong đợi"}
AVOID_NOTE = "PRESENT = có; MAY_CONTAIN = có thể chứa; ABSENT = không có; UNKNOWN = chưa rõ"
SELLER_COLUMNS = {
    "key": "Mã nhà bán", "shop_name": "Tên cửa hàng", "legal_name": "Tên pháp lý (giả)", "tax_code": "Mã số thuế giả (99000000xx)",
    "business_type": "HOUSEHOLD = hộ kinh doanh; ENTERPRISE = doanh nghiệp", "representative_name": "Người đại diện (giả)",
    "address": "Địa chỉ", "scopes": "Ngành hàng được bán, cách nhau bằng dấu |", "target_status": "Trạng thái sau khi nạp demo"}
BATCH_COLUMNS = {"product": "Mã sản phẩm", "batch_code": "Mã lô", "expiry_in_days": "Hạn dùng, tính theo số ngày kể từ ngày nạp dữ liệu",
                 "quantity": "Số lượng"}
MANIFEST_COLUMNS = {
    "file": "Đường dẫn tệp trong thư mục giay-to", "type": "Loại giấy tờ (11 loại)", "owner": "Mã nhà bán hoặc sản phẩm", "number": "Số giấy (giả, bắt đầu bằng MP-)",
    "issuer": "Nơi cấp (mô phỏng)", "issue_date": "Ngày cấp", "expiry_date": "Ngày hết hạn (trống nếu không có)",
    "expected_result": "VALID = hợp lệ; INVALID = không hợp lệ; EXPIRED = hết hạn; REFUSED_BY_UPLOAD = hệ thống không nhận tệp", "reason": "Lý do"}


def tables() -> dict[str, tuple[dict[str, str], list[dict]]]:
    """Sheet name -> (column -> meaning, rows)."""
    catalog = json.loads((DATA / "demo_catalog.json").read_text(encoding="utf-8"))
    photos = {p["key"]: Path(p["file"]).name for p in json.loads((DATA / "product_photos.json").read_text(encoding="utf-8"))}
    products = [{**{c: p.get(c) for c in PRODUCT_COLUMNS}, "documents": "|".join(p["documents"]), "photo": photos.get(p["key"]),
                 **p["avoid_status"]} for p in catalog["products"]]
    sellers = [{**{c: s.get(c) for c in SELLER_COLUMNS}, "scopes": "|".join(s["scopes"])} for s in catalog["sellers"]]
    batches = [{"product": p["key"], **{c: b[c] for c in list(BATCH_COLUMNS)[1:]}} for p in catalog["products"] for b in p["batches"]]
    return {"san_pham": ({**PRODUCT_COLUMNS, **{a: f"{a}: {AVOID_NOTE}" for a in catalog["avoid_items"]}}, products),
            "nha_ban": (SELLER_COLUMNS, sellers), "lo_hang": (BATCH_COLUMNS, batches)}


def as_csv(columns: dict[str, str], rows: list[dict]) -> bytes:
    out = io.StringIO()
    writer = csv.DictWriter(out, list(columns), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8-sig")  # BOM: Excel opens the Vietnamese text correctly


def as_excel(data: dict[str, tuple[dict[str, str], list[dict]]]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    book = Workbook()
    book.remove(book.active)
    for name, (columns, rows) in data.items():
        sheet = book.create_sheet(name)
        sheet.append(list(columns))
        for row in rows:
            sheet.append([row[c] for c in columns])
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for column in sheet.columns:
            longest = max(len(str(c.value or "")) for c in column)
            sheet.column_dimensions[column[0].column_letter].width = min(max(longest + 2, 10), 48)
            for cell in column[1:]:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        sheet.freeze_panes = "B2"
        sheet.auto_filter.ref = sheet.dimensions
    buf = io.BytesIO()
    book.save(buf)
    return buf.getvalue()


def dictionary(data) -> str:
    lines = ["# Từ điển dữ liệu", "", "Tất cả là dữ liệu mô phỏng.", ""]
    for title, columns in [*((f"danh-muc/{n}.csv, trang `{n}` trong san-chay.xlsx", c) for n, (c, _) in data.items()),
                           ("giay-to/manifest.csv", MANIFEST_COLUMNS)]:
        lines += [f"## {title}", "", "| Cột | Ý nghĩa |", "|---|---|", *(f"| {c} | {m} |" for c, m in columns.items()), ""]
    return "\n".join(lines)


def readme(counts: dict[str, int]) -> str:
    return f"""# Bộ dữ liệu Sàn Chay (mô phỏng)

Dữ liệu cho sàn thương mại điện tử thực phẩm chay, bài tập môn Hệ thống thông tin (UEH). **Tất cả là dữ liệu mô phỏng**:
nhà bán, thương hiệu, nhà sản xuất, mã số thuế, mã vạch dải 2xx và mọi giấy tờ đều là giả, không có giá trị pháp lý.
Thành phần là thành phần điển hình của loại sản phẩm, không chép từ nhãn thật.

| Thư mục | Nội dung | Số tệp |
|---|---|---|
| `danh-muc/` | 42 sản phẩm, 5 nhà bán và các lô hàng: JSON, CSV, Excel | {counts['danh-muc']} |
| `anh-san-pham/` | Ảnh minh họa của 42 sản phẩm và nguồn ảnh (`CREDITS.md`) | {counts['anh-san-pham']} |
| `nhan-san-pham/` | Nhãn mặt trước và mặt thành phần của 42 sản phẩm (có mã vạch quét được) | {counts['nhan-san-pham']} |
| `nhan-thu-ocr/` | 10 sản phẩm mới để thử quét nhãn, có bản nghiêng, mờ, tối và đáp án | {counts['nhan-thu-ocr']} |
| `giay-to/` | Giấy tờ mô phỏng đủ 11 loại (PDF và PNG), `manifest.csv`, ca kiểm thử `TEST_CASES.md` | {counts['giay-to']} |
| `bai-viet/` | 8 bài viết công thức nấu ăn, dạng JSON | {counts['bai-viet']} |

Ý nghĩa từng cột: `TU-DIEN-DU-LIEU.md`.

**Giấy phép ảnh.** Phần lớn ảnh từ Pexels. Ảnh `p39.jpg` theo CC BY-SA 3.0 (tác giả Serenity, Wikimedia Commons, đã cắt):
khi dùng lại phải ghi tác giả, giấy phép và giữ nguyên giấy phép đó. Xem `anh-san-pham/CREDITS.md`.

**Ngày tháng.** Giấy tờ dùng ngày cố định; bản "hợp lệ" còn hạn hết năm 2027. Hạn của lô hàng tính theo số ngày kể từ
ngày nạp dữ liệu. Bộ dữ liệu không chứa tài khoản, mật khẩu hay bản sao cơ sở dữ liệu.
"""


def build(target: Path = TARGET) -> dict[str, int]:
    data = tables()
    entries: dict[str, bytes] = {"danh-muc/san-chay.json": json.dumps({n: rows for n, (_, rows) in data.items()}, ensure_ascii=False, indent=1).encode(),
                                 "danh-muc/san-chay.xlsx": as_excel(data), "bai-viet/blog_posts.json": (DATA / "blog_posts.json").read_bytes()}
    for name, (columns, rows) in data.items():
        entries[f"danh-muc/{name}.csv"] = as_csv(columns, rows)
    for folder, source in (("anh-san-pham", ROOT / "frontend" / "public" / "img" / "products"), ("nhan-san-pham", DATA / "labels"),
                           ("nhan-thu-ocr", DATA / "ocr-labels"), ("giay-to", DATA / "documents")):
        for file in sorted(f for f in source.rglob("*") if f.is_file()):
            entries[f"{folder}/{file.relative_to(source).as_posix()}"] = file.read_bytes()
    counts = {f: sum(name.startswith(f + "/") for name in entries) for f in
              ("danh-muc", "anh-san-pham", "nhan-san-pham", "nhan-thu-ocr", "giay-to", "bai-viet")}
    entries["README.md"] = readme(counts).encode()
    entries["TU-DIEN-DU-LIEU.md"] = dictionary(data).encode()
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w") as z:
        for name, content in sorted(entries.items()):
            stored = name.endswith((".png", ".jpg", ".pdf", ".xlsx", ".gif"))
            info = zipfile.ZipInfo(f"san-chay-dataset/{name}", STAMP)
            info.compress_type = zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
            z.writestr(info, content)
    return {**counts, "total": len(entries)}


def main() -> int:
    counts = build()
    print(f"{TARGET.relative_to(ROOT)}: {counts['total']} tệp, {TARGET.stat().st_size / 2**20:.0f} MB")
    print(", ".join(f"{k} {v}" for k, v in counts.items() if k != "total"))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
