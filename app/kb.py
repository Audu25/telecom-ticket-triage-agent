"""Small approved-policy knowledge base (fictional provider policies).

Draft replies must be grounded in one of these articles; the agent may not
invent policy. Search is deliberately simple keyword overlap so the offline
provider and the Claude tool return identical results.
"""
from __future__ import annotations

import re

ARTICLES = [
    {
        "id": "KB-OUTAGE-01",
        "title": "Area outage handling",
        "keywords": "outage area street neighbours offline no service network down",
        "policy": "Confirm the area fault, give the next update time, and do "
        "not ask the customer to reboot equipment during a known outage.",
        "reply": "We're aware of a fault affecting your area and engineers "
        "are working on it. We'll update you as soon as service is restored; "
        "you don't need to reboot anything in the meantime.",
    },
    {
        "id": "KB-TECH-01",
        "title": "Single-home connection fault",
        "keywords": "router wifi slow drops connection home only reboot lights",
        "policy": "Run line checks first, then guided reboot, then book an "
        "engineer if the fault persists.",
        "reply": "Sorry your connection is playing up. We're running checks "
        "on your line now and will guide you through the next steps.",
    },
    {
        "id": "KB-TECH-02",
        "title": "Wi-Fi coverage and speed",
        "keywords": "wifi speed slow room coverage signal buffering",
        "policy": "Check sync speed versus in-home Wi-Fi before promising "
        "a package change.",
        "reply": "Thanks for flagging the slow speeds. We'll check the speed "
        "reaching your home and your Wi-Fi coverage to find the cause.",
    },
    {
        "id": "KB-BILL-01",
        "title": "Billing queries and charges",
        "keywords": "bill charged payment price increase direct debit invoice refund",
        "policy": "Explain the charge line by line; never promise a refund "
        "before a billing agent reviews the account.",
        "reply": "Thanks for querying your bill. A billing specialist will "
        "review the charges with you line by line.",
    },
    {
        "id": "KB-ACCT-01",
        "title": "Account changes and access",
        "keywords": "password login account move address cancel upgrade package",
        "policy": "Verify identity before account changes; confirm changes "
        "in writing.",
        "reply": "We can help with that account change. First we'll verify "
        "your identity, then confirm everything in writing.",
    },
    {
        "id": "KB-GEN-01",
        "title": "General acknowledgement",
        "keywords": "hello help question",
        "policy": "Acknowledge, set expectations, route to a person when the "
        "issue is not clear.",
        "reply": "Thanks for getting in touch. We've received your message "
        "and a member of the team is looking into it.",
    },
]


def search_knowledge_base(query: str, limit: int = 3) -> list[dict]:
    words = set(re.findall(r"[a-z]+", query.lower()))
    scored = []
    for article in ARTICLES:
        overlap = len(words & set(article["keywords"].split()))
        if overlap:
            scored.append((overlap, article))
    scored.sort(key=lambda pair: -pair[0])
    return [a for _, a in scored[:limit]]


def article_by_id(article_id: str) -> dict | None:
    return next((a for a in ARTICLES if a["id"] == article_id), None)
