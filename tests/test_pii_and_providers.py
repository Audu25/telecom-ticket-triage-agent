import os

import pytest

from app.models import Category
from app.pii import redact
from app.providers import ClaudeProvider, DeterministicProvider, ProviderUnavailable


def test_redacts_email_phone_and_account_number():
    text = ("mail me at jane.doe@example.com or 07123 456789, "
            "account 1234 5678 9012")
    redacted, changed = redact(text)
    assert changed
    assert "jane.doe@example.com" not in redacted
    assert "07123" not in redacted
    assert "1234" not in redacted


def test_clean_text_unchanged():
    redacted, changed = redact("whole street has no internet")
    assert redacted == "whole street has no internet"
    assert changed is False


def test_deterministic_outage_vs_single_home():
    provider = DeterministicProvider()
    outage = provider.decide("whole street offline, neighbours too")
    home = provider.decide("only my house, router dropping, neighbour fine")
    assert outage.category is Category.OUTAGE
    assert home.category is Category.TECHNICAL


def test_deterministic_vague_is_unclear():
    result = DeterministicProvider().decide("hello")
    assert result.category is Category.UNCLEAR
    assert result.confidence < 0.60


def test_claude_provider_requires_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ProviderUnavailable):
        ClaudeProvider().decide("whole street offline")
    assert "ANTHROPIC_API_KEY" not in os.environ
