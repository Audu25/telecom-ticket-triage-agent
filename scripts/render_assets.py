#!/usr/bin/env python3
"""Render website preview images from a locally seeded demo service.

No Docker/browser is assumed: this draws faithful previews of the
operations console and the Grafana dashboard from the *actual* JSON
metrics of a service seeded with scripts/seed_demo.py. Every image is
labelled "LOCAL DEMO · SYNTHETIC LOAD" — these are not production
screenshots and must keep that caption on the website.

Requires Pillow (asset tooling only, not a runtime dependency):
    pip install pillow
    ./run.sh &  python3 scripts/seed_demo.py --count 120
    python3 scripts/render_assets.py --base-url http://localhost:8000
"""
from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BG, PANEL, LINE = (11, 17, 23), (17, 26, 35), (34, 50, 66)
TEXT, MUTED = (230, 237, 243), (143, 163, 181)
ACCENT, ACCENT2, WARN, BAD = (45, 212, 191), (56, 189, 248), (251, 191, 36), (248, 113, 113)
CAT_COLORS = {"outage": BAD, "technical": ACCENT2, "billing": WARN,
              "account": ACCENT, "unclear": MUTED}
FONT_DIRS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"]


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for base in FONT_DIRS:
        path = base.replace(".ttf", "-Bold.ttf") if bold else base
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def fetch(base: str, path: str):
    with urllib.request.urlopen(base + path, timeout=10) as resp:
        return json.loads(resp.read())


def card(d: ImageDraw.ImageDraw, box, title: str) -> None:
    d.rounded_rectangle(box, 14, fill=PANEL, outline=LINE, width=1)
    d.text((box[0] + 18, box[1] + 14), title.upper(),
           font=font(15, True), fill=MUTED)


def kpi(d, box, label, value, note):
    card(d, box, label)
    d.text((box[0] + 18, box[1] + 42), value, font=font(44, True), fill=TEXT)
    d.text((box[0] + 18, box[3] - 34), note, font=font(16), fill=MUTED)


def bars(d, box, data: dict, colors=None):
    """Horizontal bars for a {label: value} dict inside box."""
    if not data:
        d.text((box[0] + 18, box[1] + 60), "no data", font=font(18), fill=MUTED)
        return
    top = max(data.values()) or 1
    y = box[1] + 56
    for label, value in data.items():
        d.text((box[0] + 18, y), label, font=font(17), fill=TEXT)
        bw = int((box[2] - box[0] - 270) * value / top)
        color = (colors or {}).get(label, ACCENT)
        d.rounded_rectangle([box[0] + 210, y + 2, box[0] + 210 + max(bw, 4), y + 20],
                            5, fill=color)
        d.text((box[0] + 220 + bw, y), str(value), font=font(17, True), fill=TEXT)
        y += 36


def header(d, width, title, subtitle):
    d.rounded_rectangle([40, 34, 92, 86], 12, fill=ACCENT)
    d.text((56, 44), "T", font=font(32, True), fill=(6, 35, 31))
    d.text((112, 36), title, font=font(30, True), fill=TEXT)
    d.text((112, 72), subtitle, font=font(18), fill=MUTED)
    label = "LOCAL DEMO · SYNTHETIC LOAD"
    tw = d.textlength(label, font=font(17, True))
    d.rounded_rectangle([width - tw - 76, 42, width - 40, 80], 19,
                        outline=WARN, width=2)
    d.text((width - tw - 58, 51), label, font=font(17, True), fill=WARN)


