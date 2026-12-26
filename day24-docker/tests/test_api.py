"""The API with the offline stand-in for the LLM (tests/conftest.py sets LLM_MODE=offline)."""
from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)
REQUEST = ("We need an internal HR assistant that answers employee questions from 200 policy PDFs. It must run "
           "on-prem because of salary data, and show the source of each answer. Pilot in 6 weeks.")


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}
    assert r.headers["X-Request-ID"].startswith("req-")


def test_ready_counts_knowledge_sections():
    r = client.get("/ready")
    assert r.status_code == 200 and r.json()["checks"]["knowledge_sections"] > 0


def test_info_has_no_secret():
    r = client.get("/v1/info").json()
    assert r["llm_mode"] == "offline" and "groq_api_key" not in r


def test_request_id_from_caller_is_kept_and_bad_ones_replaced():
    assert client.get("/health", headers={"X-Request-ID": "abc-123"}).headers["X-Request-ID"] == "abc-123"
    bad = client.get("/health", headers={"X-Request-ID": "x" * 200}).headers["X-Request-ID"]
    assert bad.startswith("req-")


def test_search():
    r = client.post("/v1/search", json={"query": "on-prem hosting", "top_k": 2})
    assert r.status_code == 200 and 0 < len(r.json()["results"]) <= 2


def test_search_validation():
    assert client.post("/v1/search", json={"query": "x"}).status_code == 422
    assert client.post("/v1/search", json={"query": "chunking", "top_k": 9}).status_code == 422


def test_proposal_runs_the_workflow():
    r = client.post("/v1/proposals", json={"request": REQUEST}, headers={"X-Request-ID": "test-run-1"})
    body = r.json()
    assert r.status_code == 200 and body["status"] in ("completed", "partial")
    assert body["request_id"] == "test-run-1" and "test-run-1" in body["report"]
    assert "Proposed solution" in body["report"]


def test_proposal_too_short_or_too_long():
    assert client.post("/v1/proposals", json={"request": "AI please"}).status_code == 422
    r = client.post("/v1/proposals", json={"request": "a" * (main.settings.max_request_chars + 1)})
    assert r.status_code == 422 and r.json()["error"] == "request_too_long"


def test_proposal_without_key_is_503(monkeypatch):
    from app.settings import load_settings
    monkeypatch.setattr(main, "settings", load_settings({"APP_ENV": "development", "LLM_MODE": "groq"}))
    r = client.post("/v1/proposals", json={"request": REQUEST})
    assert r.status_code == 503 and r.json()["error"] == "llm_not_configured"


def test_busy_when_a_run_is_going(monkeypatch):
    from app import workflow_service
    workflow_service._run_lock.acquire()
    try:
        monkeypatch.setattr(main, "settings", main.load_settings({"APP_ENV": "development", "LLM_MODE": "offline",
                                                                  "BUSY_WAIT_S": "0"}))
        r = client.post("/v1/proposals", json={"request": REQUEST})
    finally:
        workflow_service._run_lock.release()
    assert r.status_code == 503 and r.json()["error"] == "busy" and r.headers["Retry-After"] == "10"


def test_unexpected_error_is_a_plain_500(monkeypatch):
    def broken(query, top_k):
        raise RuntimeError("secret internal detail")
    monkeypatch.setattr(main.workflow_service, "search", broken)
    r = TestClient(main.app, raise_server_exceptions=False).post("/v1/search", json={"query": "chunking"})
    assert r.status_code == 500 and r.json()["error"] == "internal_error"
    assert "secret internal detail" not in r.text

