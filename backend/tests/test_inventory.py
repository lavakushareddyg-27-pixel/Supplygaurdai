from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from threading import Barrier

from alembic import command
from alembic.config import Config
import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError

from backend.database import create_database_engine
from backend.models import Inventory, Role
from backend.seed import seed_database
from backend.services import inventory
from backend.tests.test_catalog import API, CONFIG, client, create, set_role


ROOT = API + "inventory"
ITEM = ROOT + "/1"
MOVES = ITEM + "/transactions"


@pytest.fixture
def stock(client):
    product = create(client, "products", name="Inventory test", sku="TEST-01")
    return create(client, "inventory", product_id=product["id"], warehouse_code=" west ",
                  on_hand=12, reserved=2, daily_demand="2.5", demand_source="observed",
                  safety_stock=2, reorder_level=5)


def move(client, kind, quantity, version, **extra):
    return client.post(MOVES, json=dict(kind=kind, quantity=quantity, expected_version=version, **extra))


def test_movements_balances_history_and_product_availability(client, stock, monkeypatch):
    monkeypatch.setattr(inventory, "today", lambda: date(2026, 12, 30))
    assert stock["warehouse_code"] == "WEST"
    assert stock["coverage_days"] == "4.00"
    assert client.get(ITEM).json()["estimated_stockout"] == "2027-01-03"
    cases = [
        ("receipt", 3, 15, 2, "healthy"),
        ("reservation", 8, 15, 10, "low"),
        ("withdrawal", 3, 12, 10, "critical"),
        ("release", 10, 12, 0, "healthy"),
        ("adjustment", -12, 0, 0, "out"),
        ("adjustment", 1, 1, 0, "critical"),
    ]
    for version, (kind, quantity, hand, reserved, risk) in enumerate(cases, 1):
        response = move(client, kind, quantity, version, note="Test count")
        assert response.status_code == 201, response.text
        row = response.json()
        assert row["on_hand"] == hand and row["reserved"] == reserved
        assert row["available"] == hand - reserved
        assert row["version"] == version + 1 and row["risk"] == risk
        assert row["low_stock"] == (risk != "healthy")
        assert client.get(ROOT + "?risk=alert").json()["total"] == int(row["low_stock"])
        assert client.get(API + "products/1").json()["available_quantity"] == row["available"]
        if risk == "out":
            assert row["estimated_stockout"] == "2026-12-30"
    client.app.state.engine.dispose()
    assert client.get(ITEM).json()["estimated_stockout"] == "2026-12-31"
    events = client.get(MOVES).json()["items"]
    assert [e["version"] for e in events] == list(range(7, 0, -1))
    assert sum(e["on_hand_delta"] for e in events) == 1
    assert sum(e["reserved_delta"] for e in events) == 0
    assert events[-1]["kind"] == "opening"
    assert all(e["actor_name"] == "Catalog Test" for e in events)


def test_planning_zero_unknown_demand_and_rounding(client, stock):
    def plan(**details):
        return client.patch(ITEM, json={"expected_version": client.get(ITEM).json()["version"], **details})
    for demand, source in [(0, "observed"), (None, None)]:
        result = plan(daily_demand=demand, demand_source=source).json()
        assert result["estimated_stockout"] is None and result["coverage_days"] is None
        assert result["demand_source"] == source
    result = plan(daily_demand="9.9999", demand_source="simulated").json()
    assert result["coverage_days"] == "1.00"
    assert (date.fromisoformat(result["estimated_stockout"]) - inventory.today()).days == 2
    assert client.get(MOVES + "?kind=planning").json()["total"] == 3
    for invalid in ({"safety_stock": 7}, {"reorder_level": -1}, {"on_hand": 50}, {"reserved": 1},
                    {"daily_demand": -1}, {"daily_demand": "0.00001"}, {"demand_source": "inferred"},
                    {"daily_demand": None}, {"warehouse_code": "NEW"}, {"product_id": 10}):
        assert plan(**invalid).status_code == 422
    assert inventory.projection(2_147_483_647, Decimal("0.0001"), inventory.today())[1] is None
    assert client.get(ITEM).json()["version"] == 4


def test_invalid_movements_are_atomic(client, stock):
    for kind, qty in [("withdrawal", 11), ("reservation", 11), ("release", 3), ("receipt", -1),
                      ("adjustment", 0), ("withdrawal", -2), ("receipt", 0), ("receipt", 2**31-1),
                      ("adjustment", -11), ("receipt", True), ("receipt", 1.5), ("other", 1)]:
        response = move(client, kind, qty, 1, note="Invalid")
        assert response.status_code == 422, response.text
    assert move(client, "adjustment", -1, 1).status_code == 422
    assert client.get(ITEM).json() == stock
    assert client.get(MOVES).json()["total"] == 1
    assert client.post(ROOT, json={"product_id": 1, "warehouse_code": "wEsT"}).status_code == 409
    assert client.post(ROOT, json={"product_id": 777, "warehouse_code": "other"}).status_code == 404
    assert client.post(ROOT, json={"product_id": 1, "warehouse_code": "other", "reserved": 1}).status_code == 422
    assert client.post(ROOT, json={"product_id": 1, "warehouse_code": "east", "daily_demand": 2}).status_code == 422
    assert client.get(ROOT + "/999/transactions").status_code == 404


