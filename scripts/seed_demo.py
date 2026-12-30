#!/usr/bin/env python3
"""Seed SYNTHETIC demo load into a running triage service.

Every ticket below is invented demo text for a simulated ISP — this is
not production traffic and the resulting dashboard numbers must be
labelled "local demo / synthetic load" wherever they are shown.

Usage:
    docker compose up --build        # or ./run.sh
    python3 scripts/seed_demo.py --count 120 --base-url http://localhost:8000
Then open the console (/) and Grafana (:3000, Telecom Triage folder).
"""
from __future__ import annotations

import argparse
import json
import random
import urllib.request

TEMPLATES = [
    # outage
    "Whole street offline since {t}, neighbours too, router light red",
    "Area outage again, everyone on our road has no internet",
    "No broadband and no dial tone for the whole building since {t}",
    "Internet down for the entire estate, neighbours confirming too",
    # technical
    "Wifi drops every evening in the back bedroom, fine near the router",
    "Speed test shows 12mbps instead of 500, wired ethernet too",
    "Router reboots itself several times a day since the firmware update",
    "VPN keeps disconnecting when I work from home, other sites fine",
    # billing
    "You charged me twice this month and the bill makes no sense",
    "Refund please for the outage last week, I was charged full price",
    "Billing charged me after I cancelled, please reverse it",
    "Why has my monthly bill gone up without any notice?",
    # account
    "Locked out of my account, password reset email never arrives",
    "Please change the name on my account after my marriage",
    "I need to add my partner as an authorised user on the account",
    "Moving house next month, how do I transfer my account?",
    # vague -> human review
    "it is broken", "help", "not working again", "???",
    "call me", "same problem as before",
]
TIMES = ["6pm", "this morning", "midnight", "lunchtime", "8am"]


def post(base: str, path: str, payload: dict) -> dict:
    req = urllib.request.Request(
        base + path, data=json.dumps(payload).encode(),
        headers={"content-type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--count", type=int, default=120)
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--seed", type=int, default=42,
                    help="fixed seed so demo screenshots are reproducible")
    args = ap.parse_args()
    rng = random.Random(args.seed)
    routes: dict[str, int] = {}
    for i in range(args.count):
        text = rng.choice(TEMPLATES).format(t=rng.choice(TIMES))
        result = post(args.base_url, "/triage",
                      {"text": text, "channel": "synthetic-demo-seed",
                       "ticket_id": f"DEMO-{i + 1:04d}"})
        routes[result["route"]] = routes.get(result["route"], 0) + 1
    print(f"Seeded {args.count} SYNTHETIC demo tickets -> {routes}")
    print("Console:  " + args.base_url + "/")
    print("Grafana:  http://localhost:3000 (Telecom Triage folder)")
    print("Label any screenshot: local demo, synthetic load.")


if __name__ == "__main__":
    main()
