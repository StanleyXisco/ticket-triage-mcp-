"""
Tests for the MCP server's tool functions. These call the underlying
Python functions directly (fast, no MCP transport needed) with the
Claude API mocked out.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import asyncio

import pytest

FAKE_ANALYSIS = {
    "category": "Access",
    "urgency": "Critical",
    "summary": "User locked out of all systems after password reset.",
    "suggested_response": "We've escalated your access issue and are restoring your account now.",
    "suggested_assignee_group": "Identity & Access",
}


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    from app import storage
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test_mcp_tickets.db")
    storage.init_db()
    return storage


def test_tools_are_registered():
    from mcp_server.server import mcp

    tools = asyncio.run(mcp.list_tools())
    tool_names = {t.name for t in tools}
    assert tool_names == {"analyze_ticket_tool", "get_ticket_tool", "get_category_stats"}


def test_analyze_ticket_tool_saves_and_returns(isolated_db):
    from mcp_server.server import analyze_ticket_tool

    with patch("mcp_server.server.analyze_ticket", return_value=FAKE_ANALYSIS):
        result = analyze_ticket_tool(
            subject="Locked out",
            description="Can't log into laptop or email after password reset.",
            requester="bob@example.com",
        )

    assert result["category"] == "Access"
    assert result["urgency"] == "Critical"
    assert "ticket_id" in result


def test_analyze_ticket_tool_returns_error_on_triage_failure(isolated_db):
    from mcp_server.server import analyze_ticket_tool
    from app.claude_client import TriageError

    with patch("mcp_server.server.analyze_ticket", side_effect=TriageError("bad output")):
        result = analyze_ticket_tool(subject="x", description="y")

    assert "error" in result


def test_get_ticket_tool_found(isolated_db):
    from mcp_server.server import analyze_ticket_tool, get_ticket_tool

    with patch("mcp_server.server.analyze_ticket", return_value=FAKE_ANALYSIS):
        saved = analyze_ticket_tool(subject="Locked out", description="Access issue.")

    result = get_ticket_tool(ticket_id=saved["ticket_id"])
    assert result["subject"] == "Locked out"


def test_get_ticket_tool_not_found(isolated_db):
    from mcp_server.server import get_ticket_tool

    result = get_ticket_tool(ticket_id=9999)
    assert "error" in result


def test_get_category_stats_tool(isolated_db):
    from mcp_server.server import analyze_ticket_tool, get_category_stats

    with patch("mcp_server.server.analyze_ticket", return_value=FAKE_ANALYSIS):
        analyze_ticket_tool(subject="Locked out", description="Access issue.")

    stats = get_category_stats()
    assert len(stats) == 1
    assert stats[0]["category"] == "Access"
    assert stats[0]["count"] == 1
