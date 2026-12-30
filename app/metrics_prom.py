"""Prometheus text-format metrics, dependency-free.

A tiny registry (counters, one histogram, gauges) rendered in the
Prometheus exposition format at GET /metrics/prometheus. The JSON
summary stays at GET /metrics for the console. Keeping this
dependency-free means the scrape endpoint works in the slim image
with no extra packages; swapping in prometheus_client later only
changes this module.

Label cardinality is bounded by design: category/priority/route/
provider/guard/status are all small closed sets from models.py and
guards.py. Never add ticket_id/trace_id as a label.
"""
from __future__ import annotations

import threading
from collections import defaultdict

LATENCY_BUCKETS = (0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)

_HELP = {
    "triage_requests_total": ("counter", "Tickets triaged, by final decision."),
    "triage_human_handoffs_total": ("counter", "Tickets handed to a human reviewer."),
    "triage_guard_triggers_total": ("counter", "Deterministic guard actions taken."),
    "triage_provider_errors_total": ("counter", "Provider failures that fell back to human review."),
    "triage_pii_redacted_total": ("counter", "Tickets where PII redaction changed the text."),
    "triage_review_decisions_total": ("counter", "Human-review decisions by status."),
    "triage_cost_usd_total": ("counter", "Cumulative model cost in USD by provider."),
    "triage_latency_seconds": ("histogram", "End-to-end triage latency in seconds."),
    "triage_review_queue_depth": ("gauge", "Pending human-review items."),
    "triage_up": ("gauge", "1 if the triage service is serving."),
}


def _labels_key(labels: dict[str, str]) -> tuple[tuple[str, str], ...]:
    return tuple(sorted(labels.items()))


def _render_labels(key: tuple[tuple[str, str], ...]) -> str:
    if not key:
        return ""
    inner = ",".join(
        f'{k}="{str(v).replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34))}"'
        for k, v in key
    )
    return "{" + inner + "}"


class PrometheusRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, dict[tuple, float]] = defaultdict(dict)
        self._hist_counts: dict[tuple, list[int]] = {}
        self._hist_sum: dict[tuple, float] = defaultdict(float)
        self._hist_n: dict[tuple, int] = defaultdict(int)
        self._gauges: dict[str, float] = {"triage_up": 1.0,
                                          "triage_review_queue_depth": 0.0}

    def inc(self, name: str, labels: dict[str, str] | None = None,
            amount: float = 1.0) -> None:
        key = _labels_key(labels or {})
        with self._lock:
            series = self._counters[name]
            series[key] = series.get(key, 0.0) + amount

    def observe_latency(self, seconds: float, provider: str) -> None:
        key = _labels_key({"provider": provider})
        with self._lock:
            counts = self._hist_counts.setdefault(
                key, [0] * (len(LATENCY_BUCKETS) + 1))
            for i, bound in enumerate(LATENCY_BUCKETS):
                if seconds <= bound:
                    counts[i] += 1
            counts[-1] += 1  # +Inf
            self._hist_sum[key] += seconds
            self._hist_n[key] += 1

    def set_gauge(self, name: str, value: float) -> None:
        with self._lock:
            self._gauges[name] = float(value)

    def record_result(self, *, category: str, priority: str, route: str,
                      provider: str, human_review: bool,
                      guard_actions: list[str], latency_ms: float,
                      cost_usd: float | None, pii_redacted: bool,
                      provider_error: bool) -> None:
        self.inc("triage_requests_total", {
            "category": category, "priority": priority, "route": route,
            "provider": provider,
            "human_review": str(human_review).lower(),
        })
        if human_review:
            self.inc("triage_human_handoffs_total",
                     {"category": category, "provider": provider})
        for action in guard_actions:
            guard = action.split("(", 1)[0]  # strip "(0.42<0.60)" detail
            self.inc("triage_guard_triggers_total", {"guard": guard})
        if provider_error:
            self.inc("triage_provider_errors_total", {"provider": provider})
        if pii_redacted:
            self.inc("triage_pii_redacted_total")
        if cost_usd:
            self.inc("triage_cost_usd_total", {"provider": provider},
                     amount=cost_usd)
        self.observe_latency(latency_ms / 1000.0, provider)

    def render(self) -> str:
        lines: list[str] = []
        with self._lock:
            counters = {k: dict(v) for k, v in self._counters.items()}
            hist_counts = {k: list(v) for k, v in self._hist_counts.items()}
            hist_sum = dict(self._hist_sum)
            hist_n = dict(self._hist_n)
            gauges = dict(self._gauges)
        for name in sorted(_HELP):
            mtype, help_text = _HELP[name]
            lines.append(f"# HELP {name} {help_text}")
            lines.append(f"# TYPE {name} {mtype}")
            if mtype == "counter":
                for key in sorted(counters.get(name, {})):
                    lines.append(
                        f"{name}{_render_labels(key)} {counters[name][key]:g}")
            elif mtype == "gauge":
                lines.append(f"{name} {gauges.get(name, 0.0):g}")
            elif name == "triage_latency_seconds":
                for key in sorted(hist_counts):
                    base = dict(key)
                    for bound, count in zip(
                            list(LATENCY_BUCKETS) + ["+Inf"], hist_counts[key]):
                        lbl = _render_labels(_labels_key(
                            {**base, "le": str(bound)}))
                        lines.append(f"{name}_bucket{lbl} {count}")
                    lines.append(
                        f"{name}_sum{_render_labels(key)} {hist_sum[key]:.6f}")
                    lines.append(
                        f"{name}_count{_render_labels(key)} {hist_n[key]}")
        return "\n".join(lines) + "\n"


registry = PrometheusRegistry()
