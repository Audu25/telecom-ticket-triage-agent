# Teach-Me Guide: Telecom Ticket Triage Agent

For Ufedo. Purpose: own this project in interviews without bluffing.

Rule for everything below: if you cannot explain it in plain English, you do not say it in the interview. If a number is not in this guide, you do not invent it.

---

## 1) The story in 10 lines

1. I built a simulated ticket-triage system for an ISP handling about 5,000 tickets a day with only 8 agents.
2. Manual routing took about 4 hours, so urgent outages sat in the same queue as billing questions.
3. The target was: outages routed in under 5 minutes, everything else in under 15 minutes, at least 90% correct tagging, and duplicate tickets cut by a third.
4. Every ticket gets one of five categories: `outage`, `technical`, `billing`, `account`, or `unclear`.
5. Version 1 was a cheap, fast baseline: TF-IDF plus logistic regression — classic machine learning, no LLM.
6. Version 2 is a Claude tool-use agent that can search a knowledge base of 11 fictional policies, then must submit its decision as structured JSON.
7. The safety rules live in code, not in the prompt: outages are always urgent, and low confidence, `unclear`, or any error goes to a human with a general reply.
8. I evaluated on a fixed set of 113 hard synthetic tickets — 99 clear, 14 deliberately vague.
9. The baseline scored 82.8% accuracy overall, caught all 30 outages, but only auto-routed 42.4% of tickets; the rest went to humans.
10. Claude has not been scored yet because I have no API key in this environment, the data is synthetic, and this was never run live — so I talk about design and evaluation discipline, not production impact.

Memorise line 10. It is what makes the other nine believable.

---

## 2) Architecture walkthrough: the ticket journey, step by step

Walk an interviewer through one ticket. Do not list technologies first. Follow the ticket.

**Step 1 — Ticket arrives.**
In a real ISP it would come from a helpdesk. Here, a mock Zendesk webhook sends a ticket payload to the service. "Mock" means we simulate the shape of Zendesk's incoming webhook without a real Zendesk account. That lets us test the full integration path honestly, without pretending we integrated with a live customer system.

**Step 2 — FastAPI receives it.**
FastAPI is the web service layer: it exposes HTTP endpoints, validates the incoming payload shape, and rejects malformed requests before they reach any AI code. If the payload is missing a ticket body, you want a clean validation error, not a model guessing at nothing.

**Step 3 — PII redaction runs before anything leaves the building.**
Personally identifiable information — names, emails, phone numbers, account numbers — is stripped or masked from the ticket text before it is logged or sent to any external provider. This happens early on purpose: once PII is in a log file or an API call, you cannot un-send it.

**Step 4 — A trace starts.**
Tracing assigns the ticket a trace ID and records each step with timing. Later you can answer: "What happened to ticket X, how long did each step take, and what did it cost?" Without this, debugging is guessing.

**Step 5 — The provider abstraction picks who classifies.**
The service does not hard-code "call Claude." It calls a provider interface. There are two providers:
- An **offline deterministic provider** — rule-based / baseline logic that runs with no network, no key, and gives the same output for the same input. This is what runs in tests, CI, and demos.
- A **Claude provider** — only enabled when `ANTHROPIC_API_KEY` is set in the environment. No key, no Claude calls, no surprise bills, no silent failures.

This is the single most senior design decision in the project. Say it clearly: "The system runs and is testable without the LLM. The LLM is a replaceable component, not the foundation."

**Step 6 — Classification (v1 path).**
The baseline turns ticket text into numbers with TF-IDF (which words appear, weighted by how distinctive they are), then logistic regression predicts a category and a confidence score. It costs $0 per ticket and runs in about 1 millisecond.

**Step 7 — Classification (v2 path, when Claude is enabled).**
Claude gets the ticket and two tools:
- `search_knowledge_base` — searches 11 fictional ISP policies (e.g. outage handling, billing disputes, account changes) so the decision is grounded in policy, not just vibes.
- `submit_triage` — Claude must return its decision through this tool as structured JSON: category, urgency, confidence, suggested reply. Structured output means downstream code can validate fields instead of parsing free-text prose and hoping.

**Step 8 — Guards run in code. Always. After the model, whoever the model is.**
This is non-negotiable logic, not a suggestion in a prompt:
- If category is `outage`, urgency is forced to urgent. The model does not get a vote.
- If confidence is below 60%, or category is `unclear`, or anything errored, the ticket goes to a human and the customer-facing reply is a safe general reply — not a specific promise the system is unsure about.

