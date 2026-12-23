# Telecom Ticket Triage Agent

An AI agent that reads customer support tickets for an internet provider, sorts them by category, flags outages as urgent, routes them to the right team, and drafts a first reply. When it isn't sure, it hands the ticket to a person instead of guessing.

> Personal project run as a simulated forward deployed engineering (FDE) engagement. All tickets are synthetic. No real customer or company data is used.

![Outage demo](screenshots/outage-demo.png)

## The customer problem

"Dana," head of support at a mid-sized internet provider, receives about 5,000 tickets a day. Every ticket is read by hand before it is routed, so urgent outage tickets wait hours behind password resets. Customers get angry and send duplicate tickets.

**Current process:** tickets arrive by email and web form into Zendesk. Eight agents read each one, tag it as billing, technical, or account, and forward it. Routing takes about 4 hours, over a day when busy.

**Success metrics agreed with the customer:**
- Outage tickets routed in under 5 minutes
- Other tickets routed in under 15 minutes (down from 4 hours)
- At least 90% of tickets tagged correctly
- Duplicate tickets down by a third

## What I built

| Step | What it does |
|---|---|
| Classify | Sorts each ticket into outage, technical, billing, or account |
| Prioritise | Flags outages as URGENT so they jump the queue |
| Route | Sends each ticket to the right team |
| Draft | Writes a first reply for a support agent to check |
| Safety net | If confidence is under 60%, routes to human review with a general reply |

## How I worked (the FDE lifecycle)

1. **Discovery:** interviewed the customer and wrote a brief covering the problem, current process, and success metrics.
2. **Scoping:** agreed what's in (classify, flag, draft) and out (live Zendesk integration, non-English tickets).
3. **Data:** a public dataset turned out to be about online shopping, not telecom, so I generated 1,000 synthetic telecom tickets.
4. **Build and test:** trained a text classifier and tested it on new, messy tickets.
5. **Iterate:** fixed the problems testing revealed (see below).
6. **Ship:** a web demo anyone can try.

## Results and what I learned

| Version | Clean test tickets | Messy real-style tickets |
|---|---|---|
| First model | 100% | 50% (2 of 4) |
| Improved model | 100% | 100% (12 of 12) |

The first model scored perfectly on clean data but only 50% on tickets written the way real customers type, with slang like "2x" and "cant." It had memorised template wording instead of learning meaning. I fixed it by adding slang, typos, and varied wording to the training data, and switching to a model that reads pieces of words, so typos still match.

**Honest caveat:** the messy test is 12 synthetic tickets, so real-world accuracy would likely be lower. The next step would be testing on real, labelled tickets.

I also found that low-confidence tickets were routed to human review correctly but still got a category-specific reply, so I changed them to receive a general reply.

![Human review demo](screenshots/hello-demo.png)

## v2: LLM agent (Claude API, tool use)

`llm_agent.py` replaces the fixed templates with a Claude agent. Per ticket it:

1. calls `search_knowledge_base` to find the policy that applies (`agent_config/kb.json`, 11 fictional provider policies);
2. calls `submit_triage` once, with strict JSON: category, priority, confidence, reasoning, KB articles used and a draft reply grounded in those articles;
3. passes through code-level guards: outages are always urgent, and confidence below 0.6, an "unclear" ticket, a refusal or any API error goes to **Human review** with a general reply.

The v1 logistic regression stays as the baseline (`agent.py`).

```
ticket -> Claude (tool use) <-> search_knowledge_base
                 |
           submit_triage (JSON) -> guards -> route + draft reply  /  Human review
```

## Evaluation

One fixed set, `eval/eval_tickets.csv`: 113 synthetic tickets (30 outage, 28 technical, 22 billing, 20 account, 14 unclear/vague) with slang, typos, mixed issues, single-home "no internet" lookalikes and vague one-liners. The labels were written by the author with AI help against the rules in `agent_config/system_prompt.md`, and they have **not** been independently reviewed. None of the tickets are in the baseline's training data.

```bash
python eval.py          # baseline only, free
python eval.py --llm    # also the LLM agent: needs ANTHROPIC_API_KEY and costs money
```

Results are written to `results/eval_results.json` and per-ticket `results/predictions_*.csv`. Read the failures there, not only the summary.

Definitions: **accuracy** = category correct over the 99 clear tickets, counting a hand-off to a person as a miss. **Outage recall** = true outages flagged urgent. **False urgent** = non-outage tickets flagged urgent. **Unclear sent to human** = share of the 14 vague tickets routed to a person.

Baseline (logistic regression, run 2026-12-23): accuracy 82.8%, 92.9% when it auto-routes, outage recall 100% (30 of 30), 15 false urgent, 92.9% of unclear tickets sent to a person, $0 per ticket, about 1 ms.

LLM agent: not yet run (no API key was available when this was written). Run `python eval.py --llm` and commit `results/`.

## Tech stack

Python, pandas, scikit-learn (TF-IDF and logistic regression, the baseline), Streamlit, Anthropic Python SDK (tool use)

## Run it yourself

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python make_tickets.py
python train.py
streamlit run app.py
```

## Next steps

- Test on real, labelled support tickets
- Connect to the Zendesk API to route tickets automatically
- Track the success metrics live: routing time, accuracy, and duplicate tickets