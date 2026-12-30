# Telecom Ticket Triage Agent

[![CI](https://github.com/Audu25/telecom-ticket-triage-agent/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Audu25/telecom-ticket-triage-agent/actions/workflows/ci.yml)

Sorts support tickets for an internet provider, flags outages as urgent, routes each ticket to a
team and drafts a first reply. Safety rules run in code, and anything uncertain goes to a person.

**This is a simulated engagement on synthetic data.** The customer is fictional and it has never
run in a live support team. The full story is in the
[case study](https://www.ufedoaudu.dev/work/telecom-ticket-triage).

## Run the evaluation

```bash
pip install -r requirements-eval.txt
python eval.py            # first model only: free, no API key
python eval.py --llm      # also scores the Claude agent: needs ANTHROPIC_API_KEY and costs money
```

## Results

A fixed set of 113 deliberately hard tickets: 99 clear and 14 vague. Measured 23 December 2026.

| Measure | First model (logistic regression) |
|---|---|
| Outages flagged urgent | 100% (30 of 30) |
| Right category, clear tickets | 82.8% (82 of 99), against a 90% target |
| Clear tickets routed without a person | 42.4% (42 of 99) |
| Right category when routed without a person | 92.9% (39 of 42) |
| Vague tickets sent to a person | 92.9% (13 of 14) |
| Tickets wrongly flagged urgent | 15 |
| Cost per ticket | $0 |

The Claude agent (`llm_agent.py`) is built and has not been scored yet. Every prediction is in
[`results/`](results/).

## What is in here

- **First model:** `train.py` and `eval.py`. This is what the results above measure.
- **Claude agent:** `llm_agent.py`, scored by `eval.py --llm`.
- **Service:** `app/`, a FastAPI service with guards, a review queue and an audit log. It decides
  with offline keyword rules or its own Claude provider, not with the first model.

## Operations console & monitoring (local demo · synthetic load)

![Operations console running locally against synthetic demo load (120 seeded tickets, simulated ISP). Not production traffic.](docs/assets/console-preview.svg)

![Grafana dashboard (provisioned in the repo) over Prometheus triage_* metrics, previewed from the same local synthetic load.](docs/assets/grafana-dashboard-preview.svg)

Both previews are rendered from a local run seeded with synthetic demo
load — LOCAL DEMO · SYNTHETIC LOAD, not production traffic. The live
dashboard ships in `monitoring/grafana/dashboards/` and comes up with
`docker compose up`.

## Run the service

```bash
./run.sh            # creates .venv, installs dependencies, serves on :8000
# or the full stack (app, Prometheus and Grafana):
docker compose up --build
python3 scripts/seed_demo.py --count 120   # synthetic demo load only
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

## Test the service

```bash
pip install -r requirements.txt
python -m pytest -q      # 17 tests: guards, redaction, providers, API flow, metrics
python -m eval.gate      # keyword rules against their floor, on a 24-ticket sample
```

CI runs both on every change, re-runs the 113-ticket evaluation of the first model, and fails if
its results no longer match the published ones.

## Layout

| Path | What |
|---|---|
| `app/main.py` | FastAPI endpoints: / (console), /triage, /webhooks/zendesk, /review-queue, /audit, /health, /metrics, /metrics/prometheus |
| `app/static/console.html` | Operations console (vanilla HTML/CSS/JS, no CDN) |
| `app/metrics_prom.py` | Dependency-free Prometheus registry (counters, latency histogram, gauges) |
| `monitoring/` | Prometheus scrape config + provisioned Grafana datasource/dashboard (12 panels) |
| `k8s/` | Kubernetes manifests: deployment, service, HPA, config/secret templates, ServiceMonitor, dashboard ConfigMap |
| `scripts/seed_demo.py` | Seeds clearly-labelled SYNTHETIC demo load |
| `scripts/render_assets.py` | Renders labelled website preview images from a seeded service |
| `docs/assets/` | Console and dashboard previews |
| `app/providers.py` | Provider abstraction: offline deterministic + Claude tool-use |
| `app/guards.py` | Deterministic guards: outage⇒urgent, <60% or unclear⇒human, general reply on handoff |
| `app/pii.py` | PII redaction before model/log/storage |
| `app/service.py` | Orchestration, tracing spans, cost/latency accounting |
| `app/store.py` | Review queue, append-only audit log (JSONL), metrics |
| `app/kb.py` | Approved-policy knowledge base |
| `eval/` | Scoring harness, CI gate, sample eval set + sample results |
| `tests/` | Guard, PII, provider and end-to-end API tests |
| `docs/case-study.md` | Case study |
| `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` | Packaging + CI (tests + eval gate) |
