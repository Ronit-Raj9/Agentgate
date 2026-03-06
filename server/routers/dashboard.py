"""
Dashboard API router for AgentGate.
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from server.core.auth import verify_auth
from server.core.database import get_db

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["dashboard"])


class EventItem(BaseModel):
    id: str
    session_id: str
    hook_event_name: str
    tool_name: Optional[str]
    decision: str
    decision_reason: Optional[str]
    created_at: str


class EventsListResponse(BaseModel):
    events: list[EventItem]


class SessionItem(BaseModel):
    id: str
    started_at: str
    ended_at: Optional[str]
    end_reason: Optional[str]
    model: Optional[str]
    cwd: str
    total_events: int
    blocked_events: int


class SessionsListResponse(BaseModel):
    sessions: list[SessionItem]


@router.get("/events", response_model=EventsListResponse)
async def list_events(
    limit: int = Query(default=100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> EventsListResponse:
    """List recent hook events."""
    result = await db.execute(
        text("""
            SELECT id, session_id, hook_event_name, tool_name, decision, decision_reason, created_at
            FROM hook_events
            ORDER BY created_at DESC
            LIMIT :limit
        """),
        {"limit": limit},
    )

    rows = result.fetchall()
    events = []

    for row in rows:
        events.append(EventItem(
            id=str(row.id), session_id=row.session_id, hook_event_name=row.hook_event_name,
            tool_name=row.tool_name, decision=row.decision, decision_reason=row.decision_reason,
            created_at=row.created_at.isoformat() if row.created_at else None,
        ))

    return EventsListResponse(events=events)


@router.get("/sessions", response_model=SessionsListResponse)
async def list_sessions(
    limit: int = Query(default=50, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> SessionsListResponse:
    """List recent sessions."""
    result = await db.execute(
        text("""
            SELECT id, started_at, ended_at, end_reason, model, cwd, total_events, blocked_events
            FROM sessions
            ORDER BY started_at DESC
            LIMIT :limit
        """),
        {"limit": limit},
    )

    rows = result.fetchall()
    sessions = []

    for row in rows:
        sessions.append(SessionItem(
            id=row.id,
            started_at=row.started_at.isoformat() if row.started_at else None,
            ended_at=row.ended_at.isoformat() if row.ended_at else None,
            end_reason=row.end_reason, model=row.model, cwd=row.cwd,
            total_events=row.total_events or 0, blocked_events=row.blocked_events or 0,
        ))

    return SessionsListResponse(sessions=sessions)
