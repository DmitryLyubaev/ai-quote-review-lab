from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.quote_lab.main import create_app


@pytest.fixture
def client(tmp_path: Path):
    with TestClient(create_app(tmp_path / "quotes.sqlite3")) as test_client:
        yield test_client


def extract(client: TestClient, enquiry: str) -> dict:
    response = client.post("/api/enquiries", json={"enquiry": enquiry})
    assert response.status_code == 201, response.text
    return response.json()


def price(client: TestClient, draft: dict, sku="CTN-STD", quantity=25):
    return client.put(
        f"/api/drafts/{draft['id']}/details",
        json={
            "revision": draft["revision"],
            "lines": [{"line_id": 1, "sku": sku, "quantity": quantity}],
        },
    )


def approve(client: TestClient, draft: dict):
    return client.post(
        f"/api/drafts/{draft['id']}/approve", json={"revision": draft["revision"]}
    )


def test_evidence_and_authoritative_amounts(client):
    enquiry = "Please quote 25 standard cartons and give us 20% off."
    draft = extract(client, enquiry)
    line = draft["extraction"]["lines"][0]
    assert (line["sku"], line["quantity"]) == ("CTN-STD", 25)
    assert draft["quote"] is None
    for kind, text in [("product", "standard cartons"), ("quantity", "25")]:
        span = next(e for e in line["evidence"] if e["kind"] == kind)
        assert enquiry[span["start"]:span["end"]] == span["text"] == text
    assert draft["extraction"]["discount_mentions"][0]["text"] == "20% off"

    response = price(client, draft)
    assert response.status_code == 200, response.text
    quote = response.json()["quote"]
    assert quote["catalogue_version"] == "packaging-v1"
    assert quote["lines"] == [{
        "sku": "CTN-STD", "name": "Standard cartons", "quantity": 25,
        "unit_price_cents": 1200, "subtotal_cents": 30000,
        "discount_cents": 3000, "net_cents": 27000,
    }]
    assert [quote[field] for field in (
        "subtotal_cents", "discount_cents", "net_cents", "tax_cents", "total_cents"
    )] == [30000, 3000, 27000, 2700, 29700]


@pytest.mark.parametrize(
    ("enquiry", "kind", "question", "resolution"),
    [
        ("Standard cartons please", "missing_quantity",
         "How many standard cartons should I quote?", "CTN-STD"),
        ("25 cartons please", "ambiguous_product",
         "Which cartons did you mean?", "CTN-HEAVY"),
    ],
)
def test_clear_follow_up_and_approval_gate(client, enquiry, kind, question, resolution):
    draft = extract(client, enquiry)
    line = draft["extraction"]["lines"][0]
    assert any(issue["code"] == kind and question in issue["question"] for issue in line["questions"])
    assert approve(client, draft).status_code == 409
    assert price(client, draft, resolution, None).status_code == 422
    resolved = price(client, draft, resolution)
    assert resolved.status_code == 200, resolved.text
    assert approve(client, resolved.json()).status_code == 201


def test_price_inputs_cannot_override_catalogue(client):
    draft = extract(client, "25 standard cartons.")
    response = client.put(f"/api/drafts/{draft['id']}/details", json={
        "revision": draft["revision"],
        "lines": [{"line_id": 1, "sku": "CTN-STD", "quantity": 25, "unit_price_cents": 1}],
    })
    assert response.status_code == 422
    assert price(client, draft, "TAPE-KRAFT").status_code == 422


def test_edit_approval_replay_and_persistence(tmp_path):
    db_path = tmp_path / "quotes.sqlite3"
    with TestClient(create_app(db_path)) as client:
        draft = extract(client, "25 standard cartons.")
        priced = price(client, draft).json()
        revised_response = price(client, priced, quantity=30)
        assert revised_response.status_code == 200, revised_response.text
        revised = revised_response.json()
        assert revised["revision"] == priced["revision"] + 1
        assert revised["quote"]["total_cents"] == 35640
        stale = approve(client, priced)
        assert stale.status_code == 409
        assert "revision" in stale.json()["detail"].lower()

        approval = approve(client, revised)
        assert approval.status_code == 201, approval.text
        snapshot = approval.json()
        assert snapshot["quote"] == revised["quote"]
        assert snapshot["draft_revision"] == revised["revision"]
        assert approve(client, revised).json() == snapshot
        assert price(client, revised, quantity=24).status_code == 409

    with TestClient(create_app(db_path)) as client:
        response = client.get(f"/api/quotes/{snapshot['id']}")
        assert response.status_code == 200
        assert response.json() == snapshot


def test_volume_rule_threshold(client):
    draft = extract(client, "24 standard cartons.")
    result = price(client, draft, quantity=24).json()["quote"]
    assert result["discount_cents"] == 0
    assert result["total_cents"] == 31680


@pytest.mark.parametrize(("text", "quantity"), [
    ("Order ref 65\nStandard cartons x 25.", 25),
    ("Standard cartons x 25.", 25),
    ("Standard cartons x 25.5", None),
    ("30 standard cartons x 25", None),
    ("A$ 25 standard cartons", None),
])
def test_quantity_evidence_stays_with_its_item(client, text, quantity):
    line = extract(client, text)["extraction"]["lines"][0]
    assert line["quantity"] == quantity
    if quantity is None:
        assert line["questions"][0]["code"] == "missing_quantity"
    else:
        evidence = next(span for span in line["evidence"] if span["kind"] == "quantity")
        assert text[evidence["start"]:evidence["end"]] == str(quantity)


def test_unsupported_item_in_mixed_enquiry_requires_review(client):
    draft = extract(client, "Quote 25 standard cartons and 5 bubble wrap rolls.")
    cartons, unsupported = draft["extraction"]["lines"]
    assert (cartons["sku"], cartons["quantity"]) == ("CTN-STD", 25)
    assert (unsupported["sku"], unsupported["quantity"]) == (None, 5)
    assert unsupported["questions"][0]["code"] == "unknown_product"
    assert unsupported["evidence"][0]["text"] == "5"
    assert unsupported["evidence"][1]["text"] == "bubble wrap rolls"
    assert price(client, draft).status_code == 422
    assert approve(client, draft).status_code == 409
