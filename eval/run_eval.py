#!/usr/bin/env python3
"""One-command evaluation harness.

Usage:
  python -m eval.run_eval                      # offline deterministic provider
  python -m eval.run_eval --provider claude    # needs ANTHROPIC_API_KEY
  python -m eval.run_eval --csv path/to/eval_tickets.csv --out results.json

Metric definitions (same as the published case study):
  accuracy              category correct over clear tickets; a human
                        handoff counts as a miss
  accuracy_auto_routed  category correct over auto-routed clear tickets
  auto_routed_pct       share of clear tickets routed without a human
  outage_recall         true outages flagged urgent
  false_urgent          non-outage tickets flagged urgent
  unclear_to_human      share of vague tickets sent to a person

Claude numbers are only ever produced by a real run with a real key.
Without a key this script exits with a clear message and writes nothing.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.guards import apply_guards  # noqa: E402
from app.models import Category, Priority  # noqa: E402
from app.pii import redact  # noqa: E402
from app.providers import ClaudeProvider, DeterministicProvider  # noqa: E402


def load_rows(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def score(provider, rows: list[dict]) -> tuple[dict, list[dict]]:
    predictions = []
    latencies, costs = [], []
    for row in rows:
        redacted, _ = redact(row["ticket"])
        started = time.perf_counter()
        decision = provider.decide(redacted)
        latency = time.perf_counter() - started
        final, guard_actions = apply_guards(decision)
        latencies.append(latency)
        if decision.cost_usd is not None:
            costs.append(decision.cost_usd)
        predictions.append({
            "id": row.get("id", ""),
            "label": row["label"],
            "predicted": final["category"].value,
            "priority": final["priority"].value,
            "confidence": final["confidence"],
            "human_review": final["human_review"],
            "guard_actions": ";".join(guard_actions),
            "latency_s": round(latency, 4),
            "cost_usd": decision.cost_usd,
        })

    clear = [p for p in predictions if p["label"] != "unclear"]
    unclear = [p for p in predictions if p["label"] == "unclear"]
    auto = [p for p in clear if not p["human_review"]]
    outages = [p for p in predictions if p["label"] == "outage"]

    def pct(num: int, den: int) -> float:
        return round(100.0 * num / den, 1) if den else 0.0

    summary = {
        "provider": provider.name,
        "tickets": len(predictions),
        "clear_tickets": len(clear),
        "unclear_tickets": len(unclear),
        "accuracy_pct": pct(
            sum(p["predicted"] == p["label"] and not p["human_review"]
                for p in clear), len(clear)),
        "accuracy_when_auto_routed_pct": pct(
            sum(p["predicted"] == p["label"] for p in auto), len(auto)),
        "auto_routed_pct": pct(len(auto), len(clear)),
        "outage_recall_pct": pct(
            sum(p["priority"] == Priority.URGENT.value for p in outages),
            len(outages)),
        "outages_in_set": len(outages),
        "false_urgent_count": sum(
            p["priority"] == "urgent" and p["label"] != "outage"
            for p in predictions),
        "unclear_sent_to_human_pct": pct(
            sum(p["human_review"] for p in unclear), len(unclear)),
        "cost_per_ticket_usd": (
            round(statistics.mean(costs), 6) if costs else None),
        "latency_median_s": round(statistics.median(latencies), 4),
        "latency_p95_s": round(
            sorted(latencies)[int(0.95 * (len(latencies) - 1))], 4),
    }
    return summary, predictions


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", default="deterministic",
                        choices=["deterministic", "claude"])
    parser.add_argument("--csv", default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "sample_eval.csv"))
    parser.add_argument("--out", default=None,
                        help="write summary JSON here")
    parser.add_argument("--predictions", default=None,
                        help="write per-ticket predictions CSV here")
    args = parser.parse_args()

    if args.provider == "claude":
        if not os.environ.get("ANTHROPIC_API_KEY"):
            print("PENDING: ANTHROPIC_API_KEY is not set, so the Claude "
                  "agent cannot be scored. No numbers were produced. "
                  "Set the key and re-run: "
                  "python -m eval.run_eval --provider claude --csv <eval.csv>")
            return 2
        provider = ClaudeProvider()
    else:
        provider = DeterministicProvider()

    rows = load_rows(args.csv)
    summary, predictions = score(provider, rows)
    print(json.dumps(summary, indent=2))
    failures = [p for p in predictions
                if p["label"] != "unclear"
                and (p["predicted"] != p["label"] or p["human_review"])]
    if failures:
        print(f"\n{len(failures)} clear tickets missed or handed off:")
        for p in failures:
            print(f"  {p['id']}: label={p['label']} predicted={p['predicted']} "
                  f"conf={p['confidence']:.2f} human={p['human_review']}")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=2)
    if args.predictions:
        with open(args.predictions, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(predictions[0]))
            writer.writeheader()
            writer.writerows(predictions)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
