from datetime import UTC, date, datetime, timedelta
from pathlib import Path
import secrets

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.main import create_app
from backend.models import Inventory, Product, PurchaseOrder, Role, Supplier, SupplierProduct, User
from backend.seed import seed_database


API = "/api/v1/"
RESOURCES = ("suppliers", "products", "supplier-products", "quotations")
TODAY = datetime.now(UTC).date()
CONFIG = Path(__file__).resolve().parents[2] / "alembic.ini"


def set_role(client, role):
    with client.app.state.engine.begin() as conn:
        conn.execute(update(User).where(User.email == "catalog@example.com").values(role=role))


@pytest.fixture
def client(catalog_url, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", catalog_url)
    command.upgrade(Config(str(CONFIG)), "head")
    with TestClient(create_app(Settings())) as browser:
        response = browser.post(API + "auth/register", json={
            "display_name": "Catalog Test", "email": "catalog@example.com",
            "password": secrets.token_urlsafe(24),
        })
        assert response.status_code == 201
        set_role(browser, Role.PROCUREMENT_MANAGER)
        yield browser


def create(client, resource, **payload):
    result = client.post(API + resource, json=payload)
    assert result.status_code == 201, result.text
    return result.json()


@pytest.fixture
def records(client):
    supplier = create(client, "suppliers", code="test-s", name="Test supplier", capacity=150)
    product = create(client, "products", sku="test-p", name="Test product")
    mapping = create(client, "supplier-products", supplier_id=supplier["id"], product_id=product["id"],
                     supplier_sku="test-m", capacity=100, lead_time_days=3)
    quote = create(client, "quotations", supplier_product_id=mapping["id"], currency="inr",
                   unit_price="0.0150", minimum_quantity=50, quoted_on=str(TODAY),
                   valid_until=str(TODAY), quote_number="Q-1")
    return dict(zip(RESOURCES, (supplier, product, mapping, quote)))


def test_crud_and_persistence(client, records):
    assert records["quotations"]["unit_price"] == "0.0150"
    assert records["quotations"]["currency"] == "INR"
    assert records["quotations"]["status"] == "active"
    assert records["products"]["available_quantity"] is None
    assert not records["suppliers"]["is_synthetic"]
    edits = {
        "suppliers": {"name": "Edited supplier", "contact_email": "test@example.com"},
        "products": {"sku": "EDITED-SKU"},
        "supplier-products": {"lead_time_days": 0},
        "quotations": {"unit_price": "3.1000", "minimum_quantity": 70},
    }
    set_role(client, Role.ADMINISTRATOR)
    for resource, changes in edits.items():
        path = API + resource + "/" + str(records[resource]["id"])
        assert client.patch(path, json=changes).status_code == 200
        client.app.state.engine.dispose()
        assert changes.items() <= client.get(path).json().items()
        assert client.get(API + resource).json()["total"] == 1
    for resource in reversed(RESOURCES):
        path = API + resource + "/" + str(records[resource]["id"])
        assert client.delete(path).status_code == 204
        assert client.delete(path).status_code == 204
        assert client.get(path).json()["status"] == "inactive"
        assert client.patch(path, json=edits[resource]).status_code == 409


def test_permissions_and_csrf(client, records):
    set_role(client, Role.ANALYST)
    for resource in RESOURCES:
        path = API + resource
        item = path + "/" + str(records[resource]["id"])
        assert client.get(path).status_code == client.get(item).status_code == 200
        assert client.post(path, json={}).status_code == 403
        assert client.patch(item, json={}).status_code == 403
        assert client.delete(item).status_code == 403
    set_role(client, Role.ADMINISTRATOR)
    for method in ("PATCH", "DELETE"):
        assert client.request(method, API + "suppliers/1", headers={"Origin": "https://other.example"}).status_code == 403
    client.post(API + "auth/logout")
    for resource in RESOURCES:
        assert client.get(API + resource).status_code == 401
        assert client.post(API + resource, json={}).status_code == 401


def test_validation_and_duplicate_keys(client, records):
    for resource, key in (("suppliers", "code"), ("products", "sku")):
        original = records[resource][key]
        duplicate = {"name": "Other", key: f" {original.lower()} "}
        assert client.post(API + resource, json=duplicate).status_code == 409
        other = create(client, resource, name="Another", **{key: "OTHER"})
        assert client.patch(API + resource + "/" + str(other["id"]), json=duplicate).status_code == 409
    mapping = {"product_id": 1, "supplier_id": 1, "supplier_sku": "NEW"}
    assert client.post(API + "supplier-products", json=mapping).status_code == 409
    assert client.post(API + "supplier-products", json={**mapping, "product_id": 999}).status_code == 404
    for path, field, invalid in [
        ("suppliers/1", "capacity", [0, -1, 1.5, True]),
        ("suppliers/1", "contact_email", ["bad-email"]),
        ("products/1", "name", [" ", None]),
        ("supplier-products/1", "lead_time_days", [-1, 0.2]),
        ("supplier-products/1", "capacity", [151, 0]),
        ("supplier-products/1", "product_id", [2]),
        ("quotations/1", "currency", ["BAD", "XXX", "US", "123"]),
        ("quotations/1", "unit_price", [0, -1, "0.00001", "NaN", "100000000.00"]),
        ("quotations/1", "valid_until", [str(TODAY - timedelta(days=1))]),
        ("quotations/1", "quoted_on", [str(TODAY + timedelta(days=1))]),
        ("quotations/1", "minimum_quantity", [0, 101]),
        ("quotations/1", "supplier_product_id", [9]),
    ]:
        for value in invalid:
            result = client.patch(API + path, json={field: value})
            assert result.status_code == 422, (path, field, result.text)
    assert client.patch(API + "products/1", json={"unit_of_measure": "kg"}).status_code == 409
    assert client.patch(API + "suppliers/1", json={"capacity": 70}).status_code == 409
    assert client.patch(API + "supplier-products/1", json={"capacity": 30}).status_code == 409
    assert client.get(API + "quotations/1").json()["minimum_quantity"] == 50


def test_search_pagination_sort_and_filters(client, monkeypatch):
    monkeypatch.setattr("backend.services.catalog.today", lambda: date(2026, 2, 6))
    seed_database(client.app.state.engine)
    for resource, query in zip(RESOURCES, ("north", "bracket", "north", "bolt")):
        result = client.get(API + resource, params={"q": query, "page_size": 1, "direction": "desc"})
        assert result.status_code == 200
        assert result.json()["items"][0]["is_synthetic"]
    products = client.get(API + "products?sort=available_quantity&direction=desc&page_size=1").json()
    assert products["total"] == 3
    assert products["items"][0]["available_quantity"] == 160
    assert client.get(API + "products?sort=available_quantity&direction=desc&page_size=1&page=2").json()["items"][0]["available_quantity"] == 75
    result = client.get(API + "quotations?supplier_id=1&currency=USD&status=expired").json()
    assert result["total"] == 2
    assert all(row["lead_time_days"] is None for row in result["items"])
    assert client.get(API + "supplier-products?product_id=1").json()["total"] == 1
    assert client.get(API + "products?q=%25").json()["total"] == 0
    for query in ("page_size=101", "page=0", "sort=bogus", "direction=bad"):
        assert client.get(API + "products?" + query).status_code == 422
    for field in ("supplier_id", "product_id", "supplier_product_id"):
        assert client.get(API + "quotations", params={field: 2**64}).status_code == 422


def test_warehouse_stock_and_synthetic_links(client):
    engine = client.app.state.engine
    seed_database(engine)
    product = create(client, "products", sku="STOCK", name="Stock test")
    link = create(client, "supplier-products", supplier_id=1, product_id=product["id"],
                  supplier_sku="STOCK")
    quote = create(client, "quotations", supplier_product_id=link["id"], currency="USD",
                   unit_price="10", quoted_on=str(TODAY), quote_number="STOCK")
    assert link["is_synthetic"] and quote["is_synthetic"]
    assert quote["available_quantity"] is None
    with Session(engine) as db, db.begin():
        db.add(Inventory(product_id=product["id"], warehouse_code="A", on_hand=6, reserved=6))
    path = API + f'products/{product["id"]}'
    assert client.get(path).json()["available_quantity"] == 0
    with Session(engine) as db, db.begin():
        db.add_all([
            Inventory(product_id=product["id"], warehouse_code="B", on_hand=12, reserved=2),
            Inventory(product_id=product["id"], warehouse_code="C", on_hand=7, reserved=3),
        ])
    for item in (path, API + f'supplier-products/{link["id"]}', API + f'quotations/{quote["id"]}'):
        assert client.get(item).json()["available_quantity"] == 14


def test_inherited_capacity_and_expiry(client, records, monkeypatch):
    mapping = client.patch(API + "supplier-products/1", json={"capacity": None})
    assert mapping.json()["effective_capacity"] == 150
    assert client.patch(API + "suppliers/1", json={"capacity": 49}).status_code == 409
    assert client.patch(API + "quotations/1", json={"minimum_quantity": 151}).status_code == 422
    assert client.get(API + "quotations?status=active").json()["total"] == 1
    monkeypatch.setattr("backend.services.catalog.today", lambda: TODAY + timedelta(days=1))
    assert client.get(API + "quotations?status=expired").json()["total"] == 1
    assert client.get(API + "quotations?status=active").json()["total"] == 0
    assert client.patch(API + "suppliers/1", json={"capacity": 49}).status_code == 200
    assert client.get(API + "supplier-products/1").json()["effective_capacity"] == 49


@pytest.mark.parametrize("resource", ["products", "suppliers", "supplier-products"])
def test_deactivate_preserves_references_and_blocks_quotations(client, resource):
    engine = client.app.state.engine
    seed_database(engine)
    assert client.delete(API + resource + "/1").status_code == 204
    for child in ("supplier-products", "quotations"):
        assert client.get(API + child + "/1").json()["status"] == "inactive"
    result = client.post(API + "quotations", json={
        "supplier_product_id": 1, "unit_price": "2.5", "currency": "USD",
        "quoted_on": str(TODAY), "quote_number": "TEST",
    })
    assert result.status_code == 409
    with Session(engine) as db:
        assert db.get(PurchaseOrder, 1).supplier.id == 1
        assert db.get(PurchaseOrder, 1).items[0].product.id == 1
        assert db.scalar(select(func.count()).select_from(Inventory)) == 3
        assert db.get(Product, 1) and db.get(Supplier, 1)


def test_database_capacity_constraints(client, records):
    for model, fields in ((Supplier, {"capacity": 0}), (SupplierProduct, {"lead_time_days": -1})):
        with pytest.raises(IntegrityError), client.app.state.engine.begin() as connection:
            connection.execute(update(model).values(**fields))
