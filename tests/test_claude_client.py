"""
Tests for app/claude_client.py.

The actual Anthropic API call is mocked -- these tests exercise our own
parsing, error-handling, and fence-stripping logic, not Claude itself.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from app.claude_client import TriageError, analyze_ticket


def _mock_message(text: str):
    """Build a fake Anthropic response object with one text content block."""
    block = SimpleNamespace(type="text", text=text)
    return SimpleNamespace(content=[block])


VALID_JSON = """{
    "category": "Network",
    "urgency": "High",
    "summary": "VPN connection failing.",
    "suggested_response": "We're on it.",
    "suggested_assignee_group": "Network Ops"
}"""


def test_analyze_ticket_requires_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        analyze_ticket("subject", "description")


def test_analyze_ticket_parses_valid_json(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    fake_client = MagicMock()
    fake_client.messages.create.return_value = _mock_message(VALID_JSON)

    with patch("app.claude_client._client", return_value=fake_client):
        result = analyze_ticket("VPN down", "Cannot connect")

    assert result["category"] == "Network"
    assert result["urgency"] == "High"
    assert result["suggested_assignee_group"] == "Network Ops"


def test_analyze_ticket_strips_markdown_fences(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    fenced = f"```json\n{VALID_JSON}\n```"
    fake_client = MagicMock()
    fake_client.messages.create.return_value = _mock_message(fenced)

    with patch("app.claude_client._client", return_value=fake_client):
        result = analyze_ticket("VPN down", "Cannot connect")

    assert result["category"] == "Network"


def test_analyze_ticket_raises_on_invalid_json(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    fake_client = MagicMock()
    fake_client.messages.create.return_value = _mock_message("not json at all")

    with patch("app.claude_client._client", return_value=fake_client):
        with pytest.raises(TriageError, match="Could not parse"):
            analyze_ticket("VPN down", "Cannot connect")


def test_analyze_ticket_raises_on_missing_keys(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    incomplete = '{"category": "Network", "urgency": "High"}'
    fake_client = MagicMock()
    fake_client.messages.create.return_value = _mock_message(incomplete)

    with patch("app.claude_client._client", return_value=fake_client):
        with pytest.raises(TriageError, match="missing keys"):
            analyze_ticket("VPN down", "Cannot connect")
