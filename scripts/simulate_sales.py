"""About 30 days of SIMULATED sales for the demo shops, made through the API code with a simulated clock.

    .venv\\Scripts\\python -m scripts.simulate_sales --new-database is_backend_history
        creates that database (never an existing one): schema, seeds, demo shops and products as they would have been
        entered 31 days ago, then the sales. Run db/scripts/grant-history-database.sql as root once before.
    .venv\\Scripts\\python -m scripts.simulate_sales --serve is_backend_history
        runs the backend on that database (DEMO_MODE=true, port 8000, its own upload folder).
    .venv\\Scripts\\python -m scripts.simulate_sales
        adds the sales to the database of DATABASE_URL, only when everything in it is older than 31 days.

Nothing is inserted by SQL: every order, payment, waybill, review, complaint and refund is a request to the app, run
inside this process while app.core.clock answers with the simulated time. Requests go strictly in time order, so the
audit log, the stock and the batches agree with the dates. That is also why a database with newer activity is refused:
sales dated before the shops were approved, or behind newer audit rows, would contradict it.

Same seed, same history (relative to the day it runs). Refuses to run twice, refuses *_test databases without
--allow-test-db, and asks for the database name before it writes. Passwords are typed at a prompt (or taken from
DEMO_PASSWORD, DEMO_MOD_PASSWORD, DEMO_SELLER_PASSWORD, DEMO_ADMIN_PASSWORD) and are never stored or printed."""

import argparse
import getpass
import heapq
import itertools
import logging
import os
import random
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
SEED, DAYS, PER_DAY = 20261224, 30, 4.0
KEEP_IN_STOCK = 5
BUYER = "sim.buyer{}@demo.example.com"
BUYERS = ["Trần Minh Anh", "Lê Hoàng Nam", "Nguyễn Thu Hà", "Phạm Quốc Bảo", "Võ Ngọc Lan", "Đặng Gia Huy", "Bùi Khánh Linh", "Hồ Đức Trí"]
STREETS = ["12 Lê Lợi", "45 Nguyễn Trãi", "8 Võ Văn Tần", "101 Điện Biên Phủ", "27 Phan Xích Long", "63 Cách Mạng Tháng Tám",
           "5 Hai Bà Trưng", "90 Nguyễn Đình Chiểu"]
STAFF = {"mod": ("kiemduyet@demo.example.com", "Kiểm duyệt demo", "Moderator"),
         "support": ("hotro@demo.example.com", "Hỗ trợ demo", "Support"),
         "admin": ("quantri@demo.example.com", "Quản trị demo", "Administrator")}
COMMENTS = {5: ["Ngon, đóng gói kỹ.", "Đúng như mô tả, sẽ mua lại.", "Giao nhanh, hạn dùng còn dài.", None],
            4: ["Vị ổn, hộp hơi móp nhẹ.", "Ngon nhưng giao hơi chậm.", None], 3: ["Tạm được, hơi mặn so với khẩu vị của mình.", None],
            2: ["Không hợp khẩu vị, bao bì khó mở."]}


class Refused(Exception):
    """The command stops before writing anything; the text says why and what to do."""


def evidence_picture() -> bytes:
    """A plain picture that says it is simulated, for the one complaint (a damage complaint needs evidence)."""
    from io import BytesIO

    from PIL import Image, ImageDraw
    picture = Image.new("RGB", (640, 360), "#e8e2d4")
    draw = ImageDraw.Draw(picture)
    draw.rectangle((180, 70, 460, 290), fill="#c9b48a", outline="#7a6a45", width=4)
    draw.line((230, 70, 300, 170, 270, 200, 350, 290), fill="#4a3f28", width=6)
    draw.text((24, 330), "ANH MO PHONG / SIMULATED PICTURE", fill="#333333")
    out = BytesIO()
    picture.save(out, "PNG")
    return out.getvalue()


