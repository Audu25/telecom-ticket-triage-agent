# Telecom Ticket Triage Agent — Case Study

**Ufedo — Forward Deployed AI Engineer, London**
7+ years across telecoms, food delivery and digital health. Comcast FDE (Oct 2025–present), HelloFresh (Nov 2024–Oct 2025), eHealth4everyone AI Engineer (Jan 2019–Aug 2023). AWS Solutions Architect – Associate (Nov 2025), CKA (Sep 2024). LangGraph, RAG, Python, FastAPI, OpenAI, Claude, AWS, Azure, Kubernetes.

## Outcome snapshot

A ticket-triage system for a simulated ISP handling ~5,000 tickets/day, designed so genuine outages stop waiting behind password resets. I built and measured a classical ML baseline, built a Claude agent with deterministic safety guards around it, and — in this upgrade — wrapped both in a production service layer: FastAPI, a human-review queue, audit logging, PII redaction, tracing with per-ticket cost/latency, and an eval harness with a CI regression gate.

Headline numbers, stated exactly as measured:

| Measure | Discovery target | v1 baseline (measured 2026-12-23) | Claude agent (v2) |
|---|---|---|---|
| Outage routed | < 5 min | Not measured live; 100% outage recall (30/30) on eval set | Built; **eval pending** |
| Other tickets routed | < 15 min | Not measured live; ~1 ms/ticket inference | Built; **eval pending** |
| Tagging accuracy | ≥ 90% | **82.8%** (category correct over 99 clear tickets; handoff counts as a miss) | **Not yet scored — no API key available** |
| Accuracy when it auto-routes | — | **92.9%** | Pending |
| Share auto-routed | — | **42.4%** | Pending |
| Vague tickets sent to a human | — | **92.9%** | Guarded by design; pending measurement |
| False urgents | — | 15 | Pending |
| Marginal cost / latency | — | $0/ticket, ~1 ms | Pending; measured per ticket by tracing once scored |
| Duplicates | −1/3 | Not yet evidenced | Not yet evidenced |

Two honest readings of that table. First, the baseline does **not** yet meet the ≥90% accuracy target overall — it clears it only on the subset it is confident enough to auto-route. Second, there are no Claude numbers to quote yet, and I am not going to invent any. The interesting result so far is not a headline score; it is that the evaluation told me precisely where the system fails, and the architecture is built so those failures land with a human instead of in the wrong queue.

## The customer problem

The simulated ISP receives roughly 5,000 support tickets a day. Eight agents read and route them by hand. Routing alone takes around four hours on a normal day and over a day when busy. Because the queue is effectively first-come-first-served at the routing step, a street-level outage can sit behind password resets and billing questions. Duplicates compound the problem: the same incident generates multiple tickets, each consuming agent reading time, with no early signal that they are the same event.

The cost is not just agent time. It is time-to-first-action on the tickets that matter most. An outage that is identified in four hours has already generated repeat contacts, churn risk and a support backlog that makes the next day worse.

## Discovery and success metrics

I treated this as a forward-deployed engagement, not a modelling exercise: agree what "good" means with the customer before building anything. The targets agreed in discovery were operational, not model-shaped:

- **Outages routed in under 5 minutes** — the single most valuable outcome.
- **All other tickets routed in under 15 minutes.**
- **≥90% tagging accuracy** — the level at which the operations team said they would trust automated routing.
- **Duplicates reduced by one third.**

Those targets shaped every later decision. In particular, the 5-minute outage target is why outage detection is treated as a recall problem first (never miss one) and a precision problem second (false alarms are costly but recoverable), and why the system is allowed — encouraged — to hand uncertain tickets to a human rather than guess. A fast wrong route is worse than a slightly slower human one for everything except outages, where a fast escalation is the safe failure mode.

## Scope

**In scope**

- Classify each ticket as outage, technical, billing, account or unclear.
- Flag outages as urgent.
- Route to the responsible team.
- Draft a first reply grounded in approved policies.
- Hand anything the system is unsure about to a human reviewer.

**Out of scope**

- Live Zendesk integration (a mock webhook stands in for it; see Production layer).
- Non-English tickets.

Scoping out the live integration was deliberate: the risk in this system is triage quality and failure behaviour, not API plumbing. Proving those first, against a mock, keeps the eventual integration a small, well-understood step.

## Architecture

Two triage engines sit behind one service, so they can be compared on identical inputs and swapped without changing the surrounding system:

