from dataclasses import replace
import json
from pathlib import Path
import secrets
from urllib.parse import urlsplit

import httpx2
from sqlalchemy import update

from backend import config
from backend.llm import groq
from backend.models import PurchaseOrder, Role
from backend.seed import seed_database
from backend.tests.test_catalog import API, client, create, set_role
from backend.tests.test_disruptions import analyze
from backend.tests.test_procurement import offer

ROOT = API + "automation"


def test_automation_workflow(client):
    seed_database(client.app.state.engine)
    assert client.post(ROOT + "/jobs/intake").status_code == 503
    state = client.app.state
    token = secrets.token_urlsafe(32)
    state.settings = replace(state.settings, automation_token=token)
    assert client.post(ROOT + "/jobs/intake").status_code == 401
    jobs = {}
    for operation in ("intake", "notify"):
        path = Path(__file__).resolve().parents[2] / "automation" / f"{operation}.json"
        workflow = json.loads(path.read_text())
        job = workflow["nodes"][1]
        assert not workflow["active"] and job["retryOnFail"] and job["maxTries"] == 3
        assert job["parameters"]["genericAuthType"] == "httpHeaderAuth"
        jobs[operation] = urlsplit(job["parameters"]["url"]).path

    def run(name):
        response = client.post(jobs[name], headers={"Authorization": "Bearer " + token})
        assert response.status_code == 200
        return response.json()

    assert run("intake") == dict(current=2, captured=2, notified=0)
    inbox = client.get(ROOT).json()
    assert inbox["database"] == state.engine.dialect.name
    assert set(inbox["last_jobs"]) == {"intake"}
    assert run("intake")["captured"] == 0
    cases = client.get(API + "disruptions").json()
    reviews = [analyze(client, case).json() for case in cases]
    assert run("notify")["notified"] == 0
    assert client.get(ROOT).json()["notifications"] == []
    pid = create(client, "products", name="Motor", sku="MOTOR")["id"]
    offer(client, pid, "Workshop", 5, 1, "3")
    plan = client.post(API + "procurement/optimize",
                       json=dict(product_id=pid, quantity=4, currency="USD")).json()["plan"]
    assert plan["total"] == "12.0000"
    for review, decision in zip(reviews, ("approved", "rejected")):
        url = API + f"disruptions/{review['id']}/decision"
        assert client.post(url, json={"decision": decision}).is_success
    assert run("notify")["notified"] == 1
    assert run("notify")["notified"] == client.post(ROOT + "/sync").json()["notified"] == 0
    alert, = client.get(ROOT).json()["notifications"]
    assert set(client.get(ROOT).json()["last_jobs"]) == {"intake", "notify"}
    assert alert["id"] == reviews[0]["id"] and alert["current"] and alert["synthetic"]
    assert client.get(API + "orders").json()["total"] == 2
    with state.engine.begin() as conn:
        conn.execute(update(PurchaseOrder).values(version=PurchaseOrder.version + 1))
    assert not client.get(ROOT).json()["notifications"][0]["current"]
    assert client.post(ROOT + "/sync").json() == dict(current=2, captured=2, notified=0)
    set_role(client, Role.ANALYST)
    assert client.get(ROOT).status_code == client.post(ROOT + "/sync").status_code == 403
    assert client.post(ROOT + "/probe").status_code == 403


def test_groq_file_rotation_and_sanitized_probe(client, tmp_path, monkeypatch):
    env = tmp_path / ".env"
    monkeypatch.setattr(config, "LOCAL_ENV", env)
    for key in ("GROQ_API_KEY", "SUPPLYGUARD_LOCAL_ONLY", "SUPPLYGUARD_ENV"):
        monkeypatch.delenv(key, raising=False)
    state = client.app.state
    state.settings = replace(config.Settings.from_environment(), jwt_secret=state.settings.jwt_secret)
    assert client.post(ROOT + "/probe").json()["status"] == "missing_key"
    for status, result in [(401, "invalid_key"), (429, "rate_limited"), (200, "connected")]:
        key = secrets.token_urlsafe(32)
        env.write_text("GROQ_API_KEY=" + key, encoding="utf-8-sig")

        def post(url, headers, json, timeout):
            assert headers["Authorization"] == "Bearer " + key
            assert json["messages"][1]["content"] == '{"check": "connection"}'
            return httpx2.Response(status, json={"choices": [{"finish_reason": "stop", "message": {"content": key}}]})

        monkeypatch.setattr(groq.httpx2, "post", post)
        assert client.post(ROOT + "/probe").json() == {"status": result}
        assert key not in client.get(ROOT).text
    monkeypatch.setenv("SUPPLYGUARD_LOCAL_ONLY", "1")
    assert not config.Settings.from_environment().provider_key
    monkeypatch.delenv("SUPPLYGUARD_LOCAL_ONLY")
    monkeypatch.setenv("SUPPLYGUARD_ENV", "production")
    monkeypatch.setenv("SUPPLYGUARD_JWT_SECRET", secrets.token_urlsafe(32))
    assert not config.Settings.from_environment().provider_key


def test_masked_setup_writes_only_verified_keys(tmp_path, monkeypatch, capsys):
    import pytest
    from backend.llm import configure

    path = tmp_path / ".env"
    path.write_text("OTHER=value\nGROQ_API_KEY=old\n", encoding="utf-8")
    for module in (config, configure):
        monkeypatch.setattr(module, "LOCAL_ENV", path)
    for name in ("GROQ_API_KEY", "SUPPLYGUARD_ENV", "SUPPLYGUARD_LOCAL_ONLY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(configure.sys.stdin, "isatty", lambda: True)
    new = secrets.token_urlsafe(32)
    monkeypatch.setattr(configure, "getpass", lambda message: new)
    monkeypatch.setattr(configure, "probe", lambda settings: "invalid_key")
    with pytest.raises(SystemExit, match="invalid_key"):
        configure.main()
    assert config.Settings.from_environment().provider_key == "old"
    monkeypatch.setattr(configure, "probe", lambda settings: "connected")
    configure.main()
    assert config.Settings.from_environment().provider_key == new
    assert config.local_values()["OTHER"] == "value"
    assert new not in capsys.readouterr().out