Why in code? Because prompts are requests; code is enforcement. A model can ignore an instruction. An `if` statement cannot be talked out of it.

**Step 9 — Decision: auto-route or human review.**
Confident, clear tickets are auto-routed to the right queue with tags applied. Everything else lands in the human-review queue, where an agent can approve or reject the suggested triage. Approve/reject is not just a UI nicety — every decision is feedback data about where the system is wrong.

**Step 10 — Audit log and metrics.**
Every decision is written to an audit log: what came in (redacted), what the provider predicted, what the guards changed, where it was routed, latency, and cost per ticket. Health and metrics endpoints expose whether the service is up and how it is behaving in aggregate.

**Step 11 — The eval harness watches for regressions.**
Offline, a fixed eval set (the 113 tickets) is run through the system and scored. In CI, a regression gate fails the build if key metrics drop below thresholds. That means a "small prompt tweak" cannot silently make outage detection worse and ship anyway.

**Step 12 — It runs anywhere the same way.**
Docker packages the service and its dependencies into a container; Docker Compose runs the service and its supporting pieces together with one command. "Works on my machine" stops being an excuse.

---

## 3) Every component: what, why, what breaks without it, interview line

### FastAPI service
- **What:** The HTTP layer. Endpoints for incoming tickets, health, metrics, and the review queue. Validates request/response shapes.
- **Why it exists:** Something has to be the front door. Validation at the boundary stops garbage reaching the model.
- **Without it:** You have a script, not a system. Nothing can integrate with it, and malformed input becomes mysterious model behaviour.
- **Interview line:** "FastAPI is the boundary — it validates payloads so the triage logic only ever sees well-formed tickets."

### Provider abstraction
- **What:** One interface, two implementations: offline deterministic provider, and Claude provider gated on `ANTHROPIC_API_KEY`.
- **Why it exists:** Testability, cost control, and vendor independence. Tests and CI must not need network access or a paid key. You also want to swap or compare providers without rewriting the service.
- **Without it:** Every test hits a paid API, CI is flaky and expensive, demos fail without a key, and you are locked to one vendor's behaviour and pricing.
- **Interview line:** "The LLM sits behind an interface. The system runs, tests, and demos fully offline; Claude is enabled only when a key is present."

### Offline deterministic provider
- **What:** The baseline logic (TF-IDF + logistic regression path / deterministic rules) that always returns the same output for the same input.
- **Why it exists:** It is the floor. It proves the pipeline works end to end, gives a cost/latency baseline to beat, and is the fallback when the LLM is unavailable.
- **Without it:** No baseline, so no way to prove the LLM adds value. And no fallback means an API outage becomes a triage outage.
- **Interview line:** "I built the cheap baseline first so any LLM claim has something honest to be measured against."

### Claude tool-use agent (v2)
- **What:** Claude with two tools: `search_knowledge_base` over 11 fictional policies, and `submit_triage` returning structured JSON.
- **Why it exists:** Messy, ambiguous, real-world wording is where TF-IDF struggles. Tool use grounds decisions in policy and forces machine-readable output.
- **Without it:** You are limited to word-pattern matching; the system cannot reason about "my neighbour's is down too" implying an area outage, or check policy before suggesting a reply.
- **Interview line:** "Claude doesn't free-text an answer — it searches policy, then submits structured JSON that my code validates."
- **Honesty note:** Claude is designed and wired, but **not yet scored**. No API key was available. Never quote a Claude accuracy number. There isn't one.

### Guards in code
- **What:** Hard rules after classification: outage → always urgent; confidence < 60% OR `unclear` OR error → human + general reply.
- **Why they exist:** The cost of errors is asymmetric. Missing an outage is far worse than over-escalating a billing ticket. Guards encode that business judgement where it cannot be overridden by a model.
- **Without them:** You are trusting a probabilistic model with safety-critical routing. One bad generation and an outage sits in a low-priority queue for hours.
- **Interview line:** "Safety rules live in code, not in the prompt. The model proposes; the guards dispose."

### Mock Zendesk webhook
- **What:** A simulated incoming webhook matching the shape a real helpdesk would send.
- **Why it exists:** To test the integration contract — payload shape, handling, errors — without a live Zendesk account or real customer data.
- **Without it:** The first time you learn your payload assumptions are wrong is in production, with a real customer's ticket.
- **Interview line:** "I mocked the Zendesk webhook so the integration path is tested end to end, and I'm explicit that it's a mock, not a live integration."

