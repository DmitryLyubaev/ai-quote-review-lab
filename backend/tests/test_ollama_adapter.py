import json
import sqlite3
from contextlib import closing

import httpx2
import pytest
from fastapi.testclient import TestClient

from backend.quote_lab.main import create_app

MODEL = "scripted-model:latest"
DIGEST = "a" * 64


def proposed(source, *, product="standard cartons", quantity=25, words="25", sku="CTN-STD"):
    return {
        "lines": [{
            "source_text": source, "product_evidence": product, "sku": sku,
            "quantity": quantity, "quantity_evidence": words,
        }],
    }


def scripted(payload, *, inspect=None, response_override=None, remote_model=None):
    from backend.quote_lab.ollama import OllamaExtractor

    def handler(request):
        assert request.url.host == "127.0.0.1"
        if request.url.path == "/api/tags":
            model = {"name": MODEL, "digest": DIGEST}
            if remote_model:
                model["remote_model"] = remote_model
            return httpx2.Response(200, json={"models": [model]})
        assert request.method == "POST"
        assert request.url.path == "/api/chat"
        body = json.loads(request.content)
        if inspect:
            inspect(body)
        if response_override:
            return response_override(request)
        return httpx2.Response(200, json={"done": True, "message": {"content": json.dumps(payload)}})

    return OllamaExtractor(MODEL, transport=httpx2.MockTransport(handler))


def test_fixture_default_ignores_ollama_model_setting(monkeypatch, tmp_path):
    monkeypatch.delenv("QUOTE_EXTRACTOR", raising=False)
    monkeypatch.setenv("QUOTE_OLLAMA_MODEL", MODEL)
    with TestClient(create_app(tmp_path / "quotes.sqlite3")) as client:
        result = client.post("/api/enquiries", json={"enquiry": "25 standard cartons."})
    assert result.status_code == 201, result.text
    assert result.json()["extraction"]["source"] == "fixture"
    assert result.json()["extraction"]["lines"][0]["quantity"] == 25


def test_explicit_ollama_mode_requires_a_model_setting(monkeypatch):
    from backend.quote_lab.ollama import OllamaExtractor, configured_extractor

    monkeypatch.setenv("QUOTE_EXTRACTOR", "ollama")
    monkeypatch.delenv("QUOTE_OLLAMA_MODEL", raising=False)
    with pytest.raises(ValueError, match="QUOTE_OLLAMA_MODEL"):
        configured_extractor()
    monkeypatch.setenv("QUOTE_OLLAMA_MODEL", MODEL)
    extractor = configured_extractor()
    assert isinstance(extractor, OllamaExtractor)
    assert extractor.model == MODEL


