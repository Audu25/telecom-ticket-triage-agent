"""Provider abstraction: one interface, two implementations.

- DeterministicProvider: offline keyword-scoring baseline. No API key, no
  network, $0/ticket. This is what runs in CI and in the eval gate.
- ClaudeProvider: Anthropic Messages API with tool use
  (search_knowledge_base -> submit_triage). Activates only when
  ANTHROPIC_API_KEY is set in the environment. Keys are never hardcoded,
  logged, or accepted from request bodies.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

from .kb import article_by_id, search_knowledge_base
from .models import Category, Priority, ProviderDecision


class ProviderUnavailable(RuntimeError):
    pass


# --------------------------------------------------------------------------
# Offline deterministic baseline
# --------------------------------------------------------------------------

_SIGNALS: dict[Category, list[tuple[str, float]]] = {
    Category.OUTAGE: [
        ("whole street", 3), ("whole area", 3), ("entire", 2), ("neighbours", 2),
        ("neighbors", 2), ("neighbour", 1.5), ("everyone", 2), ("estate", 2),
        ("village", 2), ("town", 1.5), ("building", 1.5), ("block", 1.5),
        ("no internet", 1), ("no wifi", 1), ("offline", 1), ("outage", 3),
        ("network down", 2.5), ("service down", 2.5), ("area", 1.5),
        ("postcode", 1.5), ("cul de sac", 2), ("road", 1),
    ],
    Category.TECHNICAL: [
        ("router", 2), ("wifi", 1.5), ("slow", 1.5), ("drops", 1.5),
        ("dropping", 1.5), ("buffering", 1.5), ("reboot", 1.5),
        ("only my", 2), ("my house", 1.5), ("just me", 2), ("vpn", 1.5),
        ("ipv6", 1.5), ("speed", 1), ("connection", 1), ("signal", 1),
        ("ethernet", 1.5), ("login to router", 2),
    ],
    Category.BILLING: [
        ("bill", 2.5), ("charged", 2.5), ("charge", 2), ("payment", 2),
        ("direct debit", 2.5), ("invoice", 2.5), ("refund", 2.5),
        ("price", 1.5), ("£", 2), ("overcharged", 3),
    ],
    Category.ACCOUNT: [
        ("password", 2.5), ("login", 2), ("account", 2), ("cancel", 2.5),
        ("move house", 2.5), ("moving", 2), ("upgrade", 2), ("downgrade", 2),
        ("change my", 1.5), ("address", 1.5), ("contract", 1.5),
    ],
}

_KB_BY_CATEGORY = {
    Category.OUTAGE: "KB-OUTAGE-01",
    Category.TECHNICAL: "KB-TECH-01",
    Category.BILLING: "KB-BILL-01",
    Category.ACCOUNT: "KB-ACCT-01",
    Category.UNCLEAR: "KB-GEN-01",
}


class DeterministicProvider:
    name = "deterministic"

    def decide(self, redacted_text: str) -> ProviderDecision:
        text = " " + redacted_text.lower() + " "
        scores: dict[Category, float] = {}
        hits: dict[Category, list[str]] = {}
        for category, signals in _SIGNALS.items():
            total, found = 0.0, []
            for phrase, weight in signals:
                if phrase in text:
                    total += weight
                    found.append(phrase)
            scores[category] = total
            hits[category] = found

        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        best_cat, best = ranked[0]
        second = ranked[1][1]
        word_count = len(re.findall(r"[a-z]+", text))

        # Vague one-liners and no-signal tickets are unclear, not guessed.
        if best == 0 or word_count <= 2:
            return ProviderDecision(
                category=Category.UNCLEAR,
                confidence=0.30,
                reasoning="No clear category signal in ticket text.",
                kb_articles=["KB-GEN-01"],
                draft_reply=article_by_id("KB-GEN-01")["reply"],
                provider=self.name,
            )

        # Confidence from strength + margin over the runner-up, capped so
        # the baseline never claims LLM-level certainty.
        margin = best - second
        confidence = min(0.95, 0.45 + 0.09 * best + 0.06 * margin)
        if second > 0 and margin < 1.0:
            confidence = min(confidence, 0.58)  # mixed issue -> human

        kb_id = _KB_BY_CATEGORY[best_cat]
        return ProviderDecision(
            category=best_cat,
            priority=Priority.URGENT if best_cat is Category.OUTAGE else Priority.NORMAL,
            confidence=round(confidence, 3),
            reasoning=f"Signals for {best_cat.value}: {', '.join(hits[best_cat])}.",
            kb_articles=[kb_id],
            draft_reply=article_by_id(kb_id)["reply"],
            provider=self.name,
            cost_usd=0.0,
        )


# --------------------------------------------------------------------------
# Claude provider (tool use), key from environment only
# --------------------------------------------------------------------------

_SYSTEM = (
    "You triage support tickets for an internet provider. First call "
    "search_knowledge_base, then call submit_triage exactly once with "
    "category (outage/technical/billing/account/unclear), priority, "
    "confidence 0-1, reasoning, kb_articles used, and a draft reply "
    "grounded only in the articles returned. A single home with no "
    "internet is technical, not an outage; an outage affects an area or "
    "many customers. If the ticket is vague, use unclear with low "
    "confidence. Never invent policy."
)

_TOOLS = [
    {
        "name": "search_knowledge_base",
        "description": "Search approved provider policies.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "submit_triage",
        "description": "Submit the final structured triage decision.",
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {"type": "string",
                             "enum": ["outage", "technical", "billing",
                                      "account", "unclear"]},
                "priority": {"type": "string",
                             "enum": ["urgent", "normal", "low"]},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "reasoning": {"type": "string"},
                "kb_articles": {"type": "array", "items": {"type": "string"}},
                "draft_reply": {"type": "string"},
            },
            "required": ["category", "priority", "confidence", "reasoning",
                         "kb_articles", "draft_reply"],
        },
    },
]


class ClaudeProvider:
    name = "claude"

    def __init__(self) -> None:
        self.api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        self.model = os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-5")
        # Set from Anthropic's pricing page at deploy time; 0 = not priced.
        self.in_rate = float(os.environ.get("CLAUDE_INPUT_USD_PER_MTOK", "0"))
        self.out_rate = float(os.environ.get("CLAUDE_OUTPUT_USD_PER_MTOK", "0"))

    def _call(self, messages: list[dict]) -> dict:
        body = json.dumps({
            "model": self.model,
            "max_tokens": 1024,
            "system": _SYSTEM,
            "tools": _TOOLS,
            "messages": messages,
        }).encode()
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=body,
            headers={
                "content-type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
        )
        with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310
            return json.loads(resp.read())

    def decide(self, redacted_text: str) -> ProviderDecision:
        if not self.api_key:
            raise ProviderUnavailable(
                "ANTHROPIC_API_KEY is not set; Claude provider unavailable."
            )
        messages: list[dict] = [{"role": "user", "content": redacted_text}]
        in_tok = out_tok = 0
        for _ in range(4):  # bounded tool loop: search, then submit
            resp = self._call(messages)
            usage = resp.get("usage", {})
            in_tok += usage.get("input_tokens", 0)
            out_tok += usage.get("output_tokens", 0)
            tool_uses = [b for b in resp.get("content", [])
                         if b.get("type") == "tool_use"]
            if not tool_uses:
                raise ProviderUnavailable("Claude returned no tool call.")
            results = []
            for block in tool_uses:
                if block["name"] == "submit_triage":
                    data = block["input"]
                    cost = None
                    if self.in_rate or self.out_rate:
                        cost = (in_tok * self.in_rate
                                + out_tok * self.out_rate) / 1_000_000
                    return ProviderDecision(
                        category=Category(data["category"]),
                        priority=Priority(data["priority"]),
                        confidence=float(data["confidence"]),
                        reasoning=data.get("reasoning", ""),
                        kb_articles=data.get("kb_articles", []),
                        draft_reply=data.get("draft_reply", ""),
                        provider=self.name,
                        model=self.model,
                        input_tokens=in_tok,
                        output_tokens=out_tok,
                        cost_usd=cost,
                    )
                found = search_knowledge_base(block["input"].get("query", ""))
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block["id"],
                    "content": json.dumps(found),
                })
            messages.append({"role": "assistant", "content": resp["content"]})
            messages.append({"role": "user", "content": results})
        raise ProviderUnavailable("Claude did not submit a decision in 4 turns.")


def get_provider(name: str | None = None):
    """TRIAGE_PROVIDER=deterministic|claude|auto (auto: claude iff key set)."""
    choice = (name or os.environ.get("TRIAGE_PROVIDER", "auto")).lower()
    if choice == "deterministic":
        return DeterministicProvider()
    if choice == "claude":
        return ClaudeProvider()
    if choice == "auto":
        return ClaudeProvider() if os.environ.get("ANTHROPIC_API_KEY") \
            else DeterministicProvider()
    raise ValueError(f"Unknown provider: {choice}")