### Human-review queue (approve / reject)
- **What:** Low-confidence, unclear, and errored tickets wait here with the system's suggestion attached. A human approves or rejects.
- **Why it exists:** Automation should handle the clear cases and escalate the rest, not guess. Approve/reject decisions also create labelled feedback for improving the system.
- **Without it:** The system either auto-routes everything (dangerous) or the "human handoff" is a dead end with no workflow and no learning signal.
- **Interview line:** "Handoff isn't failure — it's a designed path with a queue, a suggestion, and an approve/reject that feeds back into evaluation."

### Audit log
- **What:** An append-only record of every triage decision: redacted input, prediction, guard actions, routing, latency, cost.
- **Why it exists:** Accountability. When someone asks "why was this ticket routed there?", you need an answer that isn't "the model said so."
- **Without it:** No debugging, no compliance story, no way to reconstruct incidents, no data to improve from.
- **Interview line:** "Every decision is auditable — input, prediction, guard overrides, and outcome."

### PII redaction
- **What:** Masking names, emails, phone numbers, account numbers before logging or external API calls.
- **Why it exists:** Ticket text is full of personal data. Sending it raw to a third-party API or writing it to logs creates privacy and compliance risk.
- **Without it:** You leak customer data into logs and vendor systems by default. In a real ISP, that is a regulatory incident, not a bug.
- **Interview line:** "Redaction runs before logging and before any external call — PII never leaves the boundary raw."
- **Honesty note:** Redaction here is pattern-based and imperfect. Say so if asked. Perfect PII detection is a research problem; layered defence is the real answer.

### Tracing + cost/latency per ticket
- **What:** A trace ID per ticket, step timings, and the cost of processing that ticket recorded alongside the decision.
- **Why it exists:** You cannot manage what you cannot see. Per-ticket cost is how you know whether the LLM path is worth it versus the $0 baseline. Latency per step is how you find bottlenecks.
- **Without it:** "The system feels slow / expensive" with no evidence, and no way to attribute cost to a feature or a customer segment.
- **Interview line:** "Every ticket carries its own trace, latency, and cost, so the LLM-versus-baseline decision is made with numbers."

### Health and metrics endpoints
- **What:** A health endpoint (is the service up and able to work?) and metrics (volumes, routing rates, handoff rates, latencies).
- **Why they exist:** Operations. Load balancers, orchestrators, and on-call engineers need machine-readable signals, not log-diving.
- **Without them:** You find out the service is down when customers complain. You cannot alert on "handoff rate suddenly doubled," which is often the first sign a model or data change broke something.
- **Interview line:** "Health for liveness, metrics for behaviour — including handoff rate, which is my early-warning signal."

### Eval harness + CI regression gate
- **What:** A repeatable script that runs the fixed 113-ticket set through the system and scores it; a CI check that fails if key metrics regress.
- **Why it exists:** AI systems degrade silently. A prompt change, a model version change, or a refactor can quietly wreck outage recall. The gate makes that a red build instead of a production incident.
- **Without it:** Every change is a leap of faith, and "it seemed fine in my test" is your quality process.
- **Interview line:** "The eval set is fixed and the CI gate fails the build on regression — especially outage recall."

### Docker / Docker Compose
- **What:** Container packaging for the service; Compose to run the stack together locally.
- **Why it exists:** Reproducibility. Same environment in dev, CI, and deployment. One command to run the whole thing.
- **Without it:** Dependency drift, "works on my machine," and painful onboarding for anyone else.
- **Interview line:** "It containerises cleanly and runs as a stack with one Compose command."

### Tests for the guards
- **What:** Automated tests that specifically prove: outage is forced urgent, low confidence goes to a human, `unclear` goes to a human, errors go to a human with a general reply.
- **Why they exist:** The guards are the safety case. If a refactor breaks them, you must know immediately, not after an outage is misrouted.
- **Without them:** Your most important logic is protected by hope.
- **Interview line:** "The guard behaviour is unit-tested directly — those tests are the safety case in executable form."

---

## 4) The eval numbers decoded

The eval set: **113 hard synthetic tickets. 99 clear, 14 deliberately vague.** "Hard" matters: this is not an easy set padded with obvious cases. "Synthetic" matters too: I wrote/generated these tickets and labels; labels were **not independently reviewed**. Say both things before anyone asks.

### The headline numbers (v1 baseline)

