from datetime import timedelta

from sqlalchemy import update

from backend.llm import groq
from backend.models import Role, SupplierQuotation
from backend.services.inventory import today
from backend.tests.test_catalog import API, client, create, set_role
from backend.tests.test_procurement import offer


ROOT = API + "negotiations"


def prepare(client, objective="cost"):
    pid = create(client, "products", sku="G", name="Gear")["id"]
    selected = offer(client, pid, "Selected", 20, 4, "10.1234")
    other = offer(client, pid, "Competitor", 15, 3, "8.1111")
    offer(client, pid, "Small", 5, 1, "1")
    offer(client, pid, "Minimum", 20, 1, "2", minimum=11)
    offer(client, pid, "Late", 30, 6, "1")
    offer(client, pid, "Currency", 20, 0, "1", currency="INR")
    offer(client, pid, "Express", 20, 1, "12")
    request = dict(product_id=pid, quantity=20, currency="USD", objective=objective,
                   deadline=str(today() + timedelta(days=5)))
    result = client.post(API + "procurement/optimize", json=request).json()
    return dict(request=request, offer_signature=result["offer_signature"],
                quote_id=selected["id"], units=10), other["id"]


def test_negotiation_privacy_decision_and_replay(client, monkeypatch):
    body, _ = prepare(client)
    calls = []

    def advise(settings, prompt, facts):
        calls.append(facts)
        return "Confirm price and delivery together."

    monkeypatch.setattr(groq, "complete", advise)
    row = client.post(ROOT, json=body).json()
    assert row["decision"] == "pending"
    assert row["proposal"]["provider"] == "Groq"
    assert row["proposal"]["terms"]["target"] == "8.1111"
    assert row["proposal"]["terms"]["difference"] == "20.1230"
    assert row["proposal"]["terms"]["quoted_total"] == "101.2340"
    assert {q["supplier"] for q in row["evidence"]["competitors"]} == {"Competitor", "Express"}
    assert "Competitor" not in row["proposal"]["message"]
    assert "8.1111" in row["proposal"]["message"]
    assert "Selected" not in str(calls) and "8.1111" not in str(calls)
    assert calls[0]["comparable_suppliers"] == 2
    assert client.post(ROOT, json=body).json()["id"] == row["id"] and len(calls) == 1
    path = f"{ROOT}/{row['id']}"
    assert client.post(path + "/decision", json={"decision":"approved"}).json()["decision"] == "approved"
    assert client.post(path + "/decision", json={"decision":"rejected"}).status_code == 409
    assert client.get(path).json()["record"]["reviewer_id"]
    assert len(client.get(ROOT).json()) == 1
    assert client.get(API + "orders").json()["total"] == 0


def test_expedite_fallback_and_rejection(client):
    body, _ = prepare(client, "fastest")
    row = client.post(ROOT, json=body).json()
    assert row["proposal"]["provider"] == "Local fallback"
    terms = row["proposal"]["terms"]
    assert terms["ask"] == "expedite" and terms["target"] is None
    assert terms["arrival"] == str(today()+timedelta(days=1))
    path = f"{ROOT}/{row['id']}/decision"
    assert client.post(path, json={"decision":"rejected"}).json()["decision"] == "rejected"


def test_invalid_quantity_authorization_and_stale_benchmark(client):
    body, other = prepare(client)
    for change in ({"units": 0}, {"units":21}, {"quote_id":999}, {"price":"1"}):
        assert client.post(ROOT, json={**body, **change}).status_code == 422
    row = client.post(ROOT, json=body).json()
    path = f"{ROOT}/{row['id']}"
    with client.app.state.engine.begin() as conn:
        conn.execute(update(SupplierQuotation).where(SupplierQuotation.id == other).values(
            quoted_on=today()-timedelta(days=4), valid_until=today()-timedelta(days=1)))
    assert client.post(ROOT, json=body).status_code == 409
    assert not client.get(path).json()["current"]
    assert client.post(path+"/decision", json={"decision":"approved"}).status_code == 409
    set_role(client, Role.ANALYST)
    assert client.get(ROOT).status_code == client.get(path).status_code == 403
    assert client.post(ROOT, json=body).status_code == 403
    assert client.post(path+"/decision", json={"decision":"approved"}).status_code == 403
    client.cookies.clear()
    assert client.get(ROOT).status_code == 401


def test_single_supplier_does_not_compete_with_itself(client):
    pid = create(client, "products", sku="SP", name="Spacers")["id"]
    selected = offer(client, pid, "Solo", 30, 2, "9")
    create(client, "quotations", supplier_product_id=selected["supplier_product_id"], quote_number="Q2",
           unit_price="1", currency="USD", quoted_on=str(today()))
    request = dict(product_id=pid, quantity=10, currency="USD")
    result = client.post(API + "procurement/optimize", json=request).json()
    row = client.post(ROOT, json=dict(request=request, offer_signature=result["offer_signature"],
                                      quote_id=selected["id"], units=10)).json()
    assert not row["evidence"]["competitors"]
    assert row["proposal"]["terms"]["ask"] == "best_terms"
    assert row["proposal"]["terms"]["target"] is None