def test_history_failure_rolls_back_balance(client, stock):
    with client.app.state.engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("ALTER TABLE inventory_transactions ADD CONSTRAINT reject_history "
                              "CHECK (false) NOT VALID"))
        else:
            conn.execute(text("CREATE TRIGGER reject_history BEFORE INSERT ON inventory_transactions "
                              "BEGIN SELECT RAISE(ABORT, 'test failure'); END"))
    assert move(client, "receipt", 9, 1).status_code == 409
    client.app.state.engine.dispose()
    assert client.get(ITEM).json() == stock
    assert client.get(MOVES).json()["total"] == 1


def test_simultaneous_reservations_and_stale_writes(client, stock, monkeypatch):
    barrier = Barrier(2, timeout=8)
    original = inventory.validate

    def coordinate(values):
        original(values)
        barrier.wait()

    monkeypatch.setattr(inventory, "validate", coordinate)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: move(client, "reservation", 7, 1), [1, 2]))
    assert sorted(r.status_code for r in responses) == [201, 409]
    assert client.get(ITEM).json()["reserved"] == 9
    assert client.get(MOVES).json()["total"] == 2
    assert move(client, "release", 1, 1).status_code == 409
    assert client.patch(ITEM, json={"expected_version": 1, "safety_stock": 1}).status_code == 409
    assert client.delete(ITEM + "?expected_version=1").status_code == 409


def test_archive_restore_retains_history(client, stock):
    assert client.delete(ITEM + "?expected_version=1").status_code == 409
    assert move(client, "release", 2, 1).status_code == 201
    assert move(client, "withdrawal", 12, 2).status_code == 201
    assert client.delete(ITEM + "?expected_version=3").status_code == 204
    assert client.get(API + "products/1").json()["available_quantity"] is None
    assert client.get(ROOT).json()["total"] == 0
    archived = client.get(ROOT + "?status=archived").json()["items"][0]
    assert archived["risk"] == "archived"
    assert move(client, "receipt", 1, 4).status_code == 409
    restored = client.patch(ITEM, json={"expected_version": 4, "is_active": True})
    assert restored.status_code == 200 and restored.json()["risk"] == "out"
    assert client.get(ROOT).json()["summary"]["out_of_stock"] == 1
    assert client.get(MOVES).json()["total"] == 5


def test_roles_origin_and_authentication(client, stock):
    set_role(client, Role.ANALYST)
    for path in (ROOT, ITEM, ROOT + "/transactions", MOVES):
        assert client.get(path).status_code == 200
    for method, path in [("POST", ROOT), ("POST", MOVES), ("PATCH", ITEM), ("DELETE", ITEM)]:
        assert client.request(method, path, json={}).status_code == 403
    set_role(client, Role.ADMINISTRATOR)
    assert client.post(MOVES, headers={"Origin": "https://example.net"}, json={}).status_code == 403
    assert move(client, "reservation", 1, 1).status_code == 201
    client.post(API + "auth/logout")
    assert client.get(ROOT).status_code == 401
    assert move(client, "receipt", 2, 2).status_code == 401


def test_filters_summary_and_seed_provenance(client, stock):
    seed_database(client.app.state.engine)
    results = client.get(ROOT + "?q=syn&warehouse_code=syn-wh-east&page_size=1&page=2").json()
    assert results["total"] == 2
    assert len(results["items"]) == 1 and results["items"][0]["is_synthetic"]
    assert results["summary"] == dict(active_records=4, warehouses=3, synthetic_records=3,
                                      low_stock=0, out_of_stock=0, unassessed=3)
    assert client.get(ROOT + "?risk=unassessed").json()["total"] == 3
    assert client.get(ROOT + "?q=TEST-01").json()["total"] == 1
    assert client.get(ROOT + "/transactions?kind=opening&q=west").json()["total"] == 2
    assert client.get(ROOT + "?q=%25").json()["total"] == 0
    assert client.get(ROOT + "?page_size=101").status_code == 422
    assert client.patch(ROOT + "/2", json={"daily_demand": 1, "demand_source": "observed",
                                           "expected_version": 1}).status_code == 422
    with pytest.raises(IntegrityError), client.app.state.engine.begin() as conn:
        conn.execute(update(Inventory).where(Inventory.id == 1).values(reorder_level=1))


def test_upgrade_preserves_existing_stock(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path.as_posix()}/upgrade.db")
    config = Config(str(CONFIG))
    command.upgrade(config, "0003")
    engine = create_database_engine()
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO products (sku, name, is_synthetic) VALUES ('X', 'Test', TRUE)"))
        conn.execute(text("INSERT INTO inventory (product_id,warehouse_code,on_hand,reserved) "
                          "VALUES (1,'ABC',39,7)"))
    command.upgrade(config, "head")
    with engine.connect() as conn:
        row = conn.execute(select(Inventory)).one()
        assert (row.on_hand, row.reserved, row.version, row.is_synthetic) == (39, 7, 1, True)
        assert row.daily_demand is None
        assert conn.execute(text("SELECT kind, on_hand, reserved, actor_id FROM inventory_transactions")).one() == (
            "opening", 39, 7, None
        )
        assert not conn.execute(text("PRAGMA foreign_key_check")).all()
    engine.dispose()
