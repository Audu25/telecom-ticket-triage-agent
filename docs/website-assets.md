# Website assets — where they go on ufedoaudu.dev

Ready-to-publish images for the Telecom Ticket Triage case-study page
(`app/work/telecom-ticket-triage/page.tsx` in Audu25/Clientporfolio).
Nothing has been pushed yet — GitHub write access is pending Ufedo's
repository selection. When it lands: copy these into the portfolio repo
(e.g. `public/images/triage/`), reference them from the case-study page,
open a PR, and merging to `main` deploys via Vercel.

## 1. `assets/console-preview.png` (1600×1000)

- **Placement:** hero/selected-work image for the project, and again at
  the top of the case-study page under the outcome snapshot.
- **What it shows:** the operations console after seeding 120 synthetic
  demo tickets locally — 72% auto-routed, 33 in human review, 26 outages
  flagged, median latency 0.1 ms (deterministic baseline), plus the
  measured evaluation panel with Claude marked NOT YET SCORED.
- **Honest caption (use verbatim or equivalent):**
  > Operations console running locally against synthetic demo load
  > (120 seeded tickets, simulated ISP). Not production traffic.
- **Alt text:** "Dark operations console showing triage KPIs, decisions
  by category, evaluation results and an audit trail. Labelled local
  demo, synthetic load."

## 2. `assets/grafana-dashboard-preview.png` (1600×1000)

- **Placement:** "Production layer / observability" section of the
  case-study page, next to the architecture description.
- **What it shows:** the provisioned Grafana dashboard's panels
  (category volume, auto vs human routes, queue depth, handoffs,
  latency, cost) rendered from the same seeded local run. The live
  dashboard itself ships in `monitoring/grafana/dashboards/` and comes
  up with `docker compose up` (Grafana on :3000, Prometheus on :9090).
- **Honest caption:**
  > Grafana dashboard (provisioned in the repo) over Prometheus
  > `triage_*` metrics, previewed from the same local synthetic load.
- **Alt text:** "Grafana-style dashboard preview with triage volume,
  routing, queue depth and latency panels. Labelled local demo,
  synthetic load."

## Regenerating / replacing with real screenshots

These previews were rendered from real seeded metrics because this VM
has no Docker or browser. On a machine with Docker:

```bash
docker compose up --build
python3 scripts/seed_demo.py --count 120
# console: http://localhost:8000/   Grafana: http://localhost:3000
```

Screenshot both, keep the "local demo · synthetic load" caption, and
swap the files. Re-render the previews any time with
`python3 scripts/render_assets.py` (needs Pillow) against a seeded
service. Never present seeded numbers as customer/production results;
the only measured quality numbers remain the 2026-12-23 baseline eval
(82.8% accuracy, 100% outage recall, 42.4% auto-routed, 92.9%
vague→human), and the Claude agent stays "not yet scored" until it is
run with Ufedo's Anthropic API key.
