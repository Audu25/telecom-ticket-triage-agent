"""Typed contracts for the triage service.

The model/provider proposes a decision; deterministic guards in guards.py
have the final say on priority and human handoff.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Category(str, Enum):
    OUTAGE = "outage"
    TECHNICAL = "technical"
    BILLING = "billing"
    ACCOUNT = "account"
    UNCLEAR = "unclear"


class Priority(str, Enum):
    URGENT = "urgent"
    NORMAL = "normal"
    LOW = "low"


TEAM_BY_CATEGORY = {
    Category.OUTAGE: "Network Operations",
    Category.TECHNICAL: "Technical Support",
    Category.BILLING: "Billing",
    Category.ACCOUNT: "Account Services",
    Category.UNCLEAR: "Human review",
}

GENERAL_REPLY = (
    "Thanks for getting in touch. We've received your message and a member "
    "of the team is looking into it. We'll update you as soon as we can."
)


class TicketIn(BaseModel):
    ticket_id: Optional[str] = None
    text: str = Field(min_length=1, max_length=8000)
    channel: str = "api"
    customer_ref: Optional[str] = None  # opaque ref only; never raw PII


class ProviderDecision(BaseModel):
    """What a provider (baseline rules or Claude) proposes, pre-guards."""

    category: Category
    priority: Priority = Priority.NORMAL
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str = ""
    kb_articles: list[str] = []
    draft_reply: str = ""
    provider: str = "deterministic"
    model: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Optional[float] = 0.0


class TriageResult(BaseModel):
    trace_id: str
    ticket_id: str
    category: Category
    priority: Priority
    confidence: float
    route: str
    human_review: bool
    draft_reply: str
    reasoning: str
    kb_articles: list[str]
    provider: str
    model: Optional[str] = None
    latency_ms: float
    cost_usd: Optional[float]
    input_tokens: int = 0
    output_tokens: int = 0
    pii_redacted: bool = False
    guard_actions: list[str] = []
    review_id: Optional[str] = None
    spans: list[dict] = []


class ZendeskWebhookIn(BaseModel):
    """Shape of a (mock) Zendesk trigger webhook payload."""

    ticket: dict


class ReviewAction(BaseModel):
    reviewer: str = "agent"
    note: Optional[str] = None
    corrected_category: Optional[Category] = None
