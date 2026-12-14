from datetime import timedelta
import json

import httpx2
import pytest
from sqlalchemy.orm import Session

from backend.config import Settings
from backend.llm import groq
from backend.models import PurchaseOrder, Role
from backend.services.inventory import today
from backend.tests.test_catalog import client, set_role
from backend.tests.test_orders import add_order, setup_order, ship


def test_review_access_and_local_checks(client, setup_order):
    path, order = ship(client, setup_order)
    url = path + "/review?expected_version=" + str(order["version"])
    result = client.post(url).json()
    assert result["flags"] == ["Delivery overdue"]
    assert result["prior_orders"] == 0 and result["supplier_median_days"] is None
    assert result["provider"] == "disabled" and result["advice"] is None
    assert client.get(path).json() == order
    assert client.post(path + "/review?expected_version=1").status_code == 409
    set_role(client, Role.ANALYST)
    assert client.post(url).status_code == 403
    client.cookies.clear()
    assert client.post(url).status_code == 401


def test_history_and_provider_payload(client, setup_order, monkeypatch):
    path, order = add_order(client, setup_order)
    with Session(client.app.state.engine) as db:
        current = db.get(PurchaseOrder, order["id"])
        for index, days in enumerate([7, 9, 10, 1, 2]):
            end = today() if index == 3 else today() - timedelta(days=10)
            db.add(PurchaseOrder(order_number=f"Earlier-{index}", supplier_id=current.supplier_id,
                                 created_by_id=current.created_by_id, currency="USD", status="received",
                                 workflow_status="delivered", actual_delivery=end, is_synthetic=index == 4,
                                 ordered_on=end - timedelta(days=days)))
        db.commit()

    def post(url, headers, json, timeout):
        assert headers["Authorization"] == "Bearer test-token"
        assert url == "https://api.groq.com/openai/v1/chat/completions"
        assert json["model"] == "openai/gpt-oss-20b"
        assert "Workshop" not in str(json) and "PO-101" not in str(json)
        assert "1.2345" not in str(json)
        return httpx2.Response(200, request=httpx2.Request("POST", url),
            json={"choices": [{"finish_reason": "stop", "message": {"content": "Confirm timing."}}]})

    monkeypatch.setattr(groq.httpx2, "post", post)
    client.app.state.settings = Settings(groq_api_key="test-token", jwt_secret=client.app.state.settings.jwt_secret)
    result = client.post(path + "/review?expected_version=1").json()
    assert result["prior_orders"] == 3 and result["supplier_median_days"] == 9
    assert result["planned_days"] == 5 and "Delivery window shorter than supplier median" in result["flags"]
    assert result["advice"] == "Confirm timing." and result["provider"] == "groq"
    assert "test-token" not in json.dumps(result)


@pytest.mark.parametrize("status,body", [
    (429, {}), (401, {}), (200, {"choices": []}),
    (200, {"choices": [{"finish_reason": "stop", "message": {"content": "90% late"}}]}),
])
def test_provider_errors_preserve_checks(client, setup_order, monkeypatch, status, body):
    path, order = add_order(client, setup_order)
    client.app.state.settings = Settings(groq_api_key="test-token", jwt_secret=client.app.state.settings.jwt_secret)
    monkeypatch.setattr(groq.httpx2, "post", lambda url, **kw: httpx2.Response(
        status, json=body, request=httpx2.Request("POST", url)))
    result = client.post(path + "/review?expected_version=1").json()
    assert result["provider"] == "unavailable" and result["advice"] is None
    assert result["flags"] == ["Draft date has passed"]