1. **v1 — TF-IDF + logistic regression.** A classical text classifier. Cheap, fast (~1 ms/ticket, $0 marginal cost), deterministic, and a credible baseline that any fancier approach has to beat to justify itself.
2. **v2 — Claude agent with tool use.** The agent can call `search_knowledge_base` over 11 approved policies to ground its first-reply draft, and must return its decision through `submit_triage` as structured JSON — category, urgency, routing, confidence and draft reply in a schema the rest of the system can validate, log and act on. No free-text parsing of model output anywhere downstream.

Around both sits a **provider abstraction**: an offline deterministic provider runs with no external dependency (which is what makes the service testable and demoable anywhere), and the Claude provider activates only when `ANTHROPIC_API_KEY` is set. The service never silently depends on a key being present, and never fails open into an unguarded model call.

The request path is: ticket arrives (mock Zendesk webhook) → PII is redacted → provider produces a structured triage decision → deterministic guards are applied in code → confident decisions are routed with a drafted first reply; everything else enters the human-review queue → every step is written to the audit log with tracing, cost and latency attached.

## Key decisions and tradeoffs

### Deterministic guards in code, not model confidence

The safety-critical rules do not live in a prompt. They live in code, where they can be unit-tested and cannot be talked out of existence by a strange ticket:

- **Outages are always urgent.** If the decision says outage, urgency is set by rule, whatever the model proposed.
- **Confidence below 60%, an "unclear" classification, a model refusal, or an API error all route to human review**, with a general holding reply drafted for the customer.

This split is the core design principle: the model does judgement (what is this ticket about, what should we say), and code does policy (what are we never willing to automate). A model can be wrong about a category; it cannot be wrong about whether a low-confidence ticket reaches a human, because that decision is not the model's to make.

### The 60% confidence threshold: precision bought with coverage

The threshold is a dial between two failure costs. Lower it and more tickets auto-route (higher coverage, faster median routing) but more of those routes are wrong. Raise it and auto-routing gets safer while humans absorb more of the queue — recreating the original bottleneck.

The v1 numbers show the trade concretely: at the current operating point the baseline auto-routes 42.4% of tickets at 92.9% accuracy, while its overall accuracy — counting every handoff as a miss — is 82.8%. That gap is the price of caution, paid deliberately. The threshold is not sacred; it is a starting point to be re-tuned per category with real traffic, because the right setting for billing (wrong route = mild delay) is not the right setting anywhere near outages.

### Baseline and LLM: why keep both

It would have been simpler to build only the Claude agent. Keeping the TF-IDF baseline earns its place three ways:

- **It is the bar.** If an LLM agent cannot beat a logistic regression on the same fixed eval set, the extra cost, latency and operational surface are not justified. Without a baseline, "the agent works well" is unfalsifiable.
- **It is the fallback.** It runs offline, at $0/ticket and ~1 ms, with no API dependency. If the model provider is down, triage degrades to the baseline plus human review instead of stopping.
- **It is the diagnostic.** Its failures are legible — specific words and phrasings pull it toward specific wrong categories — which made the failure analysis below possible. That legibility is what a customer conversation about risk actually needs.

The likely end-state with a real customer is a cascade — baseline handles the clear majority, LLM handles ambiguity and drafting — but that is a decision to make with measured Claude numbers in hand, not before.

### A general reply on handoff, not silence and not a guess

When a ticket goes to human review, the customer still gets a general acknowledgement reply. The alternative failure modes are both worse: silence reads as being ignored (and generates duplicate tickets — one of the original problems), while sending a specific drafted reply for a ticket the system did not understand risks confidently wrong advice. A holding reply buys the human reviewer time without making promises the system cannot keep.

## Evaluation rigor and failure analysis

### The eval set is designed to be hard, and fixed

Evaluation runs against a fixed set of 113 hard synthetic tickets: 30 outage, 28 technical, 22 billing, 20 account and 14 vague. They are written the way customers actually write — slang, typos, mixed issues in one ticket, and single-home faults that look like area outages. The set is fixed so results are comparable across versions; when the Claude agent is scored, it will be scored on exactly these tickets.

Definitions are set to prevent gaming the headline number:

- **Accuracy** = category correct over the 99 clear tickets. **A handoff counts as a miss.** A system cannot inflate accuracy by refusing everything hard; caution shows up in the score.
- Coverage (share auto-routed) and accuracy-when-auto-routing are reported alongside, so the precision/coverage trade is visible rather than hidden inside one number.
- Outage recall and false urgents are reported separately, because they carry asymmetric operational cost.

