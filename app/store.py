"""In-memory review queue + append-only audit log + metrics counters.

Deliberately dependency-free for local/demo use. In production this layer
is Postgres (queue/audit) + a metrics exporter; the interfaces stay the same.
Only redacted text is ever stored.
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from collections import Counter
from statistics import median


class Store:
    def __init__(self, audit_path: str | None = None) -> None:
        self._lock = threading.Lock()
        self.review_queue: dict[str, dict] = {}
        self.audit: list[dict] = []
        self.counters: Counter = Counter()
        self.total_cost_usd = 0.0
        self.total_latency_ms = 0.0
        self.latencies_ms: list[float] = []
        self.audit_path = audit_path or os.environ.get(
            "AUDIT_LOG_PATH", "data/audit.jsonl"
        )

    def record(self, entry: dict) -> None:
        with self._lock:
            self.audit.append(entry)
            self.counters["tickets_total"] += 1
            self.counters[f"category_{entry['category']}"] += 1
            self.counters[f"provider_{entry['provider']}"] += 1
            self.counters[f"priority_{entry['priority']}"] += 1
            self.counters[f"route_{entry['route']}"] += 1
            if entry["human_review"]:
                self.counters["human_review_total"] += 1
            if entry.get("cost_usd"):
                self.total_cost_usd += entry["cost_usd"]
            self.total_latency_ms += entry.get("latency_ms", 0.0)
            self.latencies_ms.append(entry.get("latency_ms", 0.0))
            if len(self.latencies_ms) > 10000:  # bounded demo store
                self.latencies_ms = self.latencies_ms[-10000:]
            if self.audit_path != "none":
                directory = os.path.dirname(self.audit_path)
                if directory:
                    os.makedirs(directory, exist_ok=True)
                with open(self.audit_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry) + "\n")

    def enqueue_review(self, result: dict, redacted_text: str) -> str:
        review_id = uuid.uuid4().hex[:12]
        with self._lock:
            self.review_queue[review_id] = {
                "review_id": review_id,
                "status": "pending",
                "created_at": time.time(),
                "redacted_text": redacted_text,
                "result": result,
                "reviewer": None,
                "note": None,
                "corrected_category": None,
            }
        return review_id

    def list_reviews(self, status: str | None = None) -> list[dict]:
        with self._lock:
            items = list(self.review_queue.values())
        if status:
            items = [i for i in items if i["status"] == status]
        return sorted(items, key=lambda i: i["created_at"])

    def decide_review(self, review_id: str, status: str, reviewer: str,
                      note: str | None,
                      corrected_category: str | None) -> dict | None:
        with self._lock:
            item = self.review_queue.get(review_id)
            if item is None or item["status"] != "pending":
                return None
            item.update(status=status, reviewer=reviewer, note=note,
                        corrected_category=corrected_category,
                        decided_at=time.time())
            self.counters[f"review_{status}"] += 1
            from .metrics_prom import registry as prom
            prom.inc("triage_review_decisions_total", {"status": status})
            prom.set_gauge("triage_review_queue_depth", sum(
                1 for i in self.review_queue.values()
                if i["status"] == "pending"))
            return item

    def metrics(self) -> dict:
        with self._lock:
            total = self.counters["tickets_total"]
            return {
                "counters": dict(self.counters),
                "pending_reviews": sum(
                    1 for i in self.review_queue.values()
                    if i["status"] == "pending"
                ),
                "total_cost_usd": round(self.total_cost_usd, 6),
                "avg_cost_per_ticket_usd": (
                    round(self.total_cost_usd / total, 6) if total else 0.0
                ),
                "avg_latency_ms": (
                    round(self.total_latency_ms / total, 2) if total else 0.0
                ),
                "median_latency_ms": (
                    round(median(self.latencies_ms), 2)
                    if self.latencies_ms else 0.0
                ),
                "p95_latency_ms": (
                    round(sorted(self.latencies_ms)[
                        min(len(self.latencies_ms) - 1,
                            int(0.95 * len(self.latencies_ms)))], 2)
                    if self.latencies_ms else 0.0
                ),
                "auto_routed_total": total - self.counters["human_review_total"],
                "auto_route_rate": (
                    round((total - self.counters["human_review_total"]) / total, 4)
                    if total else 0.0
                ),
                "outages_total": self.counters["category_outage"],
                "urgent_total": self.counters["priority_urgent"],
            }
