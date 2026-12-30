import os

os.environ["AUDIT_LOG_PATH"] = "none"
os.environ["TRIAGE_PROVIDER"] = "deterministic"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def test_health_and_metrics():
    assert client.get("/health").json()["status"] == "ok"
    assert "counters" in client.get("/metrics").json()


def test_triage_outage_auto_routes_urgent():
    resp = client.post("/triage", json={
        "text": "whole street has no internet, neighbours too, since 6am"})
    body = resp.json()
    assert resp.status_code == 200
    assert body["category"] == "outage"
    assert body["priority"] == "urgent"
    assert body["human_review"] is False
    assert body["route"] == "Network Operations"
    assert body["cost_usd"] == 0.0


def test_webhook_to_review_queue_approve_flow():
    resp = client.post("/webhooks/zendesk", json={"ticket": {
        "id": 12345, "subject": "help", "description": "it is broken"}})
    body = resp.json()
    assert resp.status_code == 200
    assert body["human_review"] is True
    review_id = body["review_id"]
    assert review_id

    queue = client.get("/review-queue", params={"status": "pending"}).json()
    assert any(item["review_id"] == review_id for item in queue)

    approved = client.post(
        f"/review-queue/{review_id}/approve",
        json={"reviewer": "ufedo", "corrected_category": "technical"})
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"

    # A decided item cannot be decided again.
    again = client.post(f"/review-queue/{review_id}/reject",
                        json={"reviewer": "ufedo"})
    assert again.status_code == 404


def test_pii_never_reaches_audit_log():
    resp = client.post("/triage", json={
        "text": "bill wrong, email jane.doe@example.com, call 07123 456789"})
    assert resp.json()["pii_redacted"] is True
    audit = client.get("/audit").json()
    blob = str(audit)
    assert "jane.doe@example.com" not in blob
    assert "07123" not in blob
