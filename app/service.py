"""Orchestration: redact -> provider -> guards -> audit/queue, with tracing."""
from __future__ import annotations

import time
import uuid

from .guards import apply_guards, human_fallback
from .metrics_prom import registry as prom
from .models import TicketIn, TriageResult
from .pii import redact
from .providers import get_provider
from .store import Store


class TriageService:
    def __init__(self, provider=None, store: Store | None = None) -> None:
        self.provider = provider or get_provider()
        self.store = store or Store()

    def triage(self, ticket: TicketIn) -> TriageResult:
        started = time.perf_counter()
        trace_id = uuid.uuid4().hex
        ticket_id = ticket.ticket_id or f"T-{uuid.uuid4().hex[:8]}"
        spans: list[dict] = []

        t0 = time.perf_counter()
        redacted_text, pii_changed = redact(ticket.text)
        spans.append({"name": "pii_redaction",
                      "ms": round((time.perf_counter() - t0) * 1000, 3)})

        t0 = time.perf_counter()
        provider_error = False
        try:
            decision = self.provider.decide(redacted_text)
        except Exception as exc:  # provider error/refusal -> safe handoff
            provider_error = True
            decision = human_fallback(f"{type(exc).__name__}: {exc}")
        spans.append({"name": f"provider:{decision.provider}",
                      "ms": round((time.perf_counter() - t0) * 1000, 3)})

        t0 = time.perf_counter()
        final, guard_actions = apply_guards(decision)
        spans.append({"name": "guards",
                      "ms": round((time.perf_counter() - t0) * 1000, 3)})

        latency_ms = round((time.perf_counter() - started) * 1000, 3)
        result = TriageResult(
            trace_id=trace_id,
            ticket_id=ticket_id,
            category=final["category"],
            priority=final["priority"],
            confidence=final["confidence"],
            route=final["route"],
            human_review=final["human_review"],
            draft_reply=final["draft_reply"],
            reasoning=decision.reasoning,
            kb_articles=decision.kb_articles,
            provider=decision.provider,
            model=decision.model,
            latency_ms=latency_ms,
            cost_usd=decision.cost_usd,
            input_tokens=decision.input_tokens,
            output_tokens=decision.output_tokens,
            pii_redacted=pii_changed,
            guard_actions=guard_actions,
            spans=spans,
        )

        if result.human_review:
            result.review_id = self.store.enqueue_review(
                result.model_dump(mode="json"), redacted_text
            )

        self.store.record({
            "ts": time.time(),
            "trace_id": trace_id,
            "ticket_id": ticket_id,
            "channel": ticket.channel,
            "redacted_text": redacted_text,
            "category": result.category.value,
            "priority": result.priority.value,
            "confidence": result.confidence,
            "route": result.route,
            "human_review": result.human_review,
            "provider": result.provider,
            "model": result.model,
            "latency_ms": latency_ms,
            "cost_usd": result.cost_usd,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "pii_redacted": pii_changed,
            "guard_actions": guard_actions,
            "review_id": result.review_id,
        })
        prom.record_result(
            category=result.category.value, priority=result.priority.value,
            route=result.route, provider=result.provider,
            human_review=result.human_review, guard_actions=guard_actions,
            latency_ms=latency_ms, cost_usd=result.cost_usd,
            pii_redacted=pii_changed, provider_error=provider_error,
        )
        prom.set_gauge("triage_review_queue_depth",
                       self.store.metrics()["pending_reviews"])
        return result
