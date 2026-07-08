"""Tests for app/storage.py -- uses a throwaway DB per test via monkeypatch."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

FAKE_ANALYSIS = {
    "category": "Network",
    "urgency": "High",
    "summary": "VPN connection failing for remote user.",
    "suggested_response": "We're investigating your VPN connectivity now.",
    "suggested_assignee_group": "Network Ops",
}


@pytest.fixture()
def store(tmp_path, monkeypatch):
    from app import storage
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test_storage.db")
    storage.init_db()
    return storage


def test_init_db_is_idempotent(store):
    # calling init_db twice should not raise
    store.init_db()
    store.init_db()


def test_save_ticket_returns_full_record(store):
    saved = store.save_ticket("VPN down", "Cannot connect", "jane@example.com", FAKE_ANALYSIS)
    assert saved["ticket_id"] == 1
    assert saved["subject"] == "VPN down"
    assert saved["category"] == "Network"
    assert "created_at" in saved


def test_save_ticket_increments_id(store):
    first = store.save_ticket("A", "desc", None, FAKE_ANALYSIS)
    second = store.save_ticket("B", "desc", None, FAKE_ANALYSIS)
    assert second["ticket_id"] == first["ticket_id"] + 1


def test_get_ticket_found(store):
    saved = store.save_ticket("VPN down", "Cannot connect", "jane@example.com", FAKE_ANALYSIS)
    fetched = store.get_ticket(saved["ticket_id"])
    assert fetched is not None
    assert fetched["subject"] == "VPN down"
    assert fetched["requester"] == "jane@example.com"


def test_get_ticket_not_found(store):
    assert store.get_ticket(9999) is None


def test_category_stats_empty(store):
    assert store.category_stats() == []


def test_category_stats_aggregates_by_category(store):
    store.save_ticket("A", "desc", None, FAKE_ANALYSIS)  # Network / High (3)
    critical = dict(FAKE_ANALYSIS, category="Network", urgency="Critical")
    store.save_ticket("B", "desc", None, critical)  # Network / Critical (4)
    access = dict(FAKE_ANALYSIS, category="Access", urgency="Low")
    store.save_ticket("C", "desc", None, access)  # Access / Low (1)

    stats = {row["category"]: row for row in store.category_stats()}

    assert stats["Network"]["count"] == 2
    assert stats["Network"]["avg_urgency_score"] == 3.5  # (3+4)/2
    assert stats["Access"]["count"] == 1
    assert stats["Access"]["avg_urgency_score"] == 1.0
