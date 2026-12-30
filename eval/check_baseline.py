"""Fails if results/eval_results.json no longer matches the published baseline.

    python eval.py && python eval/check_baseline.py

Compares a fresh run with the copy committed to Git, ignoring speed and date.
"""
import json
import subprocess
import sys
from pathlib import Path

IGNORE = {"run_at", "latency_median_s", "latency_p95_s"}
PATH = "results/eval_results.json"


def baseline(text: str) -> dict:
    return {k: v for k, v in json.loads(text)["baseline_logreg"].items() if k not in IGNORE}


published = baseline(subprocess.check_output(["git", "show", f"HEAD:{PATH}"], text=True))
fresh = baseline(Path(PATH).read_text(encoding="utf-8"))
changed = {k: (published.get(k), fresh.get(k)) for k in published.keys() | fresh.keys() if published.get(k) != fresh.get(k)}
for name, (before, after) in sorted(changed.items()):
    print(f"CHANGED {name}: published {before}, now {after}")
if changed:
    sys.exit(1)
print(f"Baseline matches the published results on {published['tickets']} tickets.")
