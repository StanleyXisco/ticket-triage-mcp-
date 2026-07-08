"""
Tests for the FastAPI layer. The Claude API call is mocked so these run
offline/deterministically -- no ANTHROPIC_API_KEY or network needed.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

FAKE_ANALYSIS = {
    "category": "Network",
    "urgency": "High",
    "summary": "User cannot connect to VPN, blocking remote work.",
    "suggested_response": "Thanks for reporting this - we're looking into your VPN connection now.",
    "suggested_assignee_group": "Network Ops",
}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    from app import storage
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test_api_tickets.db")

    from app.main import app
    with TestClient(app) as test_client:
        yield test_client


def test_healthz(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_analyze_ticket_success(client):
    with patch("app.main.analyze_ticket", return_value=FAKE_ANALYSIS):
        resp = client.post(
            "/tickets/analyze",
            json={
                "subject": "Can't connect to VPN",
                "description": "VPN client fails to connect since this morning.",
                "requester": "jane@example.com",
            },
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["category"] == "Network"
    assert body["urgency"] == "High"
    assert body["suggested_assignee_group"] == "Network Ops"
    assert "ticket_id" in body


def test_analyze_ticket_missing_required_field(client):
    resp = client.post("/tickets/analyze", json={"subject": "No description"})
    assert resp.status_code == 422  # FastAPI's validation error


def test_analyze_ticket_triage_error_returns_502(client):
    from app.claude_client import TriageError

    with patch("app.main.analyze_ticket", side_effect=TriageError("bad output")):
        resp = client.post(
            "/tickets/analyze",
            json={"subject": "x", "description": "y"},
        )

    assert resp.status_code == 502


def test_stats_reflects_saved_tickets(client):
    with patch("app.main.analyze_ticket", return_value=FAKE_ANALYSIS):
        client.post(
            "/tickets/analyze",
            json={"subject": "VPN down", "description": "Cannot reach VPN gateway."},
        )

    resp = client.get("/tickets/stats")
    assert resp.status_code == 200
    stats = resp.json()
    assert len(stats) == 1
    assert stats[0]["category"] == "Network"
    assert stats[0]["count"] == 1


def test_stats_empty_when_no_tickets(client):
    resp = client.get("/tickets/stats")
    assert resp.status_code == 200
    assert resp.json() == []
