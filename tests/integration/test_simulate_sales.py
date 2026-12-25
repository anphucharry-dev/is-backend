"""scripts/simulate_sales.py: a history made through the API with a simulated clock, and everything it refuses."""

import json
import shutil
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from app.core import clock
from app.core.config import get_settings
from scripts import simulate_sales as sim
from scripts.load_demo_data import DATA_DIR
from tests.factories import PASSWORD, login
from tests.integration.test_seed import _load_seed

PW = dict.fromkeys(("mod", "support", "admin", "seller", "buyer"), PASSWORD)
EMAILS = {k: v[0] for k, v in sim.STAFF.items()}


@pytest.fixture
def small_catalog(tmp_path):
    """Two demo shops with three products each: the same loader, a few seconds instead of minutes."""
    catalog = json.loads((DATA_DIR / "demo_catalog.json").read_text(encoding="utf-8"))
    keys = {"anlac": ("p01", "p02", "p03"), "hatsen": ("p21", "p22", "p25")}
    catalog["sellers"] = [s for s in catalog["sellers"] if s["key"] in keys]
    catalog["products"] = [p for p in catalog["products"] if p["key"] in keys.get(p["seller"], ())]
    (tmp_path / "labels").mkdir()
    for p in catalog["products"]:
        for face in ("front", "ingredients"):
            shutil.copy(DATA_DIR / "labels" / f"{p['key']}_{face}.png", tmp_path / "labels")
    (tmp_path / "demo_catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def test_a_month_of_sales_is_consistent_and_the_report_shows_it(demo_client, session, small_catalog, monkeypatch):
    # The same seed draws another history at another hour or weekday; now and then one without a cancelled order, which the
    # numbers below ask for. So this history always ends on the same Thursday morning.
    ends = datetime(2026, 12, 24, 9, 0, tzinfo=clock.vn_tz())
    monkeypatch.setattr(clock, "now_vn", lambda: ends)
    _load_seed()
    real = clock.now_vn
    done = sim.build(PW, EMAILS, new=True, data_dir=small_catalog, per_day=1.5, out=lambda line: None)
    assert clock.now_vn is real  # the clock is given back
    assert done["orders"] >= 25 and done["delivered"] >= 15 and done["cancelled"] >= 1 and done["reviews"] >= 5
    assert (done["complaints"], done["refunds"]) == (1, 1)

    q = lambda sql: session.execute(text(sql)).all()  # noqa: E731
    now = clock.now()
    assert sim.problems(session, now) == []
    first, last, days = q("SELECT MIN(placed_at), MAX(placed_at), COUNT(DISTINCT DATE(placed_at)) FROM orders")[0]
    assert first >= now - timedelta(days=32) and last <= now and days >= 15
    # stock: every delivered or completed line, and only those, has its reservations FULFILLED for the full quantity
    assert q("""SELECT COUNT(*) FROM order_line l JOIN shop_order so ON so.shop_order_id = l.shop_order_id
                WHERE (so.status IN ('DELIVERED', 'COMPLETED')) <> (l.quantity = (SELECT COALESCE(SUM(r.quantity), 0) FROM stock_reservation r
                WHERE r.line_id = l.line_id AND r.status = 'FULFILLED'))""") == [(0,)]
    assert q("SELECT COUNT(*) FROM buyer WHERE email NOT LIKE 'sim.buyer%@demo.example.com'") == [(0,)]

    today = clock.today()
    totals = []
    for email in sim.demo_shops(small_catalog):
        r = demo_client.get("/sellers/me/finance", headers=login(demo_client, "seller", email),
                            params={"from": str(today - timedelta(days=32)), "to": str(today)})
        assert r.status_code == 200 and r.json()["simulated"] is True
        totals.append(r.json()["current"])
    assert sum(t["orders_delivered"] for t in totals) == done["delivered"] and sum(t["refunds"] for t in totals) > 0

    # a second run is refused, whatever its age
    with pytest.raises(sim.Refused, match="Không chạy lần hai"):
        sim.require_older(session, now + timedelta(days=1), sim.demo_shops(small_catalog))


def test_a_database_with_newer_activity_is_refused_with_the_reason(session, small_catalog, demo_client):
    with pytest.raises(sim.Refused, match="Không có cửa hàng demo"):
        sim.require_older(session, clock.now(), sim.demo_shops(small_catalog))
    session.execute(text("""INSERT INTO seller (shop_name, email, password_hash, phone, pickup_address, selling_status, registered_at)
                            VALUES ('A', 'anlac@demo.example.com', 'x', '0900000000', 'x', 'ACTIVE', '2026-01-01')"""))
    session.execute(text("INSERT INTO audit_log (actor_type, entity_name, entity_id, action, logged_at) VALUES ('SYSTEM', 'X', '1', 'X', '2026-12-10')"))
    session.commit()
    with pytest.raises(sim.Refused, match="--new-database"):
        sim.require_older(session, clock.now().replace(year=2026, month=11, day=23), ["anlac@demo.example.com"])
    sim.require_older(session, clock.now().replace(year=2027), ["anlac@demo.example.com"])  # everything is older: allowed


def test_names_and_answers_that_stop_the_command(session, capsys, monkeypatch):
    before = session.execute(text("SELECT COUNT(*) FROM audit_log")).scalar()
    never = lambda *_: pytest.fail("must stop before asking")  # noqa: E731
    assert sim.main([], ask=never) == 1 and "--allow-test-db" in capsys.readouterr().out  # DATABASE_URL is a *_test database here
    assert sim.main(["--new-database", "x_test"], ask=never) == 1
    assert sim.main(["--new-database", "a`; DROP"], ask=never) == 1 and "không hợp lệ" in capsys.readouterr().out
    assert sim.main(["--serve", "x_test"], ask=never) == 1
    monkeypatch.setattr(sim, "create_database", never)
    assert sim.main(["--new-database", "is_backend_history"], ask=lambda _: "sai") == 1 and "Đã hủy" in capsys.readouterr().out
    assert session.execute(text("SELECT COUNT(*) FROM audit_log")).scalar() == before


def test_an_existing_database_is_never_replaced(session):
    url = get_settings().database_url
    with pytest.raises(sim.Refused, match="không bao giờ ghi đè"):
        sim.create_database(url)
    assert session.execute(text("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = DATABASE()")).scalar() > 20