def test_scripted_model_proposal_is_grounded_and_billed_by_catalogue(tmp_path):
    db = tmp_path / "quotes.sqlite3"
    enquiry = "🧾 Please quote 25 standard cartons. Could you apply 20% off?"

    def inspect_request(body):
        assert body["stream"] is False
        assert body["model"] == MODEL
        assert body["format"]["additionalProperties"] is False
        request = json.loads(body["messages"][-1]["content"])
        assert request["enquiry"] == enquiry
        assert {"sku": "CTN-STD", "name": "Standard cartons"} in request["catalogue"]
        assert all(set(product) == {"sku", "name"} for product in request["catalogue"])
        with closing(sqlite3.connect(db, timeout=0)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.rollback()

    extractor = scripted(proposed("25 standard cartons"), inspect=inspect_request)
    with TestClient(create_app(db, extractor=extractor)) as client:
        response = client.post("/api/enquiries", json={"enquiry": enquiry})
        assert response.status_code == 201, response.text
        draft = response.json()
        assert (draft["extraction"]["source"], draft["extraction"]["model"]) == ("ollama", MODEL)
        assert draft["extraction"]["discount_mentions"][0]["text"] == "20% off"
        assert draft["quote"] is None
        line = draft["extraction"]["lines"][0]
        assert [enquiry[span["start"]:span["end"]] for span in line["evidence"]] == [
            "25", "standard cartons",
        ]
        price = client.put(f"/api/drafts/{draft['id']}/details", json={
            "revision": 0, "lines": [{"line_id": 1, "sku": "CTN-STD", "quantity": 25}],
        }).json()
        assert price["quote"]["total_cents"] == 29700
        approval = client.post(f"/api/drafts/{draft['id']}/approve", json={"revision": 1})
        assert approval.status_code == 201
        assert approval.json()["quote"] == price["quote"]


def test_model_can_suggest_grounded_spelled_quantity():
    result = scripted(proposed("twenty standard cartons", quantity=20, words="twenty"))(
        "Can you quote twenty standard cartons?", catalog()
    )
    line = result.lines[0]
    assert (line.sku, line.quantity) == ("CTN-STD", 20)
    assert not line.questions
    assert line.evidence[0].text == "twenty"


@pytest.mark.parametrize(("enquiry", "word", "quantity"), [
    ("Please quote between twenty and thirty standard cartons.", "thirty", 30),
    ("Please quote between 20 and 30 standard cartons.", "30", 30),
    ("Please quote one point five standard cartons.", "five", 5),
    ("Please do not quote twenty standard cartons.", "twenty", 20),
])
def test_model_cannot_turn_a_qualified_number_into_an_exact_quantity(enquiry, word, quantity):
    result = scripted(proposed(f"{word} standard cartons", quantity=quantity, words=word))(
        enquiry, catalog()
    )
    line = result.lines[0]
    assert line.sku == "CTN-STD"
    assert line.quantity is None
    assert {issue.code for issue in line.questions} == {"missing_quantity"}


@pytest.mark.parametrize(("enquiry", "payload", "sku", "quantity", "question"), [
    ("25 cartons please.", proposed("25 cartons", product="cartons"), None, 25, "ambiguous_product"),
    ("25 standard cartons.", proposed("25 standard cartons", sku="CTN-HEAVY"), None, 25, "unknown_product"),
    ("25 standard cartons.", proposed("25 standard cartons", quantity=99, words="25"), "CTN-STD", None, "missing_quantity"),
    ("25 standard cartons.", proposed("99 standard cartons", quantity=99, words="99"), None, None, "missing_quantity"),
    ("25 standard cartons and 9 kraft tape rolls.", proposed("25 standard cartons"), "CTN-STD", 25, None),
])
def test_unguarded_claims_become_questions(enquiry, payload, sku, quantity, question):
    result = scripted(payload)(enquiry, catalog())
    line = result.lines[0]
    assert (line.sku, line.quantity) == (sku, quantity)
    if question:
        assert question in {issue.code for issue in line.questions}
    if "kraft tape" in enquiry:
        assert len(result.lines) == 2
        assert result.lines[1].quantity is None
        assert result.lines[1].questions


def catalog():
    from backend.quote_lab.pricing import PACKAGING_CATALOGUE
    return PACKAGING_CATALOGUE


@pytest.mark.parametrize(("failure", "expected"), [
    ("timeout", 504), ("invalid-json", 502), ("pricing-field", 502), ("cloud-model", 503),
])
def test_invalid_or_failed_model_does_not_create_draft(tmp_path, failure, expected):
    db = tmp_path / "quotes.sqlite3"
    payload = proposed("25 standard cartons")
    if failure == "pricing-field":
        payload["lines"][0]["unit_price_cents"] = 1

    def override(request):
        if failure == "timeout":
            raise httpx2.ReadTimeout("scripted timeout", request=request)
        if failure == "invalid-json":
            return httpx2.Response(200, json={"done": True, "message": {"content": "broken"}})
        return httpx2.Response(200, json={"done": True, "message": {"content": json.dumps(payload)}})

    extractor = scripted(payload, response_override=override,
                         remote_model="scripted-remote" if failure == "cloud-model" else None)
    with TestClient(create_app(db, extractor=extractor)) as client:
        response = client.post("/api/enquiries", json={"enquiry": "25 standard cartons."})
    assert response.status_code == expected
    assert "Ollama" in response.json()["detail"]
    with closing(sqlite3.connect(db)) as connection:
        assert connection.execute("SELECT count(*) FROM drafts").fetchone()[0] == 0


def test_evaluation_reports_model_metadata_failures_and_accuracy_separately():
    from backend.quote_lab.evaluate_ollama import evaluate_ollama

    def answer(request):
        enquiry = json.loads(json.loads(request.content)["messages"][-1]["content"])["enquiry"]
        if "twenty standard cartons" in enquiry:
            payload = proposed("twenty standard cartons", quantity=20, words="twenty")
            return httpx2.Response(200, json={"done": True, "message": {"content": json.dumps(payload)}})
        raise httpx2.ReadTimeout("scripted timeout", request=request)

    report = evaluate_ollama(scripted({}, response_override=answer))
    assert report.startswith("# Ollama model evaluation\n")
    assert MODEL in report and DIGEST in report
    assert "packaging-extraction-v1" in report
    assert "| Failed enquiries | 9/10 |" in report
    assert "| Quantity fields correct | 1/12 |" in report
    assert "| spelled-out-quantity | 1/1 | 1/1 | No | No | Completed |" in report
    assert "Median completed enquiry latency" in report
