"""Runs the fixed eval set against the baseline (logistic regression) and/or the LLM agent.

    python eval.py            # baseline only, free
    python eval.py --llm      # also runs the LLM agent (needs ANTHROPIC_API_KEY, costs money)

Writes results/eval_results.json and results/predictions_<version>.csv.
"""
import argparse, csv, json, statistics, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CONF = 0.6
rows = list(csv.DictReader(open("eval/eval_tickets.csv", encoding="utf-8")))


def run_baseline():
    import joblib
    model = joblib.load("triage_model.joblib")
    teams = {"outage": "Network Operations", "technical": "Tech Support", "billing": "Billing Team", "account": "Account Services"}
    out = []
    for r in rows:
        t0 = time.perf_counter()
        probs = model.predict_proba([r["ticket"]])[0]
        i = probs.argmax()
        cat, conf = model.classes_[i], float(probs[i])
        out.append({"category": cat, "priority": "urgent" if cat == "outage" else "normal", "confidence": round(conf, 2),
                    "route_to": "Human review" if conf < CONF else teams[cat], "cost_usd": 0.0,
                    "latency_s": time.perf_counter() - t0, "fallback": "low_confidence" if conf < CONF else None})
    return out


def run_llm(workers):
    import llm_agent
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(lambda r: llm_agent.triage(r["ticket"]), rows))


def score(preds):
    clear = [(r, p) for r, p in zip(rows, preds) if r["label"] != "unclear"]
    unclear = [(r, p) for r, p in zip(rows, preds) if r["label"] == "unclear"]
    outages = [(r, p) for r, p in clear if r["label"] == "outage"]
    non_out = [(r, p) for r, p in clear if r["label"] != "outage"]
    auto = [(r, p) for r, p in clear if p["route_to"] != "Human review"]
    lat = sorted(p["latency_s"] for p in preds)
    pct = lambda n, d: round(100 * n / d, 1) if d else None
    return {
        "tickets": len(rows), "clear_tickets": len(clear), "unclear_tickets": len(unclear),
        "accuracy_pct": pct(sum(p["category"] == r["label"] for r, p in clear), len(clear)),
        "accuracy_when_auto_routed_pct": pct(sum(p["category"] == r["label"] for r, p in auto), len(auto)),
        "auto_routed_pct": pct(len(auto), len(clear)),
        "outage_recall_pct": pct(sum(p["priority"] == "urgent" for r, p in outages), len(outages)),
        "outages_in_set": len(outages),
        "false_urgent_count": sum(p["priority"] == "urgent" for r, p in non_out + unclear),
        "unclear_sent_to_human_pct": pct(sum(p["route_to"] == "Human review" for r, p in unclear), len(unclear)),
        "cost_per_ticket_usd": round(statistics.mean(p["cost_usd"] for p in preds), 5),
        "latency_median_s": round(statistics.median(lat), 3),
        "latency_p95_s": round(lat[int(0.95 * (len(lat) - 1))], 3),
        "api_fallbacks": sum(1 for p in preds if str(p.get("fallback", "")).startswith(("api_", "no_", "model_"))),
    }


def save(name, preds):
    with open(f"results/predictions_{name}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "ticket", "label", "tags", "pred_category", "priority", "confidence", "route_to", "correct"])
        for r, p in zip(rows, preds):
            ok = (p["route_to"] == "Human review") if r["label"] == "unclear" else p["category"] == r["label"]
            w.writerow([r["id"], r["ticket"], r["label"], r["tags"], p["category"], p["priority"], p["confidence"], p["route_to"], int(ok)])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    Path("results").mkdir(exist_ok=True)
    path = Path("results/eval_results.json")
    res = json.loads(path.read_text()) if path.exists() else {}
    res["eval_set"] = "eval/eval_tickets.csv"
    versions = [("baseline_logreg", run_baseline)] + ([("llm_agent", lambda: run_llm(a.workers))] if a.llm else [])
    for name, fn in versions:
        preds = fn()
        res[name] = score(preds)
        if name == "llm_agent":
            import llm_agent
            res[name]["model"] = llm_agent.MODEL
            res[name]["workers"] = a.workers
        res[name]["run_at"] = time.strftime("%Y-%m-%d")
        save(name, preds)
        print(name, json.dumps(res[name], indent=2))
    path.write_text(json.dumps(res, indent=2))