| Metric | Value | Plain meaning |
|---|---|---|
| Overall accuracy | 82.8% | Correct category out of all 113, counting handoffs as misses |
| Accuracy when it auto-routes | 92.9% | When it decides on its own, it's right 92.9% of the time |
| Auto-routed share (coverage) | 42.4% | It only decides alone on 42.4% of tickets; the rest go to humans |
| Outage recall | 100% (30/30) | Every outage ticket was caught as an outage |
| False urgents | 15 | 15 tickets flagged urgent that weren't true outages |
| Vague → human | 92.9% | Of the 14 vague tickets, ~13 were correctly handed to a human |
| Cost | $0 per ticket | No API calls |
| Latency | ~1ms | Effectively instant |

### Each metric, defined

**Accuracy** = correct predictions ÷ total tickets.
82.8% of 113 ≈ 94 correct. The other ~19 were wrong or handed off (see below).

**Coverage (auto-route rate)** = tickets auto-routed ÷ total tickets.
42.4% of 113 ≈ 48 tickets handled with no human. The other ~65 went to the review queue.

**Precision-when-acting (accuracy when auto-routed)** = correct auto-routes ÷ total auto-routes.
92.9% means: of the ~48 it handled alone, roughly 44–45 were right. When it acts, you can mostly trust it.

**Outage recall** = outages caught ÷ total true outages = 30/30 = 100%.
Recall answers: "Of all the real outages, how many did we catch?" Missing one is the expensive error, so this is the metric you protect first.

**False urgents** = tickets marked urgent that were not true outages = 15.
This is the price of 100% recall (see tradeoff below). Each false urgent consumes scarce agent attention — with only 8 agents, that price is real.

**Vague → human rate** = vague tickets handed to a human ÷ total vague tickets = 92.9% (13 of 14).
This measures whether the system knows what it doesn't know. A vague ticket auto-routed confidently is worse than a vague ticket escalated.

**Cost and latency** = $0 and ~1ms for v1. These are not footnotes. At 5,000 tickets/day, per-ticket cost and latency decide whether a design is viable at all.

### Why accuracy counts handoff as a miss

This is the question that separates people who understand evaluation from people who quote it.

If handoffs didn't count against accuracy, you could game the metric: hand off everything hard, auto-route only the obvious tickets, and claim 99% accuracy while automating almost nothing. Counting handoff as a miss forces honesty: the 82.8% reflects the whole job — all 113 tickets — not just the easy subset the system chose to attempt.

Then you report coverage (42.4%) and accuracy-when-acting (92.9%) alongside it, so the full picture is visible: "Overall it fully resolves 82.8% correctly counting handoffs as misses; it acts alone on 42.4%, and when it acts it's right 92.9% of the time."

Three numbers, no hiding. That is the senior way to report.

### Coverage vs precision: the core tradeoff

- **Raise the confidence threshold** (e.g. require 80% to auto-route): precision-when-acting goes up, coverage goes down. Safer, but humans do more work. With 8 agents and 5,000 tickets/day, too little coverage means the 4-hour queue comes back.
- **Lower the threshold** (e.g. 40%): coverage goes up, precision goes down. More automation, more misroutes, more rework, more customer harm.

There is no "correct" threshold in the abstract. It depends on the cost of a misroute versus the cost of human time, per category. A billing misroute is annoying; an outage misroute is an SLA breach. That is why the guards treat outages specially instead of using one threshold for everything.

Current setting: 60% confidence floor. Interview line: "60% is a starting point I'd tune per category with real outcome data, not a magic number."

### Why 100% outage recall with 15 false urgents is a tradeoff, not a pure win

Catching all 30 outages sounds perfect. It isn't free. To catch every outage, the system also flagged 15 non-outages as urgent. With 8 agents, 15 false alarms in a 113-ticket sample is a heavy tax: agents learn to distrust the urgent flag, real outages compete with noise, and the "urgent" queue stops meaning urgent. Alert fatigue is a real failure mode in operations.

The honest framing: "I biased toward recall because a missed outage costs more than a false alarm — but 15 false urgents shows the bias is too strong, and tightening that without losing recall is exactly the tuning work the Claude version and better features are meant to do."

That sentence shows judgement. "100% recall!" alone shows marketing.

### What the numbers do NOT say

- They say nothing about Claude. Claude is **not yet scored**. No key, no numbers. If an interviewer pushes: "I'd rather tell you it's unscored than invent a figure. The harness is ready; scoring it is the first thing I'd do with a key."
- They say nothing about live performance. Synthetic tickets are cleaner and more predictable than real customers, even "hard" synthetic ones.
- The labels are mine and not independently reviewed, so some "errors" may be label disagreements, not model errors. A second labeller and adjudication would be needed for a trustworthy gold set.

---

