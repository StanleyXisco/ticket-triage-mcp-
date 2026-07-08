"""
MCP server for TicketAI.

Exposes the same core triage logic used by the FastAPI service as MCP
tools, so any MCP-compatible client (Claude Desktop, Claude Code, etc.)
can call them directly during a conversation -- e.g. "analyze this ticket"
or "what's our current ticket breakdown by category".

Run with:
    python -m mcp_server.server

Known limitations (see README for more):
- Uses the stdio transport, so it's local-only -- not a shared/remote
  service other people could connect to without changes.
- No authentication on the tools; anyone who can launch the process can
  call them (and incur Claude API cost). Fine for a local demo, not for
  a shared deployment.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow running this file directly (python mcp_server/server.py) as well as
# as a module (python -m mcp_server.server) by ensuring the project root is
# on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.fastmcp import FastMCP

from app import storage
from app.claude_client import TriageError, analyze_ticket

mcp = FastMCP("ticketai")


@mcp.tool()
def analyze_ticket_tool(subject: str, description: str, requester: str | None = None) -> dict:
    """Classify and summarize an IT support ticket.

    Calls Claude to determine category, urgency, a one-sentence summary,
    a suggested first response, and the assignee group, then persists the
    result so it shows up in get_category_stats and can be looked up later
    with get_ticket_tool.

    Args:
        subject: Short ticket title.
        description: Full description of the issue.
        requester: Optional name/email of the person who raised the ticket.
    """
    try:
        analysis = analyze_ticket(subject, description)
    except TriageError as exc:
        return {"error": str(exc)}

    return storage.save_ticket(subject, description, requester, analysis)


@mcp.tool()
def get_ticket_tool(ticket_id: int) -> dict:
    """Look up a previously analyzed ticket by its id.

    Args:
        ticket_id: The id returned when the ticket was originally analyzed.
    """
    ticket = storage.get_ticket(ticket_id)
    if ticket is None:
        return {"error": f"No ticket found with id {ticket_id}"}
    return ticket


@mcp.tool()
def get_category_stats() -> list[dict]:
    """Return ticket counts and average urgency score, grouped by category.

    Urgency score mapping: Low=1, Medium=2, High=3, Critical=4.
    Useful for spotting which category of IT issue is currently dominant
    or trending toward higher severity.
    """
    return storage.category_stats()


def main() -> None:
    storage.init_db()
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
