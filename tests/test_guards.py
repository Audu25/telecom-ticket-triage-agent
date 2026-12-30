from app.guards import apply_guards, human_fallback
from app.models import GENERAL_REPLY, Category, Priority, ProviderDecision


def decision(**kw):
    base = dict(category=Category.TECHNICAL, priority=Priority.NORMAL,
                confidence=0.9, draft_reply="Specific reply.")
    base.update(kw)
    return ProviderDecision(**base)


def test_outage_always_urgent_even_if_model_says_low():
    final, actions = apply_guards(decision(
        category=Category.OUTAGE, priority=Priority.LOW))
    assert final["priority"] is Priority.URGENT
    assert "outage_forced_urgent" in actions
    assert final["route"] == "Network Operations"
    assert final["human_review"] is False


def test_low_confidence_goes_to_human_with_general_reply():
    final, actions = apply_guards(decision(confidence=0.59))
    assert final["human_review"] is True
    assert final["route"] == "Human review"
    assert final["draft_reply"] == GENERAL_REPLY
    assert any(a.startswith("low_confidence") for a in actions)


def test_confidence_at_floor_auto_routes():
    final, _ = apply_guards(decision(confidence=0.60))
    assert final["human_review"] is False


def test_unclear_always_human_even_at_high_confidence():
    final, actions = apply_guards(decision(
        category=Category.UNCLEAR, confidence=0.99))
    assert final["human_review"] is True
    assert "unclear_to_human" in actions


def test_provider_fallback_is_safe_handoff():
    final, _ = apply_guards(human_fallback("api error"))
    assert final["human_review"] is True
    assert final["draft_reply"] == GENERAL_REPLY