## 5) Failure modes and fixes

### Failure 1: One-home problem vs area outage (the known v1 weakness)
A ticket saying "my internet is down" might be one household's router (technical) or a street-wide outage. TF-IDF sees the word "down" and guesses. It cannot use context like "my neighbours are down too" reliably, and it has no access to network telemetry.
- **Fixes:** The Claude agent can reason over wording and search policy; better still, join ticket data with network status (is there a known incident in that postcode?) before classifying. Also: cluster incoming tickets — 40 "down" tickets from one area in 10 minutes *is* an outage signal no single-ticket classifier can see.
- **Interview line:** "Single-ticket classification has a ceiling; area-outage detection really wants ticket clustering plus network telemetry."

### Failure 2: Clean data lies (100% clean / 50% messy)
The first model scored 100% on clean, well-written tickets and 50% on messy ones — typos, slang, ALL CAPS, fragments, mixed languages, copy-pasted error codes. Real customers write messy.
- **Fixes:** Build the eval set messy on purpose (hence "113 hard tickets"). Normalise text (case, punctuation) without destroying meaning. Use character n-grams in TF-IDF so typos still partially match. And this is precisely where an LLM should help — if scored honestly.
- **Interview line:** "My first model was 100% on clean text and 50% on messy text. That gap taught me to build the eval set adversarially."

### Failure 3: Confidently wrong
A model can be 90% confident and wrong, especially on out-of-distribution tickets (a new product, a new fault type).
- **Fixes:** Guards catch low confidence, not high-confidence errors. Mitigations: per-category thresholds, spot-check sampling of auto-routed tickets by humans, monitoring handoff rate and override rate for drift, and the CI regression gate for known cases.
- **Interview line:** "Confidence thresholds handle known uncertainty; sampling and drift monitoring handle the confident errors."

### Failure 4: False-urgent flood / alert fatigue
15 false urgents in 113 tickets. If agents stop trusting "urgent," recall on paper means nothing in practice.
- **Fixes:** Tune the outage decision boundary, add the clustering/telemetry signals above, measure false-urgent rate as a first-class metric with its own budget, and review false urgents weekly to find patterns.
- **Interview line:** "I track false urgents as a budget, not a footnote, because agent trust is part of the system."

### Failure 5: Vague tickets auto-routed
"Internet problem please help" contains almost no signal. Guessing a category wastes more time than asking.
- **Fixes:** The `unclear` category plus the 60% floor sends these to humans (92.9% of vague tickets correctly escalated). The general reply asks for clarifying detail instead of promising a fix.
- **Interview line:** "`unclear` is a feature, not a failure — it's the system saying the ticket doesn't contain enough information to route."

### Failure 6: Provider failure (API down, key missing, timeout, malformed output)
External APIs fail. Models occasionally return output that doesn't match the schema.
- **Fixes:** Claude only runs when `ANTHROPIC_API_KEY` is set; structured `submit_triage` output is validated; any error triggers the guard path — human + general reply. The offline provider keeps the pipeline alive. Fail safe, never fail silent, never fail confident.
- **Interview line:** "Every failure path ends at a human with a safe reply. There is no path where an error becomes a confident auto-route."

### Failure 7: PII leakage
Ticket text contains account numbers and phone numbers. Logs and third-party APIs are leak surfaces.
- **Fixes:** Redact before logging and before external calls. Keep raw text access minimal and audited. Acknowledge pattern-based redaction is imperfect; in production you'd layer it (patterns + NER + access controls + retention limits).
- **Interview line:** "Redaction is defence in depth, and I'd be honest that regex alone isn't perfect."

### Failure 8: Duplicate tickets
The target includes cutting duplicates by a third — many customers report the same outage separately.
- **Fixes:** Similarity matching on incoming tickets (same area, same symptom, close in time), linking duplicates to a parent incident ticket, and replying with incident status instead of opening 40 separate investigations. Note honestly: this is a target and a design direction; do not claim a measured duplicate-reduction result you don't have.
- **Interview line:** "Deduplication is where clustering pays twice: fewer tickets for agents, and a stronger outage signal."

### Failure 9: Silent regression after a change
Prompt tweak, model update, refactor — performance drops and nobody notices until customers do.
- **Fixes:** Fixed eval set, CI regression gate, audit log, handoff-rate monitoring.
- **Interview line:** "If it can regress silently, it eventually will. The gate exists so it regresses loudly in CI instead."

---

## 6) Tradeoffs table

