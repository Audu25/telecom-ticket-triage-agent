# Telecom Ticket Triage Agent — Senior FDE Upgrade

Production-shaped upgrade of Ufedo Audu's Telecom Ticket Triage Agent
(original: github.com/Audu25/telecom-ticket-triage-agent · case study:
ufedoaudu.dev/work/telecom-ticket-triage). This folder is a fresh,
original implementation of the documented design plus the production
layer.

**Headline (measured, v1 baseline, 2026-12-23):** 82.8% accuracy on 99
clear hard tickets · 92.9% when auto-routing · 100% outage recall (30/30)
· 15 false urgents · 92.9% of vague tickets handed to a human · $0/ticket.
Claude agent: built, **not yet scored** — no numbers are claimed for it.
Customer and data are synthetic; see `docs/case-study.md` limitations.

## Operations console & monitoring (local demo · synthetic load)

![Operations console running locally against synthetic demo load (120 seeded tickets, simulated ISP). Not production traffic.](docs/assets/console-preview.svg)

![Grafana dashboard (provisioned in the repo) over Prometheus triage_* metrics, previewed from the same local synthetic load.](docs/assets/grafana-dashboard-preview.svg)

Both previews are rendered from a local run seeded with synthetic demo
load — LOCAL DEMO · SYNTHETIC LOAD, not production traffic. The live
dashboard ships in `monitoring/grafana/dashboards/` and comes up with
`docker compose up`.

## Run it (one command)

```bash
./run.sh            # creates .venv, installs deps, serves on :8000
# or the full platform stack (app + Prometheus + Grafana):
docker compose up --build
python3 scripts/seed_demo.py --count 120   # SYNTHETIC demo load only
```

- **Operations console:** http://localhost:8000/ (KPIs, live triage,
  human-review queue, audit trail, evaluation panel)
- **API docs:** http://localhost:8000/docs
- **Prometheus:** http://localhost:9090 (scrapes `/metrics/prometheus`;
  JSON summary stays at `/metrics`)
- **Grafana:** http://localhost:3000 (admin / `$GRAFANA_ADMIN_PASSWORD`,
  default `admin` — local demo only; dashboard provisioned under the
  Telecom Triage folder)
- **Kubernetes:** `kubectl apply -k k8s/` — see `k8s/README.md`
  (shape only, not applied to a live cluster)

Or from the shell:

```bash
curl -X POST localhost:8000/triage -H 'content-type: application/json' \
  -d '{"text":"whole street offline, neighbours too"}'
curl -X POST localhost:8000/webhooks/zendesk -H 'content-type: application/json' \
  -d '{"ticket":{"id":1,"subject":"help","description":"it is broken"}}'
curl localhost:8000/review-queue?status=pending
curl -X POST localhost:8000/review-queue/<id>/approve \
  -H 'content-type: application/json' \
  -d '{"reviewer":"ufedo","corrected_category":"technical"}'
curl localhost:8000/health ; curl localhost:8000/metrics ; curl localhost:8000/metrics/prometheus ; curl localhost:8000/audit
```

Provider selection: `TRIAGE_PROVIDER=auto|deterministic|claude`.
`auto` uses Claude only if `ANTHROPIC_API_KEY` is set in your environment;
otherwise the offline deterministic baseline runs. Keys are never accepted
in request bodies or written to logs.

## Test and evaluate

```bash
.venv/bin/python -m pytest tests/ -q          # guards, PII, API flow
.venv/bin/python -m eval.run_eval             # offline sample-set scores
.venv/bin/python -m eval.gate                 # CI regression gate
ANTHROPIC_API_KEY=... .venv/bin/python -m eval.run_eval --provider claude \
  --csv <path-to-113-ticket-eval.csv> --out eval/claude_results.json
```

## Layout

| Path | What |
|---|---|
| `app/main.py` | FastAPI endpoints: / (console), /triage, /webhooks/zendesk, /review-queue, /audit, /health, /metrics, /metrics/prometheus |
| `app/static/console.html` | Senior operations console (vanilla HTML/CSS/JS, no CDN) |
| `app/metrics_prom.py` | Dependency-free Prometheus registry (counters, latency histogram, gauges) |
| `monitoring/` | Prometheus scrape config + provisioned Grafana datasource/dashboard (12 panels) |
| `k8s/` | Kubernetes manifests: deployment, service, HPA, config/secret templates, ServiceMonitor, dashboard ConfigMap |
| `scripts/seed_demo.py` | Seeds clearly-labelled SYNTHETIC demo load |
| `scripts/render_assets.py` | Renders labelled website preview images from a seeded service |
| `docs/assets/`, `docs/website-assets.md` | Console/dashboard previews + placement & honest captions for ufedoaudu.dev |
| `app/providers.py` | Provider abstraction: offline deterministic + Claude tool-use |
| `app/guards.py` | Deterministic guards: outage⇒urgent, <60% or unclear⇒human, general reply on handoff |
| `app/pii.py` | PII redaction before model/log/storage |
| `app/service.py` | Orchestration, tracing spans, cost/latency accounting |
| `app/store.py` | Review queue, append-only audit log (JSONL), metrics |
| `app/kb.py` | Approved-policy knowledge base |
| `eval/` | Scoring harness, CI gate, sample eval set + sample results |
| `tests/` | Guard, PII, provider and end-to-end API tests |
| `docs/case-study.md` | Senior decision-led case study |
| `docs/recruiter-assets.md` | 60s / 3min talk tracks, Q&A, LinkedIn + CV bullets |
| `docs/teach-me-guide.md` | Study guide so Ufedo owns every detail |
| `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | Packaging + CI (tests + eval gate) |

## What remains for Ufedo (needs his approval — NOT done)

1. **Score the Claude agent**: set `ANTHROPIC_API_KEY` (and optionally
   `CLAUDE_MODEL`, `CLAUDE_INPUT_USD_PER_MTOK`, `CLAUDE_OUTPUT_USD_PER_MTOK`
   from Anthropic's pricing page) and run the eval command above against
   the real 113-ticket set; publish whatever it actually scores, failures
   included.
2. **Fix a numbers nit before publishing**: the documented category split
   (30+28+22+20+14) sums to 114, not 113 — check which category is off
   by one against the eval CSV.
3. **Push to GitHub**: blocked on repository selection for the Muse
   GitHub App (403 on branch creation). Once Audu25/telecom-ticket-
   triage-agent and Audu25/Clientporfolio are selected, push branches
   + PRs for review; merging the portfolio PR to main deploys the
   site via Vercel. Nothing is merged/deployed yet.
4. **Update ufedoaudu.dev and LinkedIn** with `docs/case-study.md` and the
   Featured description in `docs/recruiter-assets.md` — not done.
5. Optional hardening: Postgres-backed queue/audit, real Zendesk API,
   shadow-mode rollout against live tickets.
