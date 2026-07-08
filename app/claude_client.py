"""
Thin wrapper around the Anthropic Messages API for ticket triage.

Design notes:
- We ask Claude to return ONLY a JSON object (no prose, no markdown fences)
  so the response can be parsed deterministically by both the FastAPI
  endpoint and the MCP tool without extra glue code.
- The prompt encodes the taxonomy (categories / urgency levels / assignee
  groups) so outputs are constrained to values our system can act on,
  rather than free-text Claude might invent.
"""
from __future__ import annotations

import json
import os

import anthropic

MODEL = "claude-sonnet-4-6"

SYSTEM_PROMPT = """You are an IT service-desk triage assistant. Given a support
ticket's subject and description, classify and summarize it.

Respond with ONLY a JSON object (no markdown fences, no preamble) with exactly
these keys:
- "category": one of ["Hardware", "Software", "Network", "Access", "Other"]
- "urgency": one of ["Low", "Medium", "High", "Critical"]
- "summary": a single sentence (max 25 words) summarizing the issue
- "suggested_response": a short, professional first-response message to send
  to the requester (2-3 sentences), acknowledging the issue and next steps
- "suggested_assignee_group": the team that should own this, one of
  ["Service Desk L1", "Network Ops", "Endpoint Management", "Identity & Access",
  "Application Support", "Infrastructure"]

Base urgency on business impact and scope (e.g. "cannot log in, blocking work"
is higher urgency than "cosmetic UI issue"). Be decisive; do not hedge."""


class TriageError(RuntimeError):
    """Raised when Claude's response can't be parsed as valid triage output."""


def _client() -> anthropic.Anthropic:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not set. Export it or add it to a .env file "
            "before running the service."
        )
    return anthropic.Anthropic(api_key=api_key)


def analyze_ticket(subject: str, description: str) -> dict:
    """Call Claude to classify and summarize a single ticket.

    Returns a dict matching the JSON contract described in SYSTEM_PROMPT.
    Raises TriageError if Claude's output can't be parsed.
    """
    client = _client()

    message = client.messages.create(
        model=MODEL,
        max_tokens=500,
        system=SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"Subject: {subject}\n\nDescription: {description}",
            }
        ],
    )

    raw_text = "".join(
        block.text for block in message.content if block.type == "text"
    ).strip()

    # Defensive cleanup in case the model wraps the JSON in fences anyway.
    if raw_text.startswith("```"):
        raw_text = raw_text.strip("`")
        if raw_text.startswith("json"):
            raw_text = raw_text[4:]
        raw_text = raw_text.strip()

    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise TriageError(f"Could not parse Claude response as JSON: {raw_text!r}") from exc

    required_keys = {
        "category",
        "urgency",
        "summary",
        "suggested_response",
        "suggested_assignee_group",
    }
    missing = required_keys - data.keys()
    if missing:
        raise TriageError(f"Claude response missing keys: {missing}")

    return data
