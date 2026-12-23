"""Write the photo credits from docs/demo-data/product_photos.json (the only place to edit them):
frontend/public/img/products/CREDITS.md and frontend/src/constants/photoCredits.json (page /nguon-anh).

    .venv\\Scripts\\python scripts\\build_photo_credits.py
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHOTOS = ROOT / "docs" / "demo-data" / "product_photos.json"
MARKDOWN = ROOT / "frontend" / "public" / "img" / "products" / "CREDITS.md"
PAGE_DATA = ROOT / "frontend" / "src" / "constants" / "photoCredits.json"
PEXELS = {"licence": "Pexels", "licence_url": "https://www.pexels.com/license/"}


def credits(rows: list[dict]) -> list[dict]:
    return [{"key": r["key"], "name": r["name"], "page": r["page"], "author": r.get("author"),
             "licence": r.get("licence", PEXELS["licence"]), "licence_url": r.get("licence_url", PEXELS["licence_url"]),
             "changes": r.get("changes"), "note": r.get("note")} for r in rows]


def markdown(rows: list[dict]) -> str:
    out = ["# Nguồn ảnh sản phẩm demo", "",
           f"Ảnh minh họa cho {len(rows)} sản phẩm demo. Trừ khi ghi khác, ảnh lấy từ [Pexels]({PEXELS['licence_url']}) "
           "(dùng miễn phí, không bắt buộc ghi nguồn; chúng tôi vẫn ghi nguồn).",
           "Tệp này do `scripts/build_photo_credits.py` tạo từ `docs/demo-data/product_photos.json`; hãy sửa ở đó. "
           "Trên web: trang `/nguon-anh` (liên kết \"Nguồn ảnh\" ở chân trang).", "",
           "| Mã | Sản phẩm | Nguồn | Tác giả | Giấy phép | Ghi chú |", "|---|---|---|---|---|---|"]
    for r in rows:
        note = "; ".join(x for x in (r["changes"], r["note"]) if x)
        out.append(f"| {r['key']} | {r['name']} | {r['page']} | {r['author'] or ''} | [{r['licence']}]({r['licence_url']}) | {note} |")
    return "\n".join(out) + "\n"


def main() -> None:
    rows = credits(json.loads(PHOTOS.read_text(encoding="utf-8")))
    MARKDOWN.write_text(markdown(rows), encoding="utf-8", newline="\n")
    PAGE_DATA.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(rows)} credits")


if __name__ == "__main__":
    main()
