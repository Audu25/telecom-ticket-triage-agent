"""Operations console + Prometheus exposition endpoint."""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_console_served_at_root_and_console():
    for path in ("/", "/console"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]
        assert "Operations Console" in resp.text
        # Honesty labels must ship in the UI itself.
        assert "synthetic" in resp.text.lower()
        assert "not yet scored" in resp.text
        # No external CDN dependencies.
        assert "https://cdn" not in resp.text
        assert 'src="http' not in resp.text


def test_prometheus_endpoint_format_and_series():
    client.post("/triage", json={
        "text": "whole street offline, neighbours too, no internet"})
    client.post("/triage", json={"text": "it is broken"})
    resp = client.get("/metrics/prometheus")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    body = resp.text
    for series in (
        "# TYPE triage_requests_total counter",
        'triage_requests_total{category="outage"',
        "triage_human_handoffs_total",
        "triage_guard_triggers_total",
        "# TYPE triage_latency_seconds histogram",
        "triage_latency_seconds_bucket",
        'le="+Inf"',
        "triage_latency_seconds_count",
        "# TYPE triage_review_queue_depth gauge",
        "triage_review_queue_depth",
        "triage_up 1",
    ):
        assert series in body, series
    # Bounded cardinality: no per-ticket identifiers as labels.
    assert "ticket_id=" not in body
    assert "trace_id=" not in body


def test_json_metrics_still_work_with_console_fields():
    client.post("/triage", json={"text": "charged twice this month, bill wrong"})
    m = client.get("/metrics").json()
    for key in ("counters", "pending_reviews", "auto_route_rate",
                "median_latency_ms", "p95_latency_ms", "outages_total",
                "avg_cost_per_ticket_usd"):
        assert key in m, key
    assert 0.0 <= m["auto_route_rate"] <= 1.0