| Decision | Option A | Option B | What I chose and why |
|---|---|---|---|
| Model type | TF-IDF + logistic regression: $0, ~1ms, predictable, weak on messy/contextual text | Claude agent: reasons over wording, uses policy, costs money, slower, unscored here | Both, layered. Baseline first as the floor and fallback; Claude behind the provider interface to be scored against it |
| Where safety lives | In the prompt ("please always mark outages urgent") | In code guards after the model | Code. Prompts are requests; code is enforcement |
| Confidence threshold | Low: high coverage, more misroutes | High: high precision, humans drown | 60% floor as a starting point; tune per category with outcome data |
| Outage bias | Balanced: fewer false urgents, risk missing an outage | Recall-biased: catch all outages, 15 false urgents | Recall-biased, because a missed outage costs more — while tracking false urgents as a budget |
| Accuracy reporting | Only accuracy-when-acting (92.9%, flattering) | Overall accuracy counting handoff as miss (82.8%) plus coverage | The honest trio: 82.8% overall, 42.4% coverage, 92.9% when acting |
| Provider coupling | Call Claude directly everywhere | Provider abstraction, offline default, Claude gated on API key | Abstraction. Testable, demoable, no surprise cost, vendor-swappable |
| Output format | Free-text reply parsed by regex | Structured JSON via `submit_triage`, validated | Structured. Machines should talk to machines in schemas |
| Human involvement | Fully automatic | Human-review queue for low-confidence/unclear/error | Human in the loop by design; approve/reject becomes training/eval signal |
| Data | Wait for real customer data | Synthetic data now, labelled honestly | Synthetic, with limits stated. Never claim live results |
| Integration | Real Zendesk account | Mock webhook with the real payload shape | Mock, stated plainly. Tests the contract without pretending |

---

## 7) Rollout: shadow → assisted → auto

Never go straight to auto-routing customer tickets. Three stages, each earning the next.

**Stage 1 — Shadow mode.**
The system classifies every real ticket but changes nothing. Agents work as before. You compare system suggestions against what humans actually did. Goal: measure real-world accuracy, coverage, false-urgent rate, and latency on live distribution — the numbers synthetic data cannot give you. Exit criteria example: outage recall at or above target over a meaningful volume, false-urgent rate within budget, no PII incidents.

**Stage 2 — Assisted mode.**
Suggestions appear in the agent's workflow: category, urgency, draft reply. The human approves, edits, or rejects — the approve/reject queue, now on real tickets. Goal: measure acceptance rate and time saved, build trust, and collect labelled corrections. Exit criteria example: high acceptance on clear categories, agents reporting time saved, override patterns understood.

**Stage 3 — Auto mode (graduated).**
Only the categories and confidence bands that proved themselves get auto-routed — start with the safest (e.g. clear billing/account), keep outages and anything ambiguous human-reviewed longest, or forever. Keep sampling auto-routed tickets for human spot-checks permanently. Any metric breach (recall drop, handoff spike, false-urgent flood) rolls back a stage automatically.

Interview line: "Automation is earned per category with evidence, and rollback is designed in, not improvised."

Note honestly: this rollout is the plan. The project itself is simulated and was never run live. Present it as "how I would roll it out," not "how I rolled it out."

---

## 8) Words to use / words to avoid with recruiters

### Use these (accurate, senior-sounding because they're precise)
- "Simulated ISP environment" / "synthetic data"
- "Baseline" (for TF-IDF + logistic regression)
- "Provider abstraction" / "offline deterministic provider"
- "Guards in code" / "fail safe to a human"
- "Structured output" / "tool use"
- "Eval harness" / "fixed eval set" / "regression gate in CI"
- "Coverage" and "precision-when-acting" alongside accuracy
- "Outage recall" and "false-urgent rate" as a pair
- "Human in the loop" / "approve/reject queue"
- "Audit log," "PII redaction," "per-ticket cost and latency"
- "Mock webhook" (say mock; it builds trust)
- "Not yet scored" (for Claude)
- "Shadow → assisted → auto rollout"

### Avoid these (overclaims that will collapse under one follow-up question)
- "Production system" / "deployed at an ISP" — it was never live.
- "Real customer tickets" — synthetic, always.
- "Claude achieved X%" — unscored. Any number is invented.
- "100% outage detection" without the 15 false urgents in the same breath.
- "90%+ accuracy" quoting only the 92.9% when-acting figure without 82.8% and 42.4% coverage.
- "Integrated with Zendesk" — it's a mock webhook.
- "Reduced routing time from 4 hours to 5 minutes" as an achieved result — those are targets in a simulated scenario, not measured outcomes.
- "Fine-tuned" — no fine-tuning happened. TF-IDF + logistic regression and a tool-use agent are not fine-tuning.
- "The AI decides" — the model proposes; guards and humans dispose.
- "Solved duplicates" — cutting duplicates by a third is a target/design direction, not a measured result.