### The 100%-clean trap

The first model scored 100% on clean, well-written tickets — and 50% (2/4) on messy ones. That gap is the whole lesson: a tidy eval set measures how well the model handles tickets nobody sends. I retrained with slang and typos included and reached 12/12 on the messy sample, which felt like progress and was, narrowly. The harder 113-ticket set then exposed the real level: 82.8% overall. Each round of evaluation made the number worse and the knowledge better. I would rather present an honest 82.8% with a named failure mode than a flattering 100% that collapses on first contact with real customers.

### v1 results (measured 2026-12-23)

- **82.8% accuracy** over 99 clear tickets, handoffs counted as misses — below the ≥90% target.
- **92.9% accuracy when it auto-routes**, on **42.4%** of tickets auto-routed. When it commits, it is usually right; it commits less than half the time.
- **100% outage recall (30/30).** Every genuine outage in the set was caught. Against the 5-minute outage target, this is the number that matters most.
- **15 false urgents.** The cost of that recall: tickets escalated as urgent that were not outages.
- **92.9% of vague tickets sent to a human.** The system mostly knows when it does not know.
- **$0/ticket, ~1 ms** inference.

### The key failure: one home vs. an area

The dominant failure is distinguishing a **single-home fault from an area outage**. Nine technical tickets — one household's problem — were classified as outages, and two of those were auto-routed to Network Ops as urgent. The language overlaps heavily ("no internet since this morning", "whole house is down" vs. "whole street is down"), and a TF-IDF model sees word overlap, not scope. Secondary failures: IPv6, VPN and router-login issues mislabelled into neighbouring categories.

Operationally, this failure direction is the tolerable one — a false urgent costs Network Ops a look; a missed outage costs hours — which is why the guards bias that way. But 15 false urgents at 5,000 tickets/day would not scale as noise; it would become its own queue. This is precisely the judgement call — reading scope and context, not keywords — where the Claude agent is expected to earn its cost. Expected, not assumed: that claim stays unmade until the agent is scored on the same set.

**Claude agent evaluation: pending.** The agent is built, with tool use and guards in place, but has not been scored because no API key was available. No accuracy, cost or latency figures exist for it yet, and none are claimed anywhere in this document.

## Production layer

Built in this upgrade, around the triage engines:

- **FastAPI service** exposing the triage workflow as a deployable API.
- **Provider abstraction** — offline deterministic provider by default; Claude provider only when `ANTHROPIC_API_KEY` is set.
- **Mock Zendesk webhook** — the integration boundary is exercised end-to-end without pretending a live integration exists.
- **Human-review queue** with list / approve / reject, so handoffs are a workflow, not a dead letter box. Reviewer decisions are also the raw material for future labelled training and eval data.
- **Audit log** — every decision, guard intervention and reviewer action recorded, so any routing outcome can be reconstructed after the fact.
- **PII redaction before the model and before logging** — customer data is minimised at the boundary, not scrubbed as an afterthought.
- **Tracing with per-ticket cost and latency** — the unit economics of triage are observable per ticket, which is what makes a cost conversation with a customer factual.
- **Health and metrics endpoints** for operating the service.
- **Eval harness with a CI regression gate** — the fixed eval set runs in CI, so a prompt, model or threshold change that regresses triage quality fails the build instead of reaching customers.
- **Docker** packaging for reproducible deployment.

The point of this layer is that triage quality is only half the product. The other half is being able to run it, observe it, audit it and change it safely — the difference between a demo and something an operations team can be handed.

## Rollout plan: shadow → assisted → auto-route

No stage is entered on enthusiasm; each has a gate tied to the discovery targets.

1. **Shadow mode.** The system triages real tickets but takes no action; its decisions are compared against the human agents' actual routing. *Gate to proceed:* outage recall at or near 100% on live traffic, tagging accuracy trending to the ≥90% target, and every disagreement reviewed and categorised. This stage also produces the first honestly labelled, real-distribution dataset.
2. **Assisted mode.** The system routes and drafts, but a human approves before anything reaches the customer or the destination team — effectively the review queue applied to everything. *Gate to proceed:* approval rate and edit distance on drafts show the system is right often enough that review is verification, not rework; false-urgent rate low enough that Network Ops trusts the urgent flag.
3. **Auto-route, per category.** Categories graduate individually, starting where a wrong route is cheapest (e.g. billing, account) and only later approaching anything outage-adjacent. Outages keep their deterministic urgent guard at every stage. *Gate per category:* sustained accuracy at target in assisted mode, with the CI eval gate green. Any category can be demoted back to assisted mode if live metrics regress — the audit log and tracing exist to make that call quickly and defensibly.

