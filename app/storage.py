"""
SQLite persistence layer for TicketAI.

Design notes:
- Plain stdlib sqlite3, no ORM -- appropriate for a single-table project
  like this one, and keeps the code readable without an extra dependency.
- One table holds both the raw ticket (subject/description/requester) and
  Claude's analysis of it, so each row is a full audit record of "what
  Claude saw" alongside "what it decided."
- Known limitation: init_db() uses CREATE TABLE IF NOT EXISTS with no
  migration path. Fine for a project this size; a real system would want
  something like Alembic to handle schema changes over time.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parent.parent / "tickets.db"

URGENCY_SCORES = {"Low": 1, "Medium": 2, "High": 3, "Critical": 4}


def init_db() -> None:
    """Create the tickets table (and its index) if they don't exist yet.

    Safe to call on every application startup.
    """
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tickets (
                ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject TEXT NOT NULL,
                description TEXT NOT NULL,
                requester TEXT,
                category TEXT NOT NULL,
                urgency TEXT NOT NULL,
                summary TEXT NOT NULL,
                suggested_response TEXT NOT NULL,
                suggested_assignee_group TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tickets_category ON tickets(category)"
        )


def save_ticket(subject: str, description: str, requester: str | None, analysis: dict) -> dict:
    """Persist a ticket + its Claude analysis, return the full saved record."""
    created_at = datetime.now(timezone.utc).isoformat()

    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute(
            """
            INSERT INTO tickets (
                subject, description, requester, category, urgency,
                summary, suggested_response, suggested_assignee_group, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                subject,
                description,
                requester,
                analysis["category"],
                analysis["urgency"],
                analysis["summary"],
                analysis["suggested_response"],
                analysis["suggested_assignee_group"],
                created_at,
            ),
        )
        ticket_id = cursor.lastrowid

    return {
        "ticket_id": ticket_id,
        "subject": subject,
        "created_at": created_at,
        **analysis,
    }


def get_ticket(ticket_id: int) -> dict | None:
    """Fetch a single previously-analyzed ticket by id, or None if not found."""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM tickets WHERE ticket_id = ?", (ticket_id,)
        ).fetchone()

    return dict(row) if row else None


def category_stats() -> list[dict]:
    """Return per-category ticket counts and average urgency score.

    Urgency score mapping: Low=1, Medium=2, High=3, Critical=4 (see
    URGENCY_SCORES above). Useful for spotting which category of issue is
    currently dominant or trending toward higher severity.
    """
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute("SELECT category, urgency FROM tickets").fetchall()

    scores_by_category: dict[str, list[int]] = {}
    for category, urgency in rows:
        scores_by_category.setdefault(category, []).append(URGENCY_SCORES[urgency])

    return [
        {
            "category": category,
            "count": len(scores),
            "avg_urgency_score": round(sum(scores) / len(scores), 2),
        }
        for category, scores in scores_by_category.items()
    ]