Recruiter one-liner that is safe: "I built a simulated ISP ticket-triage system — classic ML baseline plus a Claude tool-use agent behind a provider abstraction, with code-level safety guards, a human-review queue, and a fixed eval set with a CI regression gate. The baseline caught all 30 outages in eval at 82.8% overall accuracy; Claude is wired but not yet scored, and I'm explicit that the data is synthetic."

---

## 9) Self-test Q&A: 15 questions with model answers

Answer each aloud in under 60 seconds before reading the model answer.

**Q1. Walk me through what happens when a ticket arrives.**
A: Mock Zendesk webhook hits the FastAPI service, payload is validated, PII is redacted, a trace starts, the provider classifies it — offline baseline by default, Claude only if an API key is set — then code guards run: outage forced urgent, low confidence/unclear/error to a human with a general reply. Confident tickets auto-route; the rest go to the approve/reject review queue. Everything is audit-logged with latency and cost.

**Q2. Why build a TF-IDF baseline when you have Claude?**
A: Three reasons. It's the floor any LLM claim must beat. It's $0 and ~1ms, so it sets the cost/latency bar. And it's the offline fallback that keeps the pipeline testable and alive without a key or network.

**Q3. What does TF-IDF + logistic regression actually do?**
A: TF-IDF turns text into weighted word features — words that are frequent in this ticket but rare across tickets count more. Logistic regression learns weights from labelled examples and outputs a probability per category. The highest probability is the prediction; its value is the confidence the guards use.

**Q4. Why are the guards in code instead of the prompt?**
A: A prompt is a request a probabilistic model can ignore. Code is deterministic enforcement. Outage-always-urgent and low-confidence-to-human are business safety rules; they must hold regardless of what any model outputs, including on error paths.

**Q5. Your accuracy is 82.8% but also 92.9%. Which is it?**
A: Both, measuring different things. 82.8% is overall, counting handoffs as misses, so I can't game it by only attempting easy tickets. 92.9% is accuracy on the 42.4% it auto-routes. I report all three numbers together: overall accuracy, coverage, accuracy-when-acting.

**Q6. Is 100% outage recall a win?**
A: Half of one. It caught 30/30 outages, but produced 15 false urgents. With 8 agents, false alarms burn trust and attention. I biased toward recall because missing an outage is costlier, but the false-urgent rate is a budget I have to bring down without losing recall.

**Q7. Why does the system hand off so much — only 42.4% auto-routed?**
A: Because the eval set is deliberately hard and the 60% confidence floor plus `unclear` category route uncertainty to humans. I'd rather hand off than misroute. Raising coverage safely is the tuning work: better features, the Claude path scored properly, per-category thresholds.

**Q8. How does the Claude agent work?**
A: Tool use. It can call `search_knowledge_base` over 11 fictional policies to ground its decision, and must call `submit_triage` with structured JSON — category, urgency, confidence, suggested reply. My code validates that JSON and applies the same guards. It only runs when `ANTHROPIC_API_KEY` is set, and it has not been scored yet, so I won't quote performance for it.

**Q9. Why structured JSON instead of a text answer?**
A: Downstream code needs fields it can validate, not prose it has to parse and hope. Schema validation turns malformed model output into a caught error that routes to a human, instead of a silent misroute.

**Q10. What happens when things fail?**
A: Every failure ends at a human with a general reply: low confidence, `unclear`, provider error, malformed output, missing API key. There is no path where an error becomes a confident auto-route. The offline provider also keeps basic triage running if the external API is down.

**Q11. How do you stop a change from making it worse?**
A: Fixed 113-ticket eval set, an eval harness that scores it repeatably, and a CI regression gate that fails the build if key metrics — especially outage recall — drop. Plus audit logs and handoff-rate monitoring at runtime.

**Q12. What are the limits of your evaluation?**
A: Synthetic tickets, labels written by me and not independently reviewed, small set (113), and Claude unscored. So the numbers prove the pipeline and the evaluation discipline, not live performance. Next steps would be independent labelling, a larger set, and shadow mode on real tickets.

**Q13. Where does PII fit?**
A: Redaction runs before logging and before any external API call, masking things like emails, phone and account numbers. It's pattern-based, so imperfect — in production I'd layer it with NER, access controls, audit, and retention limits.