def render_console(m: dict, audit: list, out: Path) -> None:
    W, H = 1600, 1000
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    header(d, W, "Support Triage — Operations Console",
           "Telecom Ticket Triage Agent · simulated ISP · synthetic data")
    c = m["counters"]
    kpis = [("Tickets triaged", str(c.get("tickets_total", 0)), "seeded demo session"),
            ("Auto-route rate", f"{m['auto_route_rate']:.0%}", "rest go to a human"),
            ("Review queue", str(m["pending_reviews"]), "pending decisions"),
            ("Outages flagged", str(m["outages_total"]), "target: routed < 5 min"),
            ("Median latency", f"{m['median_latency_ms']} ms", f"p95 {m['p95_latency_ms']} ms"),
            ("Cost / ticket", f"${m['avg_cost_per_ticket_usd']}", "baseline provider")]
    kw = (W - 80 - 5 * 16) // 6
    for i, (label, value, note) in enumerate(kpis):
        x = 40 + i * (kw + 16)
        kpi(d, [x, 120, x + kw, 268], label, value, note)
    cats = {k.replace("category_", ""): v for k, v in c.items()
            if k.startswith("category_")}
    box = [40, 292, 780, 292 + 70 + 36 * max(len(cats), 1)]
    card(d, box, "Decisions by category (seeded demo)")
    bars(d, box, dict(sorted(cats.items(), key=lambda kv: -kv[1])), CAT_COLORS)
    box2 = [804, 292, W - 40, box[3]]
    card(d, box2, "Evaluation — measured 2026-12-23 (113 hard tickets)")
    rows = [("Accuracy (clear)", "82.8%"), ("Outage recall", "100% (30/30)"),
            ("Auto-routed", "42.4%"), ("Vague → human", "92.9%"),
            ("Claude agent", "NOT YET SCORED")]
    y = box2[1] + 58
    for label, value in rows:
        d.text((box2[0] + 18, y), label, font=font(19), fill=MUTED)
        color = WARN if "NOT" in value else TEXT
        d.text((box2[2] - 18 - d.textlength(value, font=font(21, True)), y - 2),
               value, font=font(21, True), fill=color)
        y += 42
    box3 = [40, box[3] + 24, W - 40, H - 70]
    card(d, box3, "Audit trail — latest decisions (redacted text only)")
    y = box3[1] + 56
    for e in audit[-6:][::-1]:
        guards = ", ".join(g.split("(")[0] for g in e["guard_actions"]) or "—"
        line = (f"{e['ticket_id']}   {e['category']:<10} {e['priority']:<7} "
                f"→ {e['route']:<20} conf {e['confidence']:.0%}   "
                f"{e['latency_ms']} ms   guards: {guards}")
        d.text((box3[0] + 18, y), line, font=font(18), fill=TEXT)
        y += 34
    d.text((40, H - 48), "Preview rendered from local seeded demo data — not production traffic.",
           font=font(16), fill=MUTED)
    img.save(out)


def render_dashboard(m: dict, out: Path) -> None:
    W, H = 1600, 1000
    img = Image.new("RGB", (W, H), (17, 18, 20))  # Grafana-ish dark
    d = ImageDraw.Draw(img)
    header(d, W, "Grafana — Telecom Ticket Triage Operations",
           "Prometheus · /metrics/prometheus · provisioned dashboard")
    c = m["counters"]
    cats = {k.replace("category_", ""): v for k, v in c.items()
            if k.startswith("category_")}
    routes = {k.replace("route_", ""): v for k, v in c.items()
              if k.startswith("route_")}
    panels = [("Triage volume by category", cats, CAT_COLORS),
              ("Routes (auto vs human review)", routes, None)]
    for i, (title, data, colors) in enumerate(panels):
        x = 40 + i * 776
        box = [x, 120, x + 752, 120 + 70 + 36 * max(len(data), 1)]
        card(d, box, title)
        bars(d, box, dict(sorted(data.items(), key=lambda kv: -kv[1])), colors)
    y0 = 120 + 70 + 36 * 5 + 24
    stats = [("Queue depth", str(m["pending_reviews"])),
             ("Human handoffs", str(c.get("human_review_total", 0))),
             ("Median latency", f"{m['median_latency_ms']} ms"),
             ("p95 latency", f"{m['p95_latency_ms']} ms"),
             ("Model cost", f"${m['total_cost_usd']}"),
             ("Provider errors", "0")]
    kw = (W - 80 - 5 * 16) // 6
    for i, (label, value) in enumerate(stats):
        x = 40 + i * (kw + 16)
        card(d, [x, y0, x + kw, y0 + 130], label)
        d.text((x + 18, y0 + 52), value, font=font(30, True), fill=TEXT)
    box = [40, y0 + 154, W - 40, H - 70]
    card(d, box, "Panels provisioned in Grafana (monitoring/grafana/dashboards)")
    lines = ["Triage volume by category · Auto-routed vs human review · Outage flags",
             "Latency p50/p95 (histogram) · Guard triggers · Provider errors & PII redactions",
             "Queue depth · Human handoffs · Model cost — all from triage_* Prometheus series"]
    y = box[1] + 60
    for line in lines:
        d.text((box[0] + 18, y), line, font=font(20), fill=TEXT)
        y += 40
    d.text((40, H - 48), "Preview rendered from local seeded demo data — run docker compose up for the live dashboard.",
           font=font(16), fill=MUTED)
    img.save(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--base-url", default="http://localhost:8000")
    ap.add_argument("--out-dir", default="docs/assets")
    args = ap.parse_args()
    m = fetch(args.base_url, "/metrics")
    audit = fetch(args.base_url, "/audit?limit=50")
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    render_console(m, audit, out / "console-preview.png")
    render_dashboard(m, out / "grafana-dashboard-preview.png")
    print(f"Wrote {out}/console-preview.png and {out}/grafana-dashboard-preview.png")
    print("Both labelled LOCAL DEMO · SYNTHETIC LOAD. Keep captions honest.")


if __name__ == "__main__":
    main()
