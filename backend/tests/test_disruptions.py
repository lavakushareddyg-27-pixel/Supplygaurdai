from dataclasses import replace
from datetime import timedelta

from backend.auth.security import Role
from backend.llm import groq
from backend.services.inventory import today
from backend.tests.test_catalog import API, client, create, set_role
from backend.tests.test_inventory import stock, move
from backend.tests.test_orders import setup_order, ship, receipt
from backend.seed import seed_database

ROOT = API + "disruptions"


def test_missing_schedule_provider_failure_and_rejection(client, monkeypatch):
    seed_database(client.app.state.engine)
    case = client.get(ROOT).json()[0]
    assert case["kind"] == "Incomplete schedule" and case["synthetic"]
    assert case["facts"]["days_overdue"] is None
    assert "Warehouse missing" in case["gaps"]
    calls = []
    monkeypatch.setattr(groq, "complete", lambda config, prompt, facts: calls.append(facts))
    review = analyze(client, case).json()
    assert len(calls) == 1
    assert review["analysis"]["steps"][-1]["provider"] == "Local fallback"
    response = client.post(f"{ROOT}/{review['id']}/decision", json={"decision": "rejected"})
    assert response.json()["decision"] == "rejected"
    assert client.get(ROOT).json()[0]["review"]["decision"] == "rejected"


def analyze(client, case):
    return client.post(ROOT + "/analyze", json={"fingerprint": case["fingerprint"]})


def test_stock_review_roles_decision_and_refresh(client, stock):
    assert client.get(ROOT).json() == []
    assert move(client, "withdrawal", 8, 1).status_code == 201
    case, = client.get(ROOT).json()
    assert case["kind"] == "Safety stock reached"
    set_role(client, Role.ANALYST)
    assert analyze(client, case).status_code == 403
    set_role(client, Role.PROCUREMENT_MANAGER)
    review = analyze(client, case).json()
    assert review["decision"] == "pending"
    assert review["analysis"]["steps"][-1]["provider"] == "Local fallback"
    assert analyze(client, case).json()["id"] == review["id"]
    path = f"{ROOT}/{review['id']}/decision"
    set_role(client, Role.ANALYST)
    assert client.post(path, json={"decision": "approved"}).status_code == 403
    set_role(client, Role.ADMINISTRATOR)
    assert client.post(path, json={"decision": "approved"}).json()["decision"] == "approved"
    assert client.post(path, json={"decision": "rejected"}).status_code == 409
    assert move(client, "receipt", 9, 2).status_code == 201
    assert client.get(ROOT).json() == []
    assert analyze(client, case).status_code == 409
    activity, = client.get(ROOT + "/activity").json()
    assert not activity["current"] and activity["review"]["reviewer_id"]
    client.cookies.clear()
    assert client.get(ROOT).status_code == 401


def test_delivery_analysis_and_stale_decision(client, setup_order, monkeypatch):
    path, order = ship(client, setup_order)
    case, = client.get(ROOT).json()
    assert case["kind"] == "Overdue delivery" and case["facts"]["days_overdue"] == 1
    settings = client.app.state.settings
    client.app.state.settings = replace(settings, groq_api_key="test-only")
    calls = []

    def complete(config, prompt, facts):
        assert "Workshop" not in str(facts) and "PO-101" not in str(facts)
        calls.append(facts)
        return "Receipt is pending." if len(calls) == 1 else "Contact the supplier."

    monkeypatch.setattr(groq, "complete", complete)
    review = analyze(client, case).json()
    assert calls[1]["impact_summary"] == "Receipt is pending."
    assert [s["agent"] for s in review["analysis"]["steps"]] == ["Triage", "Impact", "Recommendation"]
    assert review["analysis"]["recommendation"] == "Contact the supplier."
    assert receipt(client, path, order, [(order["items"][0]["id"], 10)]).status_code == 201
    assert client.post(f"{ROOT}/{review['id']}/decision", json={"decision": "approved"}).status_code == 409
    updated, = client.get(ROOT).json()
    assert updated["facts"]["outstanding_lines"] == 1 and updated["review"] is None


def test_coverage_before_delivery_and_zero_demand(client, setup_order):
    setup_order["expected_delivery"] = str(today() + timedelta(days=7))
    ship(client, setup_order)
    for line, demand in zip(setup_order["items"], ("2", "0")):
        create(client, "inventory", product_id=line["product_id"], warehouse_code="west",
               on_hand=10, reserved=0, daily_demand=demand, demand_source="observed")
    case, = client.get(ROOT).json()
    assert case["kind"] == "Stockout before delivery"
    assert case["facts"]["scheduled_inbound"]
    assert case["priority"] == "High"
