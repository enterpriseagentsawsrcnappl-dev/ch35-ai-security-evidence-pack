import pytest
from fastapi.testclient import TestClient

from app import main
from app.agent import EvidenceAgent
from app.llm import OfflineSummaryModel
from app.seed import StubEvidenceSource, seed
from app.store import MemoryStore

ANALYST = {"X-Role": "compliance-analyst"}
AUDITOR = {"X-Role": "auditor"}


@pytest.fixture
def client():
    store = MemoryStore()
    seed(store)
    main._state["store"] = store
    main._state["agent"] = EvidenceAgent(store, StubEvidenceSource(), OfflineSummaryModel())
    return TestClient(main.app)


def test_health(client):
    assert client.get("/health/live").json() == {"status": "ok"}


def test_request_without_role_is_unauthenticated(client):
    r = client.get("/v1/controls")
    assert r.status_code == 401 and r.json()["code"] == "unauthenticated"


def test_unknown_role_is_forbidden(client):
    r = client.get("/v1/controls", headers={"X-Role": "intruder"})
    assert r.status_code == 403 and r.json()["code"] == "forbidden"


def test_controls_list_returns_forty(client):
    assert len(client.get("/v1/controls", headers=AUDITOR).json()) == 40


def test_auditor_cannot_generate_a_pack(client):
    r = client.post("/v1/packs", json={"requested_by": "a"}, headers=AUDITOR)
    assert r.status_code == 403


def test_analyst_generates_pack_with_trace(client):
    r = client.post("/v1/packs", json={"requested_by": "analyst-01"}, headers=ANALYST)
    body = r.json()
    assert r.status_code == 201 and body["pack"]["sha256"] and "stored" in body["trace"]


def test_empty_requested_by_is_rejected(client):
    assert client.post("/v1/packs", json={"requested_by": ""}, headers=ANALYST).status_code == 422


def test_list_and_verify_pack(client):
    pack_id = client.post("/v1/packs", json={"requested_by": "analyst-01"}, headers=ANALYST).json()["pack"]["id"]
    assert [p["id"] for p in client.get("/v1/packs", headers=AUDITOR).json()] == [pack_id]
    assert client.get(f"/v1/packs/{pack_id}/verify", headers=AUDITOR).json()["valid"] is True


def test_verify_unknown_pack_is_404(client):
    r = client.get("/v1/packs/nope/verify", headers=AUDITOR)
    assert r.status_code == 404 and r.json()["code"] == "not_found"


def test_openapi_documents_every_route(client):
    spec = client.get("/openapi.json").json()
    for path in ("/v1/controls", "/v1/packs", "/v1/packs/{pack_id}/verify"):
        assert "summary" in next(iter(spec["paths"][path].values()))
