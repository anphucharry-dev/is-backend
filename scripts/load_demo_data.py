"""Load the simulated demo catalog (docs/demo-data) through the backend API only, in the order real
users act (docs/demo-data/README.md, Decision #35). Never writes to the database directly.

    set DEMO_MOD_EMAIL=...        an existing moderator (create it with python -m app.cli create-staff)
    set DEMO_MOD_PASSWORD=...
    set DEMO_SELLER_PASSWORD=...  used for every demo seller account
    set DEMO_BUYER_EMAIL=...      optional, with DEMO_BUYER_PASSWORD: a demo buyer who places sample COD orders;
    set DEMO_BUYER_PASSWORD=...   they are shipped and delivered through the API (needs DEMO_MODE=true on the server)
    .venv\\Scripts\\python -m scripts.load_demo_data --base-url http://localhost:8000

Prints a summary at the end. Exit code 0 = everything loaded (or already there), 1 = some step
failed, 2 = missing environment variables. Running it again skips sellers and products that exist."""

import argparse
import json
import os
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from scripts import demo_documents

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "docs" / "demo-data"


def product_photos(data_dir: Path) -> dict[str, Path]:
    """Display photo per product key (docs/demo-data/product_photos.json, files under frontend/public/img/products).
    Only photos that exist on disk: the ones left out (see CREDITS.md there) keep showing their FRONT label."""
    manifest = data_dir / "product_photos.json"
    if not manifest.exists():
        return {}
    rows = json.loads(manifest.read_text(encoding="utf-8"))
    return {r["key"]: ROOT / r["file"] for r in rows if (ROOT / r["file"]).exists()}
VN = timezone(timedelta(hours=7))
SOURCE = "Dữ liệu mô phỏng (demo)"
def recipe_markdown(post: dict) -> str:
    """Body of a demo recipe post (docs/demo-data/blog_posts.json). blog_post has no columns for time, tags or
    ingredients, so they are written as fixed Markdown lines that frontend/src/lib/recipePost.ts reads back."""
    lines = [f"_{post['subtitle']}_", "",
             f"- Thời gian: {post['cook_time']}", f"- Độ khó: {post['difficulty']}", f"- Khẩu phần: {post['servings']}",
             f"- Nhãn: {'; '.join(post['tags'])}", "",
             "## Vì sao hợp với người mới ăn chay?", "", post["why_beginner"], ""]
    if post.get("note"):
        lines += ["## Lưu ý", "", post["note"], ""]
    lines += ["## Nguyên liệu có trên Sàn Chay", ""]
    lines += [f"- {i['product_name']} — {i['quantity']} (mã vạch {i['barcode']}, mua {i['buy']})" for i in post["on_platform"]]
    lines += ["", "## Nguyên liệu tươi", "", *(f"- {x}" for x in post["fresh"]), "",
              "## Sơ chế", "", *(f"{n}. {x}" for n, x in enumerate(post["prep"], 1)), "",
              "## Các bước chế biến", ""]
    for step in post["steps"]:
        lines += [f"### {step['title']}", "", step["detail"], ""]
    lines += ["## Mẹo nhỏ", "", *(f"- {x}" for x in post["tips"]), "",
              "## Thành phẩm", "", post["result"], "", "## Bảo quản", "", post["storage"], "",
              "## Nguồn tham khảo", "", f"[{post['source_name']}]({post['source_url']})", ""]
    return "\n".join(lines)


ENV = ("DEMO_MOD_EMAIL", "DEMO_MOD_PASSWORD", "DEMO_SELLER_PASSWORD")
ORDER_ROUNDS = 3  # sample orders per buyer: delivered + received, delivered, still in progress
REVIEW_COMMENTS = ("Đóng gói kỹ, đúng như nhãn.", None, "Hạn dùng còn dài, giao đúng hẹn.")


class StepFailed(Exception):
    pass