## Risks and limitations

- The customer ("Dana"), all tickets and the knowledge base are synthetic, and the system has never run live; labels were author-written with AI help and not independently reviewed, so eval results measure performance against my own labelling judgement, not ground truth.
- **Claude agent unscored.** The central v2 claim — that an LLM resolves the one-home-vs-area failure better than the baseline — is currently a hypothesis with an architecture, not a result.
- **Accuracy below target.** 82.8% overall against a ≥90% target; the gap is concentrated in known failure modes, but it is a gap.
- **Duplicate reduction unproven.** The −1/3 target has no measurement behind it yet; triage quality is a prerequisite, not the mechanism.
- **Confidence calibration unknown.** The 60% threshold assumes confidence scores mean something comparable across categories and providers; that needs calibration against real outcomes.
- **English only, no live Zendesk.** Both are scoped exclusions that a real deployment would need to close, and non-English traffic would need its own eval set, not an assumption of transfer.
- **Distribution shift.** Real ticket mix, seasonal incidents and product changes will move the input distribution; the eval gate catches regressions on yesterday's tickets, not tomorrow's.

## Next steps with a real customer

1. **Re-run discovery against their operation** — confirm the routing targets, team taxonomy and what a false urgent actually costs them; agree the metrics contract before touching data.
2. **Get real, labelled tickets** — historical tickets with human routing outcomes, independently reviewed labels, and a held-out eval set built from their distribution, including their hardest lookalike cases.
3. **Score the Claude agent** on the fixed set, then on theirs; decide baseline-vs-LLM-vs-cascade on measured accuracy, cost per ticket and latency — with the tracing already in place to make that a factual conversation.
4. **Shadow-mode deployment** behind their real helpdesk, with the review queue staffed by their agents and disagreements reviewed weekly.
5. **Calibrate thresholds per category** from shadow data, and build the duplicate-detection mechanism against real incident patterns to chase the −1/3 target.
6. **Graduate categories to auto-route** through the gates above, with rollback criteria agreed in advance.

The through-line of the project is the forward-deployed one: start from the customer's operational pain, agree measurable targets, build the simplest thing that can be measured honestly, let evaluation — not optimism — decide what gets automated, and wrap it in the production controls that make automation safe to trust.

## Operations console, monitoring and deployment

The service ships with the layer an operations team actually lives in:

- **Operations console** (`GET /`): KPI cards (volume, auto-route rate,
  review-queue depth, outages flagged, median/p95 latency, cost per
  ticket), live ticket triage with the guard explanation for every
  decision, the human-review queue with approve/reject, the audit
  trail, and the evaluation panel with Claude marked not-yet-scored.
  Vanilla HTML/CSS/JS served by FastAPI — no CDN, no build step.
- **Prometheus metrics** (`GET /metrics/prometheus`, JSON summary at
  `/metrics`): `triage_requests_total` by category/priority/route/
  provider, human handoffs, guard triggers, provider errors, PII
  redactions, review decisions, cumulative model cost, a latency
  histogram, and queue-depth gauge. Label cardinality is bounded to
  closed sets — no ticket or trace IDs as labels.
- **Docker Compose stack**: app + Prometheus + Grafana in one command,
  with the datasource and a 12-panel operations dashboard provisioned
  from the repo (volume, auto vs human, outage flags, latency p50/p95,
  guard triggers, errors, queue depth, cost). `scripts/seed_demo.py`
  seeds clearly-labelled synthetic load so the dashboards have data.
- **Kubernetes manifests** (`k8s/`): namespace, non-root deployment
  with probes and resource limits, service, HPA, config/secret
  templates, scrape annotations plus a ServiceMonitor for Prometheus
  Operator clusters, and the Grafana dashboard as a labelled
  ConfigMap. Deployment shape only — not applied to a live cluster.

Website previews of the console and dashboard, rendered from a local
seeded run and labelled as such, are in `docs/assets/` with placement
and caption guidance in `docs/website-assets.md`.
