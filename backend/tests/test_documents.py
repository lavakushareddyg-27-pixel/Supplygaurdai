import base64
from io import BytesIO

from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backend.llm import groq
from backend.models import Role
from backend.rag import retrieval
from backend.tests.test_catalog import API, client, create, set_role
from backend.tests.test_negotiations import prepare
from backend.tests.test_orders import setup_order, ship

ROOT = API + "documents"


def upload(client, text, supplier=None, **extra):
    fields = dict(title="Test terms", extension="txt", kind="contract" if supplier else "policy",
                  content=base64.b64encode(text.encode()).decode(), supplier_id=supplier, synthetic=False)
    return client.post(ROOT, json={**fields, **extra})


def ask(client, question, **extra):
    return client.post(ROOT + "/ask", json={"question": question, "synthetic": False, **extra}).json()


def test_scope_duplicates_archive_and_permissions(client):
    a = create(client, "suppliers", code="A", name="First")["id"]
    b = create(client, "suppliers", code="B", name="Second")["id"]
    clause = "Notify dispatch about a delay within two working days."
    doc = upload(client, clause, a)
    assert doc.status_code == 201
    assert upload(client, clause, a).status_code == 409
    assert upload(client, clause, kind="agreement").status_code == 422
    assert upload(client, clause, a, synthetic=True).status_code == 422
    assert upload(client, "Global delay policy").status_code == 201
    assert upload(client, "Synthetic delay policy", synthetic=True).status_code == 201
    assert len(ask(client, "delay", supplier_id=a)["sources"]) == 2
    assert len(ask(client, "delay", supplier_id=b)["sources"]) == 1
    assert ask(client, "delay", synthetic=True)["sources"][0]["text"] == "Synthetic delay policy"
    assert not ask(client, "dispatch")["sources"]
    assert not ask(client, "dispatch", supplier_id=b)["sources"]
    path = ROOT + "/" + str(doc.json()["id"])
    set_role(client, Role.ANALYST)
    assert client.get(ROOT).status_code == 403
    assert upload(client, clause).status_code == 403
    assert client.delete(path).status_code == 403
    assert client.post(ROOT+"/ask", json={"question":"delay","synthetic":False}).status_code == 403
    set_role(client, Role.ADMINISTRATOR)
    assert client.delete(path).status_code == 204
    assert not ask(client, "dispatch", supplier_id=a)["sources"]
    assert upload(client, clause, a).status_code == 201
    client.cookies.clear()
    assert client.get(ROOT).status_code == 401


def test_cited_answers_and_private_excerpts(client, monkeypatch):
    calls = []
    def generate(settings, prompt, facts):
        calls.append(facts)
        return '{"answer":"Allow 48 hours.","citations":["S1"]}'
    monkeypatch.setattr(groq, "generate", generate)
    upload(client, "Private delay handling protocol.")
    assert not ask(client, "delay", use_groq=True)["answer"] and not calls
    upload(client, "Notify dispatch within 48 hours.", allow_groq=True)
    assert not ask(client, "dispatch")["answer"] and not calls
    assert not ask(client, "unrelated", use_groq=True)["answer"] and not calls
    result = ask(client, "dispatch", use_groq=True)
    assert result["citations"] == ["S1"] and result["provider"] == "Groq"
    assert result["sources"][0]["text"] == calls[0]["passages"]["S1"]
    ask(client, "dispatch delay", use_groq=True)
    assert "Private" not in str(calls)
    for bad in ('{"answer":"Allow 55 hours","citations":["S1"]}',
                '{"answer":"Yes","citations":["S2"]}', "malformed", None):
        monkeypatch.setattr(groq, "generate", lambda *args: bad)
        assert not ask(client, "dispatch", use_groq=True)["answer"]


def test_file_parsers_and_page_reference(client):
    assert upload(client, "broken", extension="pdf").status_code == 422
    assert upload(client, "   ").status_code == 422
    assert upload(client, "bad", extension="docx").status_code == 422
    assert upload(client, "plain", extension="exe").status_code == 422
    doc = Document()
    doc.add_paragraph("Supplier delivery")
    doc.add_table(rows=1, cols=1).cell(0, 0).text = "Escalation procedure"
    buf = BytesIO()
    doc.save(buf)
    assert "Escalation" in retrieval.extract(buf.getvalue(), "docx")[0]["text"]
    writer = PdfWriter()
    writer.add_blank_page(300, 300)
    page = writer.add_blank_page(300, 300)
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 20 Td (Delivery notice) Tj ET")
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
    page[NameObject("/Contents")] = writer._add_object(stream)
    buf = BytesIO()
    writer.write(buf)
    result = retrieval.extract(buf.getvalue(), "pdf")
    assert result[0]["page"] == 2 and "Delivery notice" in result[0]["text"]


def test_document_change_invalidates_review_and_redacts_agent_activity(client, setup_order, monkeypatch):
    path, order = ship(client, setup_order)
    doc = upload(client, "Secret delivery schedule clause.", order["supplier_id"],
                 kind="agreement", allow_groq=True).json()
    assert client.post(path + "/review?expected_version=3").json()["sources"][0]["id"] == doc["id"]
    calls = []
    def complete(settings, prompt, facts):
        calls.append(facts)
        return "Secret guidance."
    monkeypatch.setattr(groq, "complete", complete)
    cases = API + "disruptions"
    case = client.get(cases).json()[0]
    row = client.post(cases+"/analyze", json={"fingerprint":case["fingerprint"]}).json()
    assert "Secret delivery" in calls[0]["passages"]["S1"]
    set_role(client, Role.ANALYST)
    for endpoint in (cases, cases+"/activity"):
        assert "Secret" not in client.get(endpoint).text
    set_role(client, Role.PROCUREMENT_MANAGER)
    assert client.delete(ROOT+"/"+str(doc["id"])).status_code == 204
    assert client.post(f"{cases}/{row['id']}/decision", json={"decision":"approved"}).status_code == 409


def test_negotiation_sources_stay_internal(client, monkeypatch):
    body, _ = prepare(client)
    supplier = client.get(API+"suppliers").json()["items"]
    selected = next(s["id"] for s in supplier if s["name"] == "Selected")
    doc = upload(client, "Private negotiation price clause.", selected).json()
    calls = []
    monkeypatch.setattr(groq, "complete", lambda config, prompt, facts: calls.append(facts))
    result = client.post(API+"negotiations", json=body).json()
    assert result["evidence"]["sources"][0]["id"] == doc["id"]
    assert "passages" not in calls[0]
    assert "Private" not in result["proposal"]["message"]
    client.delete(ROOT+"/"+str(doc["id"]))
    assert not client.get(API+"negotiations/"+str(result["id"])).json()["current"]
