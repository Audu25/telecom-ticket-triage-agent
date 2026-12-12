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

## Tech stack

Python, pandas, scikit-learn (TF-IDF and logistic regression), Streamlit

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
- Use a large language model to write more personal draft replies
- Track the success metrics live: routing time, accuracy, and duplicate tickets