"""
FastAPI service for AI-powered IT ticket triage.

Endpoints:
    POST /tickets/analyze  -> classify a ticket, store it, return the analysis
    GET  /tickets/stats    -> aggregate counts/urgency by category
    GET  /healthz          -> liveness check
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app import storage
from app.claude_client import TriageError, analyze_ticket
from app.models import CategoryStats, TicketAnalysis, TicketIn


@asynccontextmanager
async def lifespan(_: FastAPI):
    storage.init_db()
    yield


app = FastAPI(
    title="TicketAI",
    description="AI-powered IT service-desk ticket triage",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/healthz")
def healthz() -> dict:
    return {"status": "ok"}


@app.post("/tickets/analyze", response_model=TicketAnalysis)
def analyze(ticket: TicketIn) -> TicketAnalysis:
    try:
        analysis = analyze_ticket(ticket.subject, ticket.description)
    except TriageError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except RuntimeError as exc:
        # e.g. missing ANTHROPIC_API_KEY
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    saved = storage.save_ticket(
        ticket.subject, ticket.description, ticket.requester, analysis
    )
    return TicketAnalysis(**saved)


@app.get("/tickets/stats", response_model=list[CategoryStats])
def stats() -> list[CategoryStats]:
    return [CategoryStats(**row) for row in storage.category_stats()]
