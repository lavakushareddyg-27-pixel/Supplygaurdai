from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from sqlalchemy import select, text
import pytest

from backend.models import PurchaseOrder, Role
from backend.services.inventory import today
from backend.services import orders
from backend.tests.test_catalog import API, client, create, set_role


ROOT = API + "orders"


@pytest.fixture
def setup_order(client):
    supplier = create(client, "suppliers", name="Workshop", code="WS", capacity=40)
    products = [create(client, "products", name=name, sku=name) for name in ("Bolt", "Clamp")]
    links = [create(client, "supplier-products", supplier_id=supplier["id"], product_id=p["id"],
                    supplier_sku=p["sku"], capacity=25, lead_time_days=2) for p in products]
    quote = create(client, "quotations", supplier_product_id=links[0]["id"], quote_number="Q1",
                   unit_price="1.2345", currency="USD", quoted_on=str(today() - timedelta(days=8)),
                   valid_until=str(today()), minimum_quantity=5)
    payload = dict(order_number="PO-101", ordered_on=str(today() - timedelta(days=6)), supplier_id=supplier["id"],
                   expected_delivery=str(today() - timedelta(days=1)), warehouse_code="west", currency="USD",
                   items=[dict(product_id=products[0]["id"], quantity=10, unit_price="1.2345",
                               quotation_id=quote["id"]), dict(product_id=products[1]["id"], quantity=12, unit_price="2.5")])
    return payload


def add_order(client, payload):
    order = create(client, "orders", **payload)
    return f"{ROOT}/{order['id']}", order


def advance(client, path, version, status):
    return client.post(path + "/status", json=dict(expected_version=version, status=status))


def receipt(client, path, order, rows, reference="DOCK-1", delivered=None):
    return client.post(path + "/receipts", json=dict(expected_version=order["version"], reference=reference,
        delivered_on=str(delivered or today()), items=[dict(item_id=item, quantity=qty) for item, qty in rows]))


def ship(client, payload):
    path, order = add_order(client, payload)
    for status in ("confirmed", "shipped"):
        result = advance(client, path, order["version"], status)
        assert result.status_code == 200, result.text
        order = result.json()
    return path, order


def test_draft_crud_and_decimal_totals(client, setup_order):
    path, order = add_order(client, setup_order)
    assert order["total"] == "42.3450" and len(order["items"]) == 2
    assert not order["overdue"]
    assert client.post(ROOT, json=setup_order).status_code == 409
    assert client.patch(path, json={"expected_version": 1, "order_number": "NEW"}).status_code == 200
    line = path + "/items/" + str(order["items"][0]["id"])
    assert client.get(line).json()["unit_price"] == "1.2345"
    assert client.patch(line, json={"expected_version": 2, "quantity": 11}).json()["subtotal"] == "13.5795"
    assert client.delete(line + "?expected_version=3").status_code == 204
    assert client.get(line).status_code == 404
    assert client.post(path + "/items", json={**setup_order["items"][0], "expected_version": 4}).status_code == 201
    assert len(client.get(path + "/items").json()) == 2
    assert client.delete(path + "?expected_version=5").status_code == 204
    assert client.get(ROOT).json()["total"] == 0
    assert client.get(ROOT + "?archived=true").json()["total"] == 1
    assert client.get(path).json()["total"] == "42.3450"


def test_validation_and_quote_recheck(client, setup_order, monkeypatch):
    for field, value in [("currency", "INR"), ("ordered_on", str(today()+timedelta(days=1))),
                         ("expected_delivery", str(today()-timedelta(days=5)))]:
        assert client.post(ROOT, json={**setup_order, field: value}).status_code == 422
    for changes in ({"quantity": 26}, {"quantity": 4}, {"unit_price": "1.5"}, {"unit_price": "0"},
                    {"product_id": 999}, {"quotation_id": 999}, {"quantity": 0}, {"currency": "INR"}):
        lines = [{**setup_order["items"][0], **changes}, setup_order["items"][1]]
        assert client.post(ROOT, json={**setup_order, "items": lines}).status_code == 422
    lines = [{**line, "quantity": 22} for line in setup_order["items"]]
    assert client.post(ROOT, json={**setup_order, "items": lines}).status_code == 422
    path, order = add_order(client, setup_order)
    tomorrow = today() + timedelta(days=1)
    monkeypatch.setattr(orders, "today", lambda: tomorrow)
    assert advance(client, path, order["version"], "confirmed").status_code == 422
    assert client.get(path).json()["version"] == 1
    assert advance(client, path, 1, "cancelled").status_code == 200
    assert advance(client, path, 2, "confirmed").status_code == 409