@dataclass
class Summary:
    created: dict[str, int] = field(default_factory=dict)
    skipped: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)


def _ok(response, expected: int, step: str) -> dict:
    if response.status_code != expected:
        try:
            error = response.json().get("error", {})
            detail = f"{error.get('code')}: {error.get('message')} {error.get('details') or ''}".rstrip()
        except ValueError:
            detail = response.text[:200]
        raise StepFailed(f"{step}: HTTP {response.status_code} {detail}")
    return response.json() if response.content else {}


class Loader:
    def __init__(self, client, mod_email: str, mod_password: str, seller_password: str, data_dir: Path, out,
                 buyer: tuple[str, str] | None = None, today: date | None = None):
        self.c, self.seller_password, self.data_dir, self.out = client, seller_password, data_dir, out
        self.buyer = buyer
        self.shops: list[dict[str, str]] = []  # headers of every ACTIVE demo seller
        self.mod_email, self.mod_password = mod_email, mod_password
        self.created, self.skipped = Counter(), Counter()
        self.summary = Summary()
        self.today = today or datetime.now(VN).date()  # expiry dates of papers and batches are counted from here
        self.photos = product_photos(data_dir)

    # --- helpers -------------------------------------------------------------------------------
    def _login(self, kind: str, email: str, password: str) -> dict[str, str]:
        body = _ok(self.c.post(f"/auth/{kind}/login", json={"email": email, "password": password}), 200, f"đăng nhập {email}")
        return {"Authorization": f"Bearer {body['access_token']}"}

    def _reference(self) -> None:
        self.categories = {c["category_name"]: c["category_id"] for c in _ok(self.c.get("/categories"), 200, "danh mục")}
        self.doc_types = {t["type_name"]: t for t in _ok(self.c.get("/document-types"), 200, "loại giấy tờ")}
        self.avoid = {a["item_name"]: a["avoid_item_id"] for a in _ok(self.c.get("/avoid-items"), 200, "nguyên liệu cần tránh")}

    def _paper(self, type_name: str, key: str, expiry_in_days: int | None = None) -> tuple[dict, bytes]:
        """The simulated paper of this seller or product (scripts/demo_documents.py) with dates counted from today,
        and the form fields that say the same as the page."""
        t = self.doc_types[type_name]
        expiry = None
        if expiry_in_days is not None:
            expiry = self.today + timedelta(days=expiry_in_days)
        elif t["has_expiry"]:
            expiry = self.today + timedelta(days=365)
        paper, pdf = demo_documents.pdf_for(type_name, key, self.today - timedelta(days=60), expiry)
        return {"doc_type_id": t["doc_type_id"], "document_no": paper.number, "issuer": paper.issuer,
                "issue_date": paper.issue_date.isoformat(),
                "expiry_date": expiry.isoformat() if expiry else None, "review_due_date": None}, pdf

    def _check_valid(self, document_id: int) -> None:
        _ok(self.c.post(f"/staff/documents/{document_id}/check", headers=self.mod,
                        json={"result": "VALID", "verify_source": SOURCE}), 200, f"kiểm tra giấy tờ {document_id}")

    def _decide_version(self, version_id: int, decision: str, reason: str) -> None:
        _ok(self.c.post(f"/staff/product-versions/{version_id}/decision", headers=self.mod,
                        json={"decision": decision, "reason": reason}), 200, f"quyết định phiên bản {version_id}")

    # --- sellers (UC01) ------------------------------------------------------------------------
    def seller(self, s: dict) -> bool:
        """Register and review one seller. Returns True when the seller is ACTIVE."""
        papers = [self._paper(name, s["key"], days) for name, days in s["documents"]]
        documents = [{**fields, "file_index": i} for i, (fields, _) in enumerate(papers)]
        data = {"account": {"shop_name": s["shop_name"], "email": s["email"], "password": self.seller_password,
                            "phone": s["phone"], "pickup_address": s["address"]},
                "application": {"legal_name": s["legal_name"], "tax_code": s["tax_code"], "business_type": s["business_type"],
                                "business_address": s["address"], "representative_name": s["representative_name"],
                                "representative_id_no": s["representative_id_no"], "attp_exempt_basis": s["attp_exempt_basis"],
                                "category_ids": [self.categories[n] for n in s["scopes"]]},
                "documents": documents}
        files = [("files", (f"{s['key']}-{i}.pdf", pdf, "application/pdf")) for i, (_, pdf) in enumerate(papers)]
        r = self.c.post("/sellers/register", data={"data": json.dumps(data)}, files=files or None)
        if r.status_code == 409:
            self.skipped["sellers"] += 1
            return s["target_status"] == "ACTIVE"
        body = _ok(r, 201, f"đăng ký {s['key']}")
        self.created["sellers"] += 1
        application_id = body["application_id"]
        detail = _ok(self.c.get(f"/staff/seller-applications/{application_id}", headers=self.mod), 200, f"hồ sơ {s['key']}")
        for d in detail["documents"]:
            self._check_valid(d["document_id"])
        if s["target_status"] == "ACTIVE":
            scopes = [{"category_id": self.categories[n], "status": "GRANTED"} for n in s["scopes"]]
            decision = {"decision": "APPROVE", "reason": "Đủ hồ sơ (dữ liệu mô phỏng)", "scopes": scopes}
        else:
            decision = {"decision": "REQUEST_MORE", "reason": "Thiếu giấy chứng nhận đăng ký kinh doanh"}
            self.summary.notes.append(f"{s['key']}: hồ sơ ở NEED_MORE (kịch bản bổ sung giấy tờ)")
        _ok(self.c.post(f"/staff/seller-applications/{application_id}/decision", headers=self.mod, json=decision),
            200, f"quyết định hồ sơ {s['key']}")
        return s["target_status"] == "ACTIVE"

    # --- products (UC02, UC04) -----------------------------------------------------------------
    def _product_doc(self, h, type_name: str, key: str) -> int:
        fields, pdf = self._paper(type_name, key)
        r = self.c.post("/sellers/me/product-documents", headers=h, data={"data": json.dumps(fields)},
                        files={"file": (f"{key}-{demo_documents.SLUG[type_name]}.pdf", pdf, "application/pdf")})
        document_id = _ok(r, 201, f"tải giấy tờ {type_name}")["document_id"]
        self._check_valid(document_id)
        return document_id

    def _link_and_submit(self, h, version_id: int, document_ids: list[int], key: str) -> None:
        _ok(self.c.put(f"/sellers/me/versions/{version_id}/documents", headers=h, json={"document_ids": document_ids}),
            200, f"gắn giấy tờ {key}")
        _ok(self.c.post(f"/sellers/me/versions/{version_id}/submit", headers=h), 200, f"nộp {key}")

    def product(self, p: dict, h: dict[str, str], existing: set[str]) -> None:
        key = p["key"]
        if p["product_name"] in existing:
            self.skipped["products"] += 1
            return
        version = {k: p[k] for k in ("product_name", "brand", "manufacturer", "origin", "barcode", "pack_size", "ingredients_text",
                                     "warnings_text", "storage_instructions", "diet_type")}
        version["avoid_statuses"] = [{"avoid_item_id": self.avoid[n], "status": st} for n, st in p["avoid_status"].items()]
        body = _ok(self.c.post("/sellers/me/products", headers=h, json={
            "category_id": self.categories[p["category"]], "current_price": p["price_vnd"], "version": version}),
            201, f"tạo sản phẩm {key}")
        self.created["products"] += 1
        product_id, version_id = body["product_id"], body["latest_version"]["version_id"]
        for face in ("FRONT", "INGREDIENTS"):
            path = self.data_dir / "labels" / f"{key}_{face.lower()}.png"
            r = self.c.post(f"/sellers/me/versions/{version_id}/images", headers=h, data={"face": face},
                            files={"file": (path.name, path.read_bytes(), "image/png")})
            _ok(r, 201, f"ảnh {face} {key}")
        photo = self.photos.get(key)
        if photo is not None:  # a real product photo as an extra OTHER image; the labels above stay for search and review
            r = self.c.post(f"/sellers/me/versions/{version_id}/images", headers=h, data={"face": "OTHER"},
                            files={"file": (photo.name, photo.read_bytes(), "image/jpeg")})
            _ok(r, 201, f"ảnh sản phẩm {key}")
        documents = [self._product_doc(h, name, key) for name in p["documents"]]
        self._link_and_submit(h, version_id, documents, key)

        expected = p["expected_review"]
        if expected == "APPROVED":
            self._decide_version(version_id, "APPROVE", "Đủ hồ sơ (dữ liệu mô phỏng)")
            self.created["approved"] += 1
        elif expected == "NEED_MORE":
            self._decide_version(version_id, "REQUEST_MORE", "Thiếu phiếu kết quả kiểm nghiệm")
            v2 = _ok(self.c.post(f"/sellers/me/products/{product_id}/versions", headers=h), 201, f"mở phiên bản 2 {key}")["version_id"]
            documents.append(self._product_doc(h, "Phiếu kết quả kiểm nghiệm", key))
            self._link_and_submit(h, v2, documents, f"{key} v2")
            self._decide_version(v2, "APPROVE", "Đã bổ sung phiếu kiểm nghiệm")
            self.created["approved"] += 1
            self.summary.notes.append(f"{key}: NEED_MORE rồi phiên bản 2 được duyệt")
        else:
            self.summary.notes.append(f"{key}: để PENDING cho moderator xử lý trực tiếp (không được duyệt)")
        for b in p["batches"]:
            expiry = self.today + timedelta(days=b["expiry_in_days"])
            _ok(self.c.post(f"/sellers/me/products/{product_id}/batches", headers=h, json={
                "batch_code": b["batch_code"], "expiry_date": expiry.isoformat(), "quantity_on_hand": b["quantity"]}),
                201, f"lô {b['batch_code']}")
            self.created["batches"] += 1

    # --- run -----------------------------------------------------------------------------------
    def run(self) -> Summary:
        catalog = json.loads((self.data_dir / "demo_catalog.json").read_text(encoding="utf-8"))
        try:
            self.mod = self._login("staff", self.mod_email, self.mod_password)
            self._reference()
        except StepFailed as e:
            self.summary.failures.append(str(e))
            return self._finish()
        for s in catalog["sellers"]:
            try:
                active = self.seller(s)
            except StepFailed as e:
                self.summary.failures.append(str(e))
                continue
            if not active:
                continue
            try:
                h = self._login("seller", s["email"], self.seller_password)
                self.shops.append(h)
                existing = {p["latest_version"]["product_name"]
                            for p in _ok(self.c.get("/sellers/me/products", headers=h), 200, f"sản phẩm của {s['key']}")}
            except StepFailed as e:
                self.summary.failures.append(str(e))
                continue
            for p in (p for p in catalog["products"] if p["seller"] == s["key"]):
                try:
                    self.product(p, h, existing)
                except StepFailed as e:
                    self.summary.failures.append(f"{p['key']}: {e}")
        try:
            self.blog_posts()
        except StepFailed as e:
            self.summary.failures.append(f"bài viết: {e}")
        if self.buyer is not None:
            try:
                self.sample_orders(*self.buyer)
            except StepFailed as e:
                self.summary.failures.append(f"đơn mẫu: {e}")
        else:
            self.summary.notes.append("không có DEMO_BUYER_EMAIL/DEMO_BUYER_PASSWORD: bỏ qua đơn mẫu (chưa có sản phẩm nào có 'Đã bán')")
        return self._finish()

    # --- recipe posts: published by the moderator through the staff blog API, skipped when the slug exists ----
    def blog_posts(self) -> None:
        manifest = self.data_dir / "blog_posts.json"
        if not manifest.exists():
            return
        posts = json.loads(manifest.read_text(encoding="utf-8"))
        page = _ok(self.c.get("/staff/blog/posts", headers=self.mod, params={"page_size": 100}), 200, "danh sách bài viết")
        existing = {p["slug"] for p in page["items"]}
        for post in reversed(posts):  # newest first on the site, so the first post in the file is created last
            if post["slug"] in existing:
                self.skipped["blog_posts"] += 1
                continue
            body = {"title": post["title"], "slug": post["slug"], "summary": post["summary"], "content": recipe_markdown(post),
                    "category": "RECIPE", "cover_image_url": post["cover_image_url"], "status": "PUBLISHED"}
            _ok(self.c.post("/staff/blog/posts", headers=self.mod, json=body), 201, f"bài viết {post['slug']}")
            self.created["blog_posts"] += 1

    # --- sample orders: the buyer buys, shops ship, the demo carrier delivers ----------------------
    def _buyer_login(self, email: str, password: str) -> dict[str, str]:
        r = self.c.post("/buyers", json={"full_name": "Khách demo", "email": email, "password": password, "phone": "0901234567"})
        if r.status_code not in (201, 409):
            _ok(r, 201, "đăng ký khách demo")
        return self._login("buyer", email, password)

    def sample_orders(self, email: str, password: str) -> None:
        hb = self._buyer_login(email, password)
        if _ok(self.c.get("/buyers/me/orders", headers=hb), 200, "đơn của khách demo"):
            self.skipped["orders"] += 1
            return
        addresses = _ok(self.c.get("/buyers/me/addresses", headers=hb), 200, "địa chỉ")
        address_id = addresses[0]["address_id"] if addresses else _ok(self.c.post("/buyers/me/addresses", headers=hb, json={
            "recipient_name": "Khách demo", "phone": "0901234567", "street": "5 Nguyễn Huệ", "ward": "Bến Nghé",
            "province": "TP. Hồ Chí Minh", "is_default": True}), 201, "tạo địa chỉ")["address_id"]
        stock = []  # per shop: the product ids it can sell now
        for h in self.shops:
            items = _ok(self.c.get("/sellers/me/products", headers=h), 200, "sản phẩm của shop")
            stock.append([p["product_id"] for p in items if p["is_purchasable"] and p["available_quantity"] >= 6])
        reviews = 0
        for rnd in range(ORDER_ROUNDS):
            picks = [(h, ids[rnd]) for h, ids in zip(self.shops, stock, strict=True) if len(ids) > rnd]
            if not picks:
                break
            for _, product_id in picks:
                _ok(self.c.put(f"/buyers/me/cart/items/{product_id}", headers=hb, json={"quantity": 1 + rnd % 2}), 200, "giỏ hàng")
            quote = _ok(self.c.post("/buyers/me/quotes", headers=hb, json={"address_id": address_id}), 200, "báo phí giao")
            if not quote["ready"]:
                raise StepFailed(f"giỏ hàng chưa sẵn sàng đặt: {quote}")
            order = _ok(self.c.post("/buyers/me/orders", headers=hb, json={
                "address_id": address_id, "payment_method": "COD", "request_key": f"demo-order-{rnd + 1}-{sum(map(ord, email))}"}), 201, "đặt đơn")  # no "@" in a request_key
            self.created["orders"] += 1
            by_seller = {}
            for h, _ in picks:
                by_seller[_ok(self.c.get("/sellers/me", headers=h), 200, "shop")["seller_id"]] = h
            for k, so in enumerate(order["shop_orders"]):
                h = by_seller[so["seller_id"]]
                if so["status"] == "PLACED":
                    _ok(self.c.post(f"/sellers/me/shop-orders/{so['shop_order_id']}/accept", headers=h), 200, "nhận đơn")
                if rnd == ORDER_ROUNDS - 1 and k % 2 == 0:
                    continue  # the newest order stays accepted, waiting for a waybill
                shipment = _ok(self.c.post(f"/sellers/me/shop-orders/{so['shop_order_id']}/shipments", headers=h, json={
                    "request_ref": f"demo-ship-{so['shop_order_id']}"}), 201, "vận đơn")
                milestones = ["PICKED_UP"] if rnd == ORDER_ROUNDS - 1 else ["PICKED_UP", "IN_TRANSIT", "DELIVERED"]
                for m in milestones:
                    r = self.c.post(f"/demo/shipments/{shipment['shipment_id']}/events", headers=h, json={"milestone": m})
                    if r.status_code == 404:
                        self.summary.notes.append("máy chủ không bật DEMO_MODE: đơn mẫu dừng ở trạng thái đã nhận")
                        return
                    _ok(r, 200, f"mốc {m}")
                if rnd == 0:
                    _ok(self.c.post(f"/buyers/me/shop-orders/{so['shop_order_id']}/confirm-receipt", headers=hb), 200, "xác nhận nhận hàng")
                    if reviews < len(REVIEW_COMMENTS):
                        body = {"rating": 5 - reviews % 2, "comment": REVIEW_COMMENTS[reviews]}
                        _ok(self.c.post(f"/buyers/me/order-lines/{so['lines'][0]['line_id']}/review", headers=hb, json=body), 201, "đánh giá")
                        self.created["reviews"] += 1
                        reviews += 1

    def _finish(self) -> Summary:
        self.summary.created = {k: v for k, v in self.created.items() if v}
        self.summary.skipped = {k: v for k, v in self.skipped.items() if v}
        s = self.summary
        self.out("Tóm tắt nạp dữ liệu demo (dữ liệu mô phỏng)")
        self.out("  tạo mới: " + (", ".join(f"{k} {v}" for k, v in s.created.items()) or "không có"))
        self.out("  bỏ qua (đã có): " + (", ".join(f"{k} {v}" for k, v in s.skipped.items()) or "không có"))
        for note in s.notes:
            self.out(f"  ghi chú: {note}")
        self.out("  tìm bằng ảnh: vector ảnh được backend tính khi duyệt phiên bản (cần mô hình, README 'Tìm bằng ảnh'); "
                 "thiếu thì chạy: python -m app.cli rebuild-image-vectors")
        self.out(f"  lỗi: {len(s.failures)}")
        for f in s.failures:
            self.out(f"    - {f}")
        return s


