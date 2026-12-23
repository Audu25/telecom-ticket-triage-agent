"""LLM triage agent: Claude with tool use, a small knowledge base and a human-review fallback.

Flow: the model calls search_knowledge_base, then submit_triage once with a structured decision.
Code (not the model) applies the safety net: low confidence goes to a person.
"""
import json
import os
import re
import time
from pathlib import Path

import anthropic

HERE = Path(__file__).parent
MODEL = os.environ.get("TRIAGE_MODEL", "claude-opus-5-5")
# USD per million tokens: input, output, cache read, cache write. Update if you change MODEL.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}
CONFIDENCE_FLOOR = 0.6
MAX_TURNS = 4

SYSTEM = (HERE / "agent_config" / "system_prompt.md").read_text(encoding="utf-8")
KB = json.loads((HERE / "agent_config" / "kb.json").read_text(encoding="utf-8"))

TEAMS = {"outage": "Network Operations", "technical": "Tech Support", "billing": "Billing Team",
         "account": "Account Services", "unclear": "Human review"}
GENERIC_REPLY = ("Hi, thanks for reaching out. A member of our team will review your message "
                 "and get back to you shortly.")

TOOLS = [
    {
        "name": "search_knowledge_base",
        "description": "Search the support knowledge base. Returns up to 3 articles whose policy you may cite in the reply.",
        "input_schema": {"type": "object", "properties": {"query": {"type": "string", "description": "Short search phrase."}},
                         "required": ["query"], "additionalProperties": False},
        "strict": True,
    },
    {
        "name": "submit_triage",
        "description": "Submit the final triage decision. Call exactly once.",
        "input_schema": {
            "type": "object",
            "properties": {
                "category": {"type": "string", "enum": ["outage", "technical", "billing", "account", "unclear"]},
                "priority": {"type": "string", "enum": ["urgent", "normal"]},
                "confidence": {"type": "number", "description": "Probability 0 to 1 that the category is right."},
                "reasoning": {"type": "string", "description": "One sentence, for the support agent."},
                "kb_articles_used": {"type": "array", "items": {"type": "string"}},
                "draft_reply": {"type": "string"},
            },
            "required": ["category", "priority", "confidence", "reasoning", "kb_articles_used", "draft_reply"],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


def search_kb(query: str, limit: int = 3):
    words = set(re.findall(r"[a-z0-9']+", query.lower()))
    scored = []
    for art in KB:
        hay = " ".join([art["title"], art["text"], *art["keywords"]]).lower()
        score = sum(2 if w in art["keywords"] else 1 for w in words if len(w) > 2 and w in hay)
        score += sum(3 for k in art["keywords"] if " " in k and k in query.lower())
        if score:
            scored.append((score, art))
    scored.sort(key=lambda s: -s[0])
    return [{"id": a["id"], "title": a["title"], "text": a["text"]} for _, a in scored[:limit]]


def cost_usd(usage) -> float:
    p_in, p_out, p_read, p_write = PRICES.get(MODEL, PRICES["claude-opus-5-5"])
    return (usage["input"] * p_in + usage["output"] * p_out
            + usage["cache_read"] * p_read + usage["cache_write"] * p_write) / 1e6


def _human(reason: str, usage, started, category="unclear", confidence=0.0, reasoning=""):
    return {"category": category, "priority": "normal", "confidence": confidence, "route_to": "Human review",
            "draft_reply": GENERIC_REPLY, "reasoning": reasoning or reason, "kb_articles_used": [],
            "fallback": reason, "cost_usd": cost_usd(usage), "latency_s": time.time() - started, "usage": usage}


def triage(ticket: str, client: anthropic.Anthropic | None = None) -> dict:
    client = client or anthropic.Anthropic(timeout=40, max_retries=2)
    started = time.time()
    usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    messages = [{"role": "user", "content": f"<ticket>\n{ticket}\n</ticket>"}]
    try:
        for _ in range(MAX_TURNS):
            resp = client.messages.create(
                model=MODEL, max_tokens=2000, output_config={"effort": "low"},
                system=[{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
                tools=TOOLS, messages=messages,
            )
            u = resp.usage
            usage["input"] += u.input_tokens
            usage["output"] += u.output_tokens
            usage["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
            usage["cache_write"] += getattr(u, "cache_creation_input_tokens", 0) or 0
            if resp.stop_reason == "refusal":
                return _human("model_refusal", usage, started)
            calls = [b for b in resp.content if b.type == "tool_use"]
            final = next((c for c in calls if c.name == "submit_triage"), None)
            if final:
                d = final.input
                conf = max(0.0, min(1.0, float(d["confidence"])))
                category = d["category"]
                if category == "outage":
                    d["priority"] = "urgent"  # outages always jump the queue
                low = conf < CONFIDENCE_FLOOR or category == "unclear"
                return {
                    "category": category, "priority": d["priority"], "confidence": round(conf, 2),
                    "route_to": "Human review" if low else TEAMS[category],
                    "draft_reply": GENERIC_REPLY if low else d["draft_reply"],
                    "reasoning": d["reasoning"], "kb_articles_used": d["kb_articles_used"],
                    "fallback": "low_confidence" if low else None,
                    "cost_usd": cost_usd(usage), "latency_s": time.time() - started, "usage": usage,
                }
            if not calls:
                break
            messages.append({"role": "assistant", "content": resp.content})
            messages.append({"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": c.id,
                 "content": json.dumps(search_kb(c.input.get("query", "")) if c.name == "search_knowledge_base" else {"error": "unknown tool"})}
                for c in calls]})
        return _human("no_decision", usage, started)
    except anthropic.APIError as e:  # any API failure goes to a person, never a guess
        return _human(f"api_error_{getattr(e, 'status_code', 'x')}", usage, started)


if __name__ == "__main__":
    for t in ["no internet on my whole street since 8am", "u charged me twice!!", "hello"]:
        print(t, "->", json.dumps(triage(t), indent=2))
