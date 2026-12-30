"""FastAPI surface.

Run:  uvicorn app.main:app --reload --port 8000
Docs: http://localhost:8000/docs
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse

from .metrics_prom import registry as prom
from .models import ReviewAction, TicketIn, TriageResult, ZendeskWebhookIn
from .providers import get_provider
from .service import TriageService
from .store import Store

app = FastAPI(
    title="Telecom Ticket Triage Agent",
    description="Production-shaped triage service: provider abstraction, "
    "deterministic guards, human-review queue, audit log, PII redaction, "
    "per-ticket cost/latency accounting.",
    version="2.0.0",
)

service = TriageService(provider=get_provider(), store=Store())


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "provider": service.provider.name,
        "claude_key_configured": bool(os.environ.get("ANTHROPIC_API_KEY")),
    }


@app.get("/metrics")
def metrics() -> dict:
    """JSON summary for the operations console."""
    return service.store.metrics()


@app.get("/metrics/prometheus", response_class=PlainTextResponse)
def metrics_prometheus() -> PlainTextResponse:
    """Prometheus scrape endpoint (text exposition format)."""
    prom.set_gauge("triage_review_queue_depth",
                   service.store.metrics()["pending_reviews"])
    return PlainTextResponse(prom.render(),
                             media_type="text/plain; version=0.0.4")


_CONSOLE = Path(__file__).parent / "static" / "console.html"


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
@app.get("/console", response_class=HTMLResponse, include_in_schema=False)
def console() -> HTMLResponse:
    """Senior support-operations console (vanilla HTML/CSS/JS, no CDN)."""
    return HTMLResponse(_CONSOLE.read_text(encoding="utf-8"))


@app.post("/triage", response_model=TriageResult)
def triage(ticket: TicketIn) -> TriageResult:
    return service.triage(ticket)


@app.post("/webhooks/zendesk", response_model=TriageResult)
def zendesk_webhook(payload: ZendeskWebhookIn) -> TriageResult:
    """Mock Zendesk trigger: {ticket: {id, subject, description, ...}}."""
    ticket = payload.ticket
    text = " ".join(
        str(ticket.get(k, "")) for k in ("subject", "description")
    ).strip()
    if not text:
        raise HTTPException(422, "webhook ticket has no subject/description")
    return service.triage(TicketIn(
        ticket_id=str(ticket.get("id", "")) or None,
        text=text,
        channel="zendesk-webhook",
    ))


@app.get("/review-queue")
def review_queue(status: str | None = None) -> list[dict]:
    return service.store.list_reviews(status=status)


@app.post("/review-queue/{review_id}/approve")
def approve(review_id: str, action: ReviewAction) -> dict:
    item = service.store.decide_review(
        review_id, "approved", action.reviewer, action.note,
        action.corrected_category.value if action.corrected_category else None,
    )
    if item is None:
        raise HTTPException(404, "pending review item not found")
    return item


@app.post("/review-queue/{review_id}/reject")
def reject(review_id: str, action: ReviewAction) -> dict:
    item = service.store.decide_review(
        review_id, "rejected", action.reviewer, action.note,
        action.corrected_category.value if action.corrected_category else None,
    )
    if item is None:
        raise HTTPException(404, "pending review item not found")
    return item


@app.get("/audit")
def audit(limit: int = 50) -> list[dict]:
    return service.store.audit[-limit:]