def load(client, *, mod_email: str, mod_password: str, seller_password: str, data_dir: Path = DATA_DIR, out=print,
         buyer: tuple[str, str] | None = None, today: date | None = None) -> Summary:
    return Loader(client, mod_email, mod_password, seller_password, data_dir, out, buyer, today).run()


def main(argv: list[str] | None = None, client=None) -> int:
    parser = argparse.ArgumentParser(description="Nạp dữ liệu demo qua API.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    args = parser.parse_args(argv)
    missing = [n for n in ENV if not os.environ.get(n)]
    if missing:
        print("Thiếu biến môi trường: " + ", ".join(missing))
        return 2
    if client is None:
        import httpx
        client = httpx.Client(base_url=args.base_url, timeout=120)
    buyer = ((os.environ["DEMO_BUYER_EMAIL"], os.environ["DEMO_BUYER_PASSWORD"])
             if os.environ.get("DEMO_BUYER_EMAIL") and os.environ.get("DEMO_BUYER_PASSWORD") else None)
    summary = load(client, mod_email=os.environ["DEMO_MOD_EMAIL"], mod_password=os.environ["DEMO_MOD_PASSWORD"],
                   seller_password=os.environ["DEMO_SELLER_PASSWORD"], buyer=buyer)
    return 1 if summary.failures else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