def test_partial_delivery_inventory_and_history(client, setup_order):
    path, order = ship(client, setup_order)
    assert order["overdue"]
    a, b = [line["id"] for line in order["items"]]
    assert advance(client, path, 3, "cancelled").status_code == 409
    assert receipt(client, path, order, [(a,11)]).status_code == 422
    assert receipt(client, path, order, [(a,1),(a,1)]).status_code == 422
    assert receipt(client, path, order, [(a,1)], delivered=today()+timedelta(days=1)).status_code == 422
    partial = receipt(client, path, order, [(a,4)]).json()
    assert partial["status"] == "partially_delivered" and partial["actual_delivery"] is None and partial["overdue"]
    assert receipt(client, path, partial, [(a,4)], "dock-1").status_code == 409
    complete = receipt(client, path, partial, [(a,6),(b,12)], "DOCK-2", today()-timedelta(days=1)).json()
    assert complete["status"] == "delivered" and complete["actual_delivery"] == str(today())
    assert not complete["overdue"]
    assert [e["status"] for e in complete["status_history"]] == [
        "delivered", "partially_delivered", "shipped", "confirmed", "draft"]
    assert len(complete["receipts"]) == 2
    client.app.state.engine.dispose()
    assert sorted(row["on_hand"] for row in client.get(API+"inventory").json()["items"]) == [10, 12]
    ids = {e["id"] for e in client.get(API+"inventory/transactions?kind=receipt").json()["items"]}
    assert ids == {i["inventory_transaction_id"] for r in complete["receipts"] for i in r["items"]}


def test_receipt_rolls_back_all_lines(client, setup_order):
    path, order = ship(client, setup_order)
    a, b = [line["id"] for line in order["items"]]
    with client.app.state.engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("ALTER TABLE order_receipt_items ADD CONSTRAINT reject_line "
                              f"CHECK (item_id <> {b})"))
        else:
            conn.execute(text("CREATE TRIGGER reject_line BEFORE INSERT ON order_receipt_items "
                              f"WHEN NEW.item_id = {b} BEGIN SELECT RAISE(ABORT, 'test'); END"))
    assert receipt(client, path, order, [(a,4),(b,5)]).status_code == 409
    assert client.get(API+"inventory").json()["total"] == 0
    assert client.get(API+"inventory/transactions").json()["total"] == 0
    assert client.get(path).json() == order


def test_concurrent_receipts_commit_once(client, setup_order):
    path, order = ship(client, setup_order)
    line = order["items"][0]["id"]
    barrier = Barrier(2, timeout=8)
    def post(_):
        barrier.wait()
        return receipt(client, path, order, [(line,7)]).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(post, [1,2])) == [201,409]
    assert client.get(path).json()["items"][0]["received_quantity"] == 7
    assert client.get(API+"inventory/transactions?kind=receipt").json()["total"] == 1


def test_filters_and_permissions(client, setup_order):
    path, order = ship(client, setup_order)
    add_order(client, {**setup_order, "order_number": "PO-102"})
    assert client.get(ROOT+"?q=clamp&sort=order_number&direction=asc&page_size=1&page=2").json()["items"][0]["order_number"] == "PO-102"
    assert client.get(ROOT+"?status=shipped&overdue=true").json()["total"] == 1
    assert client.get(ROOT+"?overdue=false").json()["total"] == 1
    assert client.get(ROOT+"?q=%25").json()["total"] == 0
    set_role(client, Role.ANALYST)
    assert client.get(path).status_code == 200
    assert client.get(path+"/receipts").status_code == 200
    for method, target in [("POST", ROOT), ("PATCH", path), ("DELETE", path), ("POST", path+"/items"),
                           ("POST", path+"/receipts"), ("POST", path+"/status")]:
        assert client.request(method, target, json={}).status_code == 403
    set_role(client, Role.ADMINISTRATOR)
    assert client.post(path+"/receipts", headers={"Origin":"https://example.org"}, json={}).status_code == 403
    assert receipt(client, path, order, [(order["items"][0]["id"],1)]).status_code == 201
    assert client.post(API+"auth/logout").status_code == 204
    assert client.get(ROOT).status_code == 401


def test_migrated_submitted_order_can_schedule_and_ship(client):
    from backend.seed import seed_database

    seed_database(client.app.state.engine)
    with client.app.state.engine.connect() as conn:
        assert conn.execute(select(PurchaseOrder.status)).scalars().all() == ["submitted", "submitted"]
    path = ROOT + "/1"
    order = client.get(path).json()
    assert order["status"] == "confirmed" and order["is_synthetic"] and order["expected_delivery"] is None
    assert advance(client, path, 1, "shipped").status_code == 422
    assert client.patch(path, json={"expected_version": 1, "expected_delivery": str(today()),
                                    "warehouse_code": "SYN-WH-EAST"}).status_code == 200
    assert advance(client, path, 2, "shipped").status_code == 200
