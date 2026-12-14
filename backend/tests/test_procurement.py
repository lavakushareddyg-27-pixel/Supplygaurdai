from datetime import timedelta
from decimal import Decimal
from itertools import product
from random import Random

from sqlalchemy import update

from backend.models import Role, SupplierQuotation
from backend.optimization.sourcing import allocate
from backend.seed import seed_database
from backend.services.inventory import today
from backend.tests.test_catalog import API, client, create, set_role
from backend.tests.test_orders import setup_order, ship, receipt

ROOT = API + "procurement"


def offer(client, pid, name, capacity, days, price, minimum=1, currency="USD"):
    supplier = create(client, "suppliers", name=name, code=name, capacity=capacity)
    mapping = create(client, "supplier-products", supplier_id=supplier["id"], product_id=pid,
                     supplier_sku=name, lead_time_days=days, capacity=capacity)
    return create(client, "quotations", supplier_product_id=mapping["id"], quote_number=name,
                  unit_price=price, minimum_quantity=minimum, currency=currency, quoted_on=str(today()),
                  valid_until=str(today()))


def test_split_drafts_stale_and_atomic(client):
    pid = create(client, "products", name="Gear", sku="G")["id"]
    q = offer(client, pid, "Alpha", 8, 5, "1.1234")
    offer(client, pid, "Beta", 8, 2, "2.0001", 4)
    offer(client, pid, "Fast", 10, 1, "5")
    body = dict(product_id=pid, quantity=10, currency="USD")
    result = client.post(ROOT + "/optimize", json=body).json()
    assert [line["units"] for line in result["plan"]["lines"]] == [6, 4]
    assert result["plan"]["total"] == "14.7408"
    fastest = client.post(ROOT + "/optimize", json={**body, "objective": "fastest"}).json()
    assert fastest["plan"]["total"] == "50.0000"
    draft = dict(request=body, signature=result["signature"], warehouse_code="east", reference="BUY")
    assert client.post(ROOT + "/drafts", json={**draft, "signature": fastest["signature"]}).status_code == 409
    # Conflict on the second draft must roll back the first.
    create(client, "orders", order_number="BUY-2", supplier_id=1, currency="USD",
           ordered_on=str(today()), expected_delivery=str(today()+timedelta(days=8)), warehouse_code="east")
    assert client.post(ROOT + "/drafts", json=draft).status_code == 409
    assert client.get(API + "orders").json()["total"] == 1
    draft["reference"] = "VALID"
    created = client.post(ROOT + "/drafts", json=draft)
    assert created.status_code == 201 and len(created.json()) == 2
    for item in created.json():
        order = client.get(API + "orders/" + str(item["id"])).json()
        assert order["status"] == "draft" and order["items"][0]["quotation_id"]
    assert client.post(ROOT + "/drafts", json=draft).status_code == 409
    assert client.patch(API + "quotations/" + str(q["id"]), json={"unit_price":"2.1"}).status_code == 200
    assert client.post(ROOT + "/drafts", json={**draft,"reference":"NEW"}).status_code == 409


def test_partial_disruption_requires_alternative(client, setup_order):
    path, order = ship(client, setup_order)
    first = order["items"][0]
    assert receipt(client, path, order, [(first["id"], 4)]).status_code == 201
    key = client.get(API + "disruptions").json()[0]["fingerprint"]
    context = client.get(ROOT, params={"case":key}).json()["context"]
    assert context["quantities"][str(first["product_id"])] == 6
    offer(client, first["product_id"], "Other", 10, 0, "3.85")
    body = dict(product_id=first["product_id"], quantity=6, currency="USD", case=key)
    assert client.post(ROOT + "/optimize", json=body).status_code == 422
    body["exclude_supplier_id"] = context["supplier_id"]
    plan = client.post(ROOT + "/optimize", json=body).json()["plan"]
    assert plan["lines"][0]["supplier"] == "Other"
    assert client.post(ROOT + "/optimize", json={**body,"quantity":7}).status_code == 422
    assert receipt(client, path, client.get(path).json(), [(first["id"], 1)], "dock-2").status_code == 201
    assert client.post(ROOT + "/optimize", json=body).status_code == 409


def test_exclusions_deadline_currency_and_permissions(client):
    pid = create(client, "products", name="Gear", sku="G")["id"]
    offer(client, pid, "Wrong", 10, 0, "1", currency="INR")
    offer(client, pid, "Late", 10, 2, "1")
    offer(client, pid, "Small", 5, 0, "1")
    q = offer(client, pid, "Expired", 10, 0, "1")
    with client.app.state.engine.begin() as conn:
        conn.execute(update(SupplierQuotation).where(SupplierQuotation.id == q["id"]).values(
            quoted_on=today()-timedelta(days=3), valid_until=today()-timedelta(days=1)))
    body = dict(product_id=pid, quantity=10, currency="USD", deadline=str(today()))
    response = client.post(ROOT + "/optimize", json=body).json()
    assert response["plan"] is None and len(response["eligible"]) == 1
    assert len(response["rejected"]) == 3
    assert client.post(ROOT + "/optimize", json={**body,"quantity":0}).status_code == 422
    set_role(client, Role.ANALYST)
    assert client.get(ROOT).status_code == 403
    assert client.post(ROOT + "/optimize", json=body).status_code == 403
    assert client.post(ROOT + "/drafts", json={}).status_code == 403
    client.cookies.clear()
    assert client.get(ROOT).status_code == 401


def test_seed_exposes_missing_evidence(client):
    seed_database(client.app.state.engine)
    p = next(p for p in client.get(ROOT).json()["products"] if p["synthetic"])
    result = client.post(ROOT + "/optimize", json=dict(product_id=p["id"], quantity=30, currency="USD")).json()
    assert result["plan"] is None
    assert {"Capacity missing","Lead time missing","Quotation expired"} <= set(result["rejected"][0]["reasons"])


def test_optimizer_matches_exhaustive_small_orders():
    rng = Random(124)
    for _ in range(60):
        offers, choices = [], []
        for supplier in range(3):
            capacity = rng.randint(2, 5)
            days = rng.randint(0, 4)
            options = [(0, 0, 0)]
            for tier in range(2):
                minimum, price = rng.randint(1, capacity), rng.randint(1, 10)
                offers.append(dict(price=str(price), supplier_id=supplier, days=days, arrival=days,
                                   quote_id=2*supplier+tier, minimum=minimum, capacity=capacity))
                options.extend((n, price*n, days) for n in range(minimum, capacity+1))
            choices.append(options)
        qty = rng.randint(1, 14)
        feasible = [(max(days), sum(cost)) for rows in product(*choices)
                    for units, cost, days in [zip(*rows)] if sum(units) == qty]
        for objective in ("cost", "fastest"):
            plan = allocate(offers, qty, objective)
            if not feasible:
                assert plan is None
            elif objective == "fastest":
                assert (plan["arrival"], Decimal(plan["total"])) == min(feasible)
            else:
                assert Decimal(plan["total"]) == min(cost for days, cost in feasible)
