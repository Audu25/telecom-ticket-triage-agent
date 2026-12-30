"""Deterministic safety guards.

Core senior-design rule of this project: the model proposes, code disposes.
No provider output can talk its way past these rules.
"""
from __future__ import annotations

import os

from .models import GENERAL_REPLY, TEAM_BY_CATEGORY, Category, Priority, ProviderDecision

CONFIDENCE_FLOOR = float(os.environ.get("TRIAGE_CONFIDENCE_FLOOR", "0.60"))


def apply_guards(decision: ProviderDecision) -> tuple[dict, list[str]]:
    """Return (final_fields, guard_actions_taken)."""
    actions: list[str] = []
    category = decision.category
    priority = decision.priority
    human_review = False
    draft = decision.draft_reply or GENERAL_REPLY

    # Guard 1: an outage is always urgent, whatever the model said.
    if category is Category.OUTAGE and priority is not Priority.URGENT:
        priority = Priority.URGENT
        actions.append("outage_forced_urgent")

    # Guard 2: unclear tickets always go to a person.
    if category is Category.UNCLEAR:
        human_review = True
        actions.append("unclear_to_human")

    # Guard 3: below the confidence floor, a person decides.
    if decision.confidence < CONFIDENCE_FLOOR:
        human_review = True
        actions.append(
            f"low_confidence_to_human({decision.confidence:.2f}<{CONFIDENCE_FLOOR:.2f})"
        )

    # Guard 4: a handed-off ticket gets a general reply, never a
    # category-specific promise the human has not approved.
    if human_review and draft != GENERAL_REPLY:
        draft = GENERAL_REPLY
        actions.append("general_reply_on_handoff")

    route = "Human review" if human_review else TEAM_BY_CATEGORY[category]
    final = {
        "category": category,
        "priority": priority,
        "confidence": decision.confidence,
        "route": route,
        "human_review": human_review,
        "draft_reply": draft,
    }
    return final, actions


def human_fallback(reason: str) -> ProviderDecision:
    """Decision used when a provider errors/refuses: safe handoff."""
    return ProviderDecision(
        category=Category.UNCLEAR,
        priority=Priority.NORMAL,
        confidence=0.0,
        reasoning=f"Provider fallback: {reason}",
        draft_reply=GENERAL_REPLY,
        provider="fallback",
    )
