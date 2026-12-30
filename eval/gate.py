#!/usr/bin/env python3
"""Eval regression gate for CI.

Runs the offline provider over the eval CSV and fails (exit 1) if any
metric drops below its floor. Floors are set from the sample-set baseline;
tighten them as the real 113-ticket set is wired in. The outage-recall
floor is deliberately 100%: missing an outage is the expensive error.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.providers import DeterministicProvider  # noqa: E402
from eval.run_eval import load_rows, score  # noqa: E402

FLOORS = {
    "accuracy_pct": 70.0,
    "accuracy_when_auto_routed_pct": 85.0,
    "outage_recall_pct": 100.0,
    "unclear_sent_to_human_pct": 100.0,
}
MAX_FALSE_URGENT = 2


def main() -> int:
    csv_path = os.environ.get(
        "EVAL_CSV",
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "sample_eval.csv"),
    )
    summary, _ = score(DeterministicProvider(), load_rows(csv_path))
    failures = []
    for metric, floor in FLOORS.items():
        status = "OK " if summary[metric] >= floor else "FAIL"
        print(f"{status} {metric}: {summary[metric]} (floor {floor})")
        if summary[metric] < floor:
            failures.append(metric)
    status = "OK " if summary["false_urgent_count"] <= MAX_FALSE_URGENT else "FAIL"
    print(f"{status} false_urgent_count: {summary['false_urgent_count']} "
          f"(max {MAX_FALSE_URGENT})")
    if summary["false_urgent_count"] > MAX_FALSE_URGENT:
        failures.append("false_urgent_count")
    if failures:
        print(f"\nEval gate FAILED: {', '.join(failures)}")
        return 1
    print("\nEval gate passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
