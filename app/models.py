"""
Pydantic models shared by the FastAPI service and the MCP server.
Keeping these in one place means both interfaces stay in sync with
the same data contract.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class Category(str, Enum):
    HARDWARE = "Hardware"
    SOFTWARE = "Software"
    NETWORK = "Network"
    ACCESS = "Access"
    OTHER = "Other"


class Urgency(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


class TicketIn(BaseModel):
    subject: str = Field(..., description="Short ticket title/subject line")
    description: str = Field(..., description="Full ticket body / issue description")
    requester: str | None = Field(default=None, description="Name or email of the requester")


class TicketAnalysis(BaseModel):
    ticket_id: int
    subject: str
    category: Category
    urgency: Urgency
    summary: str
    suggested_response: str
    suggested_assignee_group: str
    created_at: datetime


class CategoryStats(BaseModel):
    category: Category
    count: int
    avg_urgency_score: float