**Q14. How would you roll this out at a real ISP?**
A: Shadow first — classify live tickets, change nothing, compare against human decisions. Then assisted — suggestions with approve/reject in the agent workflow. Then graduated auto-routing per category, safest first, with permanent spot-check sampling and automatic rollback if recall or false-urgent budgets breach.

**Q15. What's the hardest problem here that you haven't solved?**
A: Distinguishing a one-home fault from an area outage from a single ticket's text. The real fix isn't a better classifier alone — it's ticket clustering over time and area plus network telemetry. Also scoring the Claude path properly once a key is available, and bringing false urgents down without losing outage recall.

---

## 10) 7-day study / practice plan (30–45 min/day)

**Day 1 — The story.**
Read sections 1 and 8. Practise the 10-line story and the recruiter one-liner aloud, timed, three times each. Record yourself once. Cut any word you stumble over — stumbling means you don't own it yet.

**Day 2 — Run the service.**
Start the stack (Docker Compose), send tickets through the mock webhook: one clear outage, one billing, one vague, one with PII in it. Watch where each lands — auto-route or review queue — and read the audit log and trace for each. Check the health and metrics endpoints. Goal: you can demo it without notes.

**Day 3 — Break the guards.**
Deliberately attack your own safety rules. Send a low-confidence ticket and confirm it goes to a human. Send an `unclear` ticket. Simulate an error. Confirm an outage can never come out non-urgent. Run the guard tests and read them. Then explain aloud, in one minute, why guards live in code.

**Day 4 — Own the numbers.**
Recompute every metric in section 4 by hand from 113 / 99 / 14 / 30 / 15 until the arithmetic is boring. Practise the three-number report (82.8 / 42.4 / 92.9) and the "100% recall, 15 false urgents" framing aloud. Run the eval harness and watch the CI gate logic.

**Day 5 — Failure modes.**
Read section 5. For each failure, say the fix aloud without looking. Spend extra time on one-home vs area outage and clean-vs-messy (100%/50%) — those are your best "what did you learn" stories.

**Day 6 — Self-test under pressure.**
Do all 15 Q&A aloud, timed at 60 seconds each, no reading answers first. Mark every question where you bluffed, rambled, or invented a number. Re-study only those sections. Repeat the weak ones.

**Day 7 — Mock interview.**
Full run: 2-minute project pitch, architecture walkthrough following one ticket, numbers decoded, one tradeoff, rollout plan, honest limits. Record it. Listen once, note the three weakest moments, fix only those. Finish by saying the honest-limits paragraph (section 11) aloud until it sounds calm, not apologetic.

Daily rule: explaining aloud beats re-reading. If you can't say it, you don't know it.

---

## 11) Honest limits and how to say them seniorly

The limits, plainly:
- Synthetic customer, synthetic tickets, fictional policies. Never run live.
- Eval labels are mine, not independently reviewed.
- 113 tickets is a small eval set; treat percentages as directional, not precise.
- Claude path is built and wired but **not scored** — no API key was available. No Claude performance numbers exist.
- Zendesk is a mock webhook, not a live integration.
- PII redaction is pattern-based and imperfect.
- Duplicate reduction (target: cut by a third) and the routing-time targets (<5 min outage, <15 min other, ≥90% tagging) are goals in the simulated scenario, not measured achievements.
- Coverage is low: 42.4% auto-routed means most tickets still need a human.
- 15 false urgents is a real cost, not a rounding error.

How to say it seniorly — calm, specific, with a next step attached:

> "This is a simulated system on synthetic data, built to prove the architecture and the evaluation discipline end to end. The baseline numbers are real measurements on a fixed, deliberately hard eval set; the Claude path is implemented but unscored because I didn't have a key, and I'd rather say that than estimate. The labels weren't independently reviewed, so the next step before trusting any of this on live traffic would be independent labelling, a larger eval set, and shadow mode against real tickets. What I'm confident about is the design: provider abstraction, guards in code, human handoff as a first-class path, auditability, and a CI gate so it can't regress silently."

Why this works: seniors are not people whose projects have no limits. Seniors are people who know exactly where the limits are, say so before being asked, and have a plan for each one. Bluffing gets you caught in the second follow-up question. Precision gets you trusted with bigger systems.

Final coach note: your edge is not "I used Claude." Everyone says that. Your edge is: "I built the baseline first, I measured honestly including handoffs as misses, my safety rules are in code and tested, and I know what I haven't proven yet." Lead with that.