class SimClock:
    """Vietnam time as the app sees it while the history is made. It only moves forward."""

    def __init__(self, start: datetime):
        self.value = start

    def __call__(self) -> datetime:
        return self.value

    def tick(self, *_) -> None:
        self.value += timedelta(seconds=1)

    def move(self, to: datetime) -> None:
        self.value = max(self.value, to)

    def __enter__(self):
        from app.core import clock
        self._real, clock.now_vn = clock.now_vn, self  # now() and today() both read now_vn()
        return self

    def __exit__(self, *_):
        from app.core import clock
        clock.now_vn = self._real


class History:
    """The buyers, the shops and what happens to each order, as events in one time-ordered queue."""

    def __init__(self, client, clock: SimClock, end: datetime, passwords: dict[str, str], staff: dict[str, str], shops: list[str],
                 days: int = DAYS, per_day: float = PER_DAY, out=print):
        self.c, self.clock, self.end, self.pw, self.staff, self.shop_emails, self.out = client, clock, end, passwords, staff, shops, out
        self.days, self.per_day = days, per_day
        self.rnd = random.Random(SEED)
        self.queue: list = []
        self.order = itertools.count()
        self.done = Counter()
        self.complaint_from = end - timedelta(days=days * 0.6)
        self.complained = False

    def call(self, method: str, path: str, headers=None, expect=(200, 201), **kw) -> dict:
        r = self.c.request(method, path, headers=headers, **kw)
        if r.status_code not in expect:
            raise RuntimeError(f"{method} {path} lúc {self.clock.value:%Y-%m-%d %H:%M}: HTTP {r.status_code} {r.text[:300]}")
        return r.json() if r.content else {}

    def login(self, kind: str, email: str, password: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.call('POST', f'/auth/{kind}/login', json={'email': email, 'password': password})['access_token']}"}

    def at(self, when: datetime, action, *args) -> None:
        heapq.heappush(self.queue, (when, next(self.order), action, args))

    def after(self, low: float, high: float, action, *args) -> None:
        """`action` low..high hours from now."""
        self.at(self.clock.value + timedelta(hours=self.rnd.uniform(low, high)), action, *args)

    def by_day(self, low: float, high: float, action, *args) -> None:
        """The same, moved into the hours people work and carriers deliver (08:00-20:00)."""
        t = self.clock.value + timedelta(hours=self.rnd.uniform(low, high))
        if t.hour < 8:
            t = t.replace(hour=8, minute=self.rnd.randrange(60))
        elif t.hour >= 20:
            t = (t + timedelta(days=1)).replace(hour=8, minute=self.rnd.randrange(60))
        self.at(t, action, *args)

    # --- set-up -------------------------------------------------------------------------------------------------------
    def prepare(self) -> None:
        self.h_staff = {k: self.login("staff", email, self.pw[k]) for k, email in self.staff.items()}
        self.shops: dict[int, dict] = {}
        for email in self.shop_emails:
            h = self.login("seller", email, self.pw["seller"])
            goods = []
            for p in self.call("GET", "/sellers/me/products", h):
                if not p["is_purchasable"]:
                    continue
                batches = self.call("GET", f"/sellers/me/products/{p['product_id']}", h)["batches"]
                if any(date.fromisoformat(b["expiry_date"]) <= self.end.date() + timedelta(days=7) for b in batches):
                    continue  # a batch that expires during the history would make "sold after expiry" possible
                # Orders take the batch that expires first; staying within it keeps every product on sale to the last day.
                soonest = min((b for b in batches if b["is_sellable"]), key=lambda b: b["expiry_date"])
                goods.append({"id": p["product_id"], "left": soonest["available_quantity"], "weight": self.rnd.uniform(0.3, 3) ** 2})
            if goods:
                self.shops[self.call("GET", "/sellers/me", h)["seller_id"]] = {"h": h, "goods": goods, "weight": self.rnd.uniform(1, 2)}
        if not self.shops:
            raise RuntimeError("Không có cửa hàng demo nào đang bán được hàng.")
        self.buyers = []
        for i, name in enumerate(BUYERS, 1):
            email, phone = BUYER.format(i), f"09000000{i:02d}"
            self.call("POST", "/buyers", json={"full_name": name, "email": email, "password": self.pw["buyer"], "phone": phone})
            h = self.login("buyer", email, self.pw["buyer"])
            address = self.call("POST", "/buyers/me/addresses", h, json={
                "recipient_name": name, "phone": phone, "street": STREETS[i - 1], "ward": "Bến Nghé", "province": "TP. Hồ Chí Minh",
                "is_default": True})["address_id"]
            self.buyers.append((h, address))
        first = (self.end - timedelta(days=self.days)).replace(hour=0, minute=0, second=0)
        for d in range(self.days + 1):
            day = first + timedelta(days=d)
            busy = 1.35 if day.weekday() >= 5 else 0.9
            count = max(0, round(self.rnd.gauss(self.per_day * busy * (0.8 + 0.4 * d / self.days), 1)))
            for _ in range(count):
                t = day + timedelta(hours=self.rnd.triangular(7.5, 22.5, 19.5), seconds=self.rnd.randrange(60))
                if t > self.clock.value:
                    self.at(t, self.buy)

    # --- one order ----------------------------------------------------------------------------------------------------
    def buy(self) -> None:
        r = self.rnd
        hb, address = r.choice(self.buyers)
        ids = list(self.shops)
        first = r.choices(ids, [self.shops[i]["weight"] for i in ids])[0]
        chosen = {first} | ({r.choice(ids)} if r.random() < 0.2 else set())
        taken = 0
        for seller_id in sorted(chosen):
            goods = [g for g in self.shops[seller_id]["goods"] if g["left"] >= KEEP_IN_STOCK + 3]
            for g in {r.choices(goods, [x["weight"] for x in goods])[0]["id"]: 0 for _ in range(r.choice([1, 1, 2, 3])) if goods}:
                item = next(x for x in goods if x["id"] == g)
                quantity = r.choice([1, 1, 2, 2, 3])
                self.call("PUT", f"/buyers/me/cart/items/{g}", hb, json={"quantity": quantity})
                item["left"] -= quantity  # never given back, also after a cancellation: a safe lower bound
                taken += 1
        if not taken:
            return
        quote = self.call("POST", "/buyers/me/quotes", hb, json={"address_id": address})
        if not quote["ready"]:
            raise RuntimeError("Giỏ hàng mô phỏng không đặt được.")
        online = r.random() < 0.45
        order = self.call("POST", "/buyers/me/orders", hb, json={"address_id": address, "payment_method": "ONLINE" if online else "COD",
                                                                "request_key": f"sim-order-{self.done['orders'] + 1:04d}"})
        self.done["orders"] += 1
        if online:
            self.after(0.03, 0.2, self.pay, hb, order)
            return
        for so in order["shop_orders"]:
            fate = r.random()
            if fate < 0.07:
                self.after(0.1, 0.4, self.cancel, hb, so["shop_order_id"])
            elif fate < 0.10:
                self.by_day(0.5, 3, self.refuse, so)
            else:
                self.by_day(0.5, 3, self.accept, hb, so)

    def pay(self, hb, order) -> None:
        txn = self.call("POST", f"/buyers/me/orders/{order['order_id']}/payments", hb)
        self.call("POST", f"/demo/payments/{txn['txn_id']}/result", hb, json={"result": "SUCCESS"})
        for so in order["shop_orders"]:
            self.by_day(0.5, 3, self.accept, hb, so)

    def cancel(self, hb, shop_order_id: int) -> None:
        self.call("POST", f"/buyers/me/shop-orders/{shop_order_id}/cancel", hb,
                  json={"reason": self.rnd.choice(["Đặt nhầm số lượng", "Muốn đổi địa chỉ nhận hàng", "Đổi ý, chưa cần dùng"])})
        self.done["cancelled"] += 1

    def refuse(self, so) -> None:
        self.call("POST", f"/sellers/me/shop-orders/{so['shop_order_id']}/reject", self.shops[so["seller_id"]]["h"],
                  json={"reason": "Tạm hết hàng tại kho"})
        self.done["cancelled"] += 1

    def accept(self, hb, so) -> None:
        self.call("POST", f"/sellers/me/shop-orders/{so['shop_order_id']}/accept", self.shops[so["seller_id"]]["h"])
        self.by_day(0.5, 5, self.ship, hb, so)

    def ship(self, hb, so) -> None:
        shipment = self.call("POST", f"/sellers/me/shop-orders/{so['shop_order_id']}/shipments", self.shops[so["seller_id"]]["h"],
                             json={"request_ref": f"sim-ship-{so['shop_order_id']}"})["shipment_id"]
        self.by_day(1, 5, self.move, hb, so, shipment, "PICKED_UP")

    def move(self, hb, so, shipment: int, milestone: str) -> None:
        self.call("POST", f"/demo/shipments/{shipment}/events", self.shops[so["seller_id"]]["h"], json={"milestone": milestone})
        if milestone == "PICKED_UP":
            self.after(2, 8, self.move, hb, so, shipment, "IN_TRANSIT")
        elif milestone == "IN_TRANSIT":
            self.by_day(6, 40, self.move, hb, so, shipment, "DELIVERED")
        else:
            self.done["delivered"] += 1
            if not self.complained and self.clock.value >= self.complaint_from:
                self.complained = True
                self.after(1, 3, self.complain, hb, so)
            elif self.rnd.random() < 0.12:
                self.at(self.clock.value + timedelta(days=3, minutes=1), self.auto_complete)
            else:
                self.after(1, 44, self.receive, hb, so)

    def auto_complete(self) -> None:
        from app import jobs
        jobs.complete_delivered_orders()  # what the scheduler does three days after delivery

    def receive(self, hb, so) -> None:
        self.call("POST", f"/buyers/me/shop-orders/{so['shop_order_id']}/confirm-receipt", hb)
        for line in so["lines"]:
            if self.rnd.random() < 0.45:
                self.after(0.1, 20, self.review, hb, line["line_id"])

    def review(self, hb, line_id: int) -> None:
        rating = self.rnd.choices([5, 4, 3, 2], [55, 30, 11, 4])[0]
        self.call("POST", f"/buyers/me/order-lines/{line_id}/review", hb, json={"rating": rating, "comment": self.rnd.choice(COMMENTS[rating])})
        self.done["reviews"] += 1

    # --- the one complaint with a refund: buyer, shop, moderator, payout --------------------------------------
    def complain(self, hb, so) -> None:
        line = so["lines"][0]
        cid = self.call("POST", "/buyers/me/complaints", hb, data={
            "shop_order_id": so["shop_order_id"], "line_id": line["line_id"], "issue_type": "DAMAGED",
            "description": "Một gói bị rách khi nhận, bên trong bị ẩm (dữ liệu mô phỏng)."},
            files={"files": ("anh-mo-phong.png", evidence_picture(), "image/png")})["complaint_id"]
        self.done["complaints"] += 1
        self.by_day(1, 4, self.answer, hb, so, cid, max(1000, line["unit_price"] // 2 // 1000 * 1000))

    def answer(self, hb, so, cid: int, amount: int) -> None:
        self.call("POST", f"/sellers/me/complaints/{cid}/explanation", self.shops[so["seller_id"]]["h"],
                  data={"agrees": "true", "explanation": "Cửa hàng xác nhận gói hàng bị rách khi đóng thùng."})
        self.by_day(1, 4, self.decide, hb, so, cid, amount)

    def decide(self, hb, so, cid: int, amount: int) -> None:
        mod = self.h_staff["mod"]
        self.call("POST", f"/staff/complaints/{cid}/claim", mod)
        self.call("POST", f"/staff/complaints/{cid}/resolve", mod, json={
            "verification": "CONFIRMED", "resolution": "Cửa hàng xác nhận lỗi đóng gói; hoàn một phần tiền hàng."})
        refund = self.call("POST", f"/staff/complaints/{cid}/refunds", mod, json={"amount": amount, "reason": "Hoàn một phần do gói hàng bị rách"})
        paid = self.call("POST", f"/staff/refunds/{refund['refund_id']}/approve", mod)
        self.after(0.5, 2, self.settle, hb, so, paid["payments"][0]["txn_id"])

    def settle(self, hb, so, txn_id: int) -> None:
        self.call("POST", f"/demo/refund-transactions/{txn_id}/result", self.h_staff["admin"], json={"result": "SUCCESS"})
        self.done["refunds"] += 1

    # --- run ----------------------------------------------------------------------------------------------------------
    def run(self) -> Counter:
        self.prepare()
        shown = None
        while self.queue:
            when, _, action, args = heapq.heappop(self.queue)
            if when > self.end or self.clock.value >= self.end:
                break  # the future: those orders stay as they are now
            self.clock.move(when)
            action(*args)
            if self.clock.value.date() != shown and self.clock.value.day % 5 == 0:
                shown = self.clock.value.date()
                self.out(f"  … {shown:%d/%m/%Y}: {self.done['orders']} đơn")
        return self.done


# --- checks (read only) ---------------------------------------------------------------------------------------------------
def problems(session, end: datetime) -> list[str]:
    """What a reader of the database could find wrong. Empty = consistent."""
    one = lambda sql, **p: session.execute(text(sql), p).scalar()  # noqa: E731
    found = []
    rules = {
        "dòng AUDIT_LOG lùi ngày so với dòng trước": """SELECT COUNT(*) FROM (SELECT logged_at, LAG(logged_at) OVER (ORDER BY log_id) AS before_it
                                                    FROM audit_log) t WHERE logged_at < before_it""",
        "đơn đặt trước khi phiên bản được duyệt": """SELECT COUNT(*) FROM order_line l JOIN shop_order so ON so.shop_order_id = l.shop_order_id
            JOIN orders o ON o.order_id = so.order_id WHERE NOT EXISTS (SELECT 1 FROM version_decision d WHERE d.version_id = l.version_id
            AND d.decision_type = 'APPROVE' AND d.decided_at <= o.placed_at)""",
        "lô hàng âm": "SELECT COUNT(*) FROM batch WHERE quantity_on_hand < 0",
        "giữ hàng vượt tồn của lô": """SELECT COUNT(*) FROM (SELECT b.batch_id, b.quantity_on_hand AS have, SUM(r.quantity) AS held FROM batch b
            JOIN stock_reservation r ON r.batch_id = b.batch_id AND r.status = 'RESERVED' GROUP BY b.batch_id, b.quantity_on_hand) t WHERE held > have""",
        # the number of the BATCH / CREATE audit row; batches the shop recounted by hand have no such simple sum
        "lô có tồn khác số đã nhập trừ số đã giao": """SELECT COUNT(*) FROM batch b JOIN audit_log a ON a.entity_name = 'BATCH' AND a.action = 'CREATE'
            AND a.entity_id = CAST(b.batch_id AS CHAR) WHERE b.quantity_on_hand <> CAST(JSON_EXTRACT(a.new_value, '$.quantity_on_hand') AS SIGNED)
            - (SELECT COALESCE(SUM(r.quantity), 0) FROM stock_reservation r WHERE r.batch_id = b.batch_id AND r.status = 'FULFILLED')
            AND NOT EXISTS (SELECT 1 FROM audit_log u WHERE u.entity_name = 'BATCH' AND u.action IN ('UPDATE', 'CORRECT_STOCK') AND u.entity_id = a.entity_id)""",
        "bán lô đã hết hạn lúc đặt": """SELECT COUNT(*) FROM stock_reservation r JOIN batch b ON b.batch_id = r.batch_id
            JOIN order_line l ON l.line_id = r.line_id JOIN shop_order so ON so.shop_order_id = l.shop_order_id
            JOIN orders o ON o.order_id = so.order_id WHERE b.expiry_date < DATE(o.placed_at)""",
        "mốc giao trước khi đặt": """SELECT COUNT(*) FROM shipment_event e JOIN shipment s ON s.shipment_id = e.shipment_id
            JOIN shop_order so ON so.shop_order_id = s.shop_order_id JOIN orders o ON o.order_id = so.order_id WHERE e.event_time < o.placed_at""",
        "đánh giá trước khi giao": """SELECT COUNT(*) FROM product_review v JOIN order_line l ON l.line_id = v.line_id
            JOIN shipment s ON s.shop_order_id = l.shop_order_id JOIN shipment_event e ON e.shipment_id = s.shipment_id
            AND e.milestone = 'DELIVERED' WHERE v.created_at < e.event_time""",
    }
    for label, sql in rules.items():
        n = one(sql)
        if n:
            found.append(f"{n} {label}")
    for table, column in (("audit_log", "logged_at"), ("orders", "placed_at"), ("shipment_event", "event_time"), ("product_review", "created_at"),
                          ("shop_order", "status_updated_at")):
        n = one(f"SELECT COUNT(*) FROM {table} WHERE {column} > :end", end=end)
        if n:
            found.append(f"{n} dòng {table} ở tương lai")
    return found


def require_older(session, start: datetime, shops: list[str]) -> None:
    """The history may only be added behind everything the database already holds."""
    if session.execute(text("SELECT COUNT(*) FROM buyer WHERE email = :e"), {"e": BUYER.format(1)}).scalar():
        raise Refused("Database này đã có lịch sử bán hàng mô phỏng (đã có người mua mô phỏng). Không chạy lần hai.")
    ready = set(session.execute(text("SELECT email FROM seller WHERE selling_status = 'ACTIVE'")).scalars())
    if not ready & set(shops):
        raise Refused("Không có cửa hàng demo nào đang hoạt động trong database này. Dùng --new-database <tên>.")
    newest = session.execute(text("SELECT MAX(logged_at) FROM audit_log")).scalar()
    if newest is not None and newest >= start:
        raise Refused(
            f"Không làm được một cách nhất quán: database đã có hoạt động đến {newest:%d/%m/%Y %H:%M}, còn lịch sử phải bắt đầu từ "
            f"{start:%d/%m/%Y}. Đơn hàng sẽ có ngày trước khi cửa hàng, sản phẩm và lô hàng được duyệt, và nhật ký sẽ lùi ngày.\n"
            "Cách nhất quán: tạo một database riêng, trong đó cửa hàng demo đã mở từ 31 ngày trước:\n"
            "  .venv\\Scripts\\python -m scripts.simulate_sales --new-database is_backend_history")


# --- the command ---------------------------------------------------------------------------------------------------------
def upload_dir(name: str) -> Path:
    return ROOT / "var" / "history" / name


def url_for(name: str) -> str:
    from app.core.config import get_settings
    return make_url(get_settings().database_url).set(database=name).render_as_string(hide_password=False)


def use(url: str, uploads: Path | None = None) -> None:
    """Point this process (and only it) at one database, in demo mode, without the scheduler."""
    from app.core.config import get_settings
    from app.core.db import reset_engine
    os.environ.update(DATABASE_URL=url, DEMO_MODE="true", SCHEDULER_ENABLED="false")
    if uploads is not None:
        os.environ["UPLOAD_DIR"] = str(uploads)
    get_settings.cache_clear()
    reset_engine()


def check_name(name: str, allow_test_db: bool) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_]{1,64}", name):
        raise Refused(f"Tên database không hợp lệ: '{name}'.")
    if name.endswith("_test") and not allow_test_db:
        raise Refused(f"'{name}' là database test, các test xóa nó bất cứ lúc nào. Muốn dùng thật thì thêm --allow-test-db.")


def confirm(name: str, what: str, ask) -> None:
    print(what)
    if ask(f"Gõ đúng tên database ({name}) để tiếp tục: ").strip() != name:
        raise Refused("Đã hủy, không thay đổi gì.")


def password(label: str, variable: str, new: bool = False) -> str:
    value = os.environ.get(variable)
    if value:
        return value
    value = getpass.getpass(f"{label}: ")
    if new and (len(value) < 8 or value != getpass.getpass("Nhập lại: ")):
        raise Refused("Mật khẩu ngắn hơn 8 ký tự hoặc không khớp.")
    return value


def create_database(url: str) -> None:
    """Schema and seeds into a database that does not exist yet."""
    from sqlalchemy.exc import DBAPIError

    from app.dbtools import recreate_database, split_sql
    from scripts.reset_demo import SEEDS

    name = make_url(url).database
    server = create_engine(make_url(url)._replace(database=None), future=True)
    try:
        with server.connect() as conn:
            if conn.execute(text("SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name = :n"), {"n": name}).scalar():
                raise Refused(f"Database '{name}' đã có. Lệnh này không bao giờ ghi đè: chọn tên khác, hoặc tự xóa nó nếu không cần nữa.")
            try:  # an account without rights on that name does not see the database either: find out before anything else
                conn.execute(text(f"CREATE DATABASE {name}"))
                conn.execute(text(f"DROP DATABASE {name}"))  # the empty one made on the line above
            except DBAPIError as e:
                raise Refused(f"Tài khoản MySQL của ứng dụng chưa được tạo database '{name}' ({e.orig.args[0]}).\n"
                              "Chạy một lần bằng root trong MySQL Workbench: db/scripts/grant-history-database.sql") from None
    finally:
        server.dispose()
    recreate_database(url)
    engine = create_engine(url, future=True)
    try:
        with engine.begin() as conn:
            for seed in SEEDS:
                for stmt in split_sql((ROOT / "db" / "seed" / seed).read_text(encoding="utf-8")):
                    if not stmt.upper().startswith("USE "):  # the seeds name is_backend; stay on the new database
                        conn.execute(text(stmt))
    finally:
        engine.dispose()


def demo_shops(data_dir: Path) -> list[str]:
    import json
    sellers = json.loads((data_dir / "demo_catalog.json").read_text(encoding="utf-8"))["sellers"]
    return [s["email"] for s in sellers if s["target_status"] == "ACTIVE"]


def build(pw: dict[str, str], staff: dict[str, str], *, days: int = DAYS, per_day: float = PER_DAY, new: bool, data_dir: Path | None = None,
          out=print) -> Counter:
    """Everything after the questions: optional demo shops, then the sales, then the checks. Uses the current settings."""
    from scripts.load_demo_data import DATA_DIR

    data_dir = data_dir or DATA_DIR
    logging.disable(logging.WARNING)  # thousands of request and notification lines; errors still show
    try:
        return _build(pw, staff, days, per_day, new, data_dir, out)
    finally:
        logging.disable(logging.NOTSET)


def _build(pw, staff, days, per_day, new, data_dir, out) -> Counter:
    from fastapi.testclient import TestClient

    from app.cli import create_staff
    from app.core import clock
    from app.core.db import new_session
    from app.main import create_app
    from scripts.load_demo_data import load

    end = clock.now_vn() - timedelta(minutes=1)
    start = (end - timedelta(days=days + 1)).replace(hour=8, minute=0, second=0)
    with SimClock(start) as sim, TestClient(create_app(), raise_server_exceptions=True) as client:
        client.event_hooks = {"request": [sim.tick], "response": []}
        if new:
            for key, (email, name, role) in STAFF.items():
                create_staff(email, name, [role], pw[key])
            out("Mở cửa hàng demo và duyệt sản phẩm (đọc nhãn bằng OCR, khoảng 5 đến 10 phút) …")
            summary = load(client, mod_email=staff["mod"], mod_password=pw["mod"], seller_password=pw["seller"], data_dir=data_dir,
                           out=lambda line: None, today=end.date())
            if summary.failures:
                raise RuntimeError("Nạp cửa hàng demo bị lỗi: " + "; ".join(summary.failures[:5]))
        out("Mô phỏng bán hàng …")
        done = History(client, sim, end, pw, staff, demo_shops(data_dir), days, per_day, out).run()
    with new_session() as s:
        wrong = problems(s, end.replace(tzinfo=None))
    if wrong:
        raise RuntimeError("Dữ liệu tạo ra KHÔNG nhất quán: " + "; ".join(wrong))
    out(f"Xong: {done['orders']} đơn, {done['delivered']} lượt giao, {done['cancelled']} đơn hủy hoặc bị từ chối, {done['reviews']} đánh giá, "
        f"{done['complaints']} khiếu nại, {done['refunds']} khoản hoàn. Đã kiểm tra: nhật ký, tồn kho, lô hàng và ngày tháng khớp nhau.")
    return done


def serve(name: str, port: int) -> int:
    import uvicorn
    use(url_for(name), upload_dir(name))
    os.environ["SCHEDULER_ENABLED"] = "true"
    from app.core.config import get_settings
    get_settings.cache_clear()
    print(f"Backend chạy với database '{name}', DEMO_MODE=true, http://localhost:{port} (Ctrl+C để dừng)")
    uvicorn.run("app.main:app", host="127.0.0.1", port=port)
    return 0


def main(argv: list[str] | None = None, ask=input) -> int:
    from app.core.config import get_settings
    from app.core.db import new_session
    from scripts.load_demo_data import DATA_DIR

    parser = argparse.ArgumentParser(description="Lịch sử bán hàng mô phỏng 30 ngày.")
    parser.add_argument("--new-database", metavar="TÊN", help="tạo database mới (chưa có) rồi mô phỏng trong đó")
    parser.add_argument("--serve", metavar="TÊN", help="chạy backend với database đã tạo")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--allow-test-db", action="store_true", help="cho phép database có tên kết thúc bằng _test")
    args = parser.parse_args(argv)
    started = False
    try:
        name = args.serve or args.new_database or make_url(get_settings().database_url).database or ""
        check_name(name, args.allow_test_db)
        if args.serve:
            return serve(name, args.port)
        if args.new_database:
            url = url_for(name)
            confirm(name, f"Sẽ tạo database MỚI '{name}' với cửa hàng demo và khoảng {DAYS} ngày bán hàng MÔ PHỎNG. "
                          "Các database khác không bị đụng tới.", ask)
            one = password("Đặt mật khẩu chung cho mọi tài khoản mô phỏng của database này", "DEMO_PASSWORD", new=True)
            pw, staff = dict.fromkeys(("mod", "support", "admin", "seller", "buyer"), one), {k: v[0] for k, v in STAFF.items()}
            create_database(url)
            started = True
            use(url, upload_dir(name))
        else:
            from app.core import clock
            with new_session() as s:
                require_older(s, clock.now() - timedelta(days=DAYS + 1), demo_shops(DATA_DIR))
            confirm(name, f"Sẽ thêm khoảng {DAYS} ngày bán hàng MÔ PHỎNG vào database '{name}'.", ask)
            staff = {"mod": os.environ.get("DEMO_MOD_EMAIL") or ask("Email kiểm duyệt viên: ").strip(),
                     "admin": os.environ.get("DEMO_ADMIN_EMAIL") or ask("Email quản trị viên: ").strip()}
            pw = {"mod": password("Mật khẩu kiểm duyệt viên", "DEMO_MOD_PASSWORD"), "admin": password("Mật khẩu quản trị viên", "DEMO_ADMIN_PASSWORD"),
                  "seller": password("Mật khẩu chung của các cửa hàng demo", "DEMO_SELLER_PASSWORD")}
            pw["buyer"] = pw["seller"]
            started = True
            use(get_settings().database_url)
        build(pw, staff, new=bool(args.new_database))
    except Refused as e:
        print(e)
        return 1
    except Exception as e:  # say what is left behind instead of a bare stack trace
        print(f"LỖI: {e}")
        if started:
            print(f"Dữ liệu trong '{name}' chưa đầy đủ, đừng dùng để demo."
                  + (" Bạn có thể xóa database này rồi chạy lại, hoặc chạy lại với tên khác." if args.new_database else ""))
        return 1
    if args.new_database:
        print("\nĐăng nhập bằng mật khẩu vừa đặt: cửa hàng " + ", ".join(demo_shops(DATA_DIR)) + "; người mua " + BUYER.format("1..8")
              + "; nhân viên " + ", ".join(v[0] for v in STAFF.values())
              + f".\nChạy backend với database này:\n  .venv\\Scripts\\python -m scripts.simulate_sales --serve {name}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
