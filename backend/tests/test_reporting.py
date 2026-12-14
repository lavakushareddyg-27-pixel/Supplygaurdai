from sqlalchemy import update

from backend.models import PurchaseOrder, Role
from backend.seed import seed_database
from backend.tests.test_catalog import API, client, set_role
from backend.tests.test_disruptions import analyze
from backend.tests.test_negotiations import prepare


def test_reporting_scopes_and_amounts(client):
    assert client.get(API + "reports?section=orders").json()["rows"] == []
    seed_database(client.app.state.engine)
    snapshot = client.get(API + "analytics?source=synthetic").json()
    assert snapshot["open_values"] == {"USD": "403.6400"}
    assert snapshot["schedule"] == {"No due date": 2}
    assert snapshot["panels"]["inventory"]["total"] == 3
    assert snapshot["panels"]["suppliers"]["counts"] == {"Active": 2}
    assert snapshot["panels"]["disruptions"]["counts"] == {"Incomplete schedule": 2}
    assert client.get(API + "analytics?source=operational").json()["open_values"] == {}
    with client.app.state.engine.begin() as conn:
        conn.execute(update(PurchaseOrder).where(PurchaseOrder.order_number == "SYN-PO-002").values(currency="EUR"))
    assert client.get(API + "analytics").json()["open_values"] == {"USD": "353.6400", "EUR": "50.0000"}
    assert client.get(API + "reports?section=users").status_code == 422
    assert client.get(API + "analytics?source=invalid").status_code == 422
    client.cookies.clear()
    assert client.get(API + "analytics").status_code == 401
    assert client.get(API + "reports?section=inventory").status_code == 401


def test_reporting_workflows_and_privacy(client):
    seed_database(client.app.state.engine)
    case = client.get(API + "disruptions").json()[0]
    assert analyze(client, case).is_success
    assert client.get(API + "reports?section=disruptions").json()["rows"][0]["Review"] == "Pending"
    body, _ = prepare(client)
    assert client.post(API + "negotiations", json=body).is_success
    url = API + "reports?section=negotiations"
    assert client.get(url).json()["rows"][0]["Supplier"] == "Selected"
    set_role(client, Role.ANALYST)
    assert client.get(url).json()["rows"] == [{"Decision": "Pending", "Drafts": 1, "Source": "Operational"}]
    panels = client.get(API + "analytics").json()["panels"]
    assert panels["negotiations"]["counts"] == {"Pending": 1}
    assert panels["agent-activity"]["counts"] == {"Rules": 1, "Local fallback": 3}
    steps = client.get(API + "reports?section=agent-activity&source=synthetic").json()["rows"]
    assert len(steps) == 3
    assert set(steps[0]) == {"Recorded (UTC)", "Workflow", "Record", "Agent", "Provider", "Source"}
