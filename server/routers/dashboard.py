"""
Dashboard API router for AgentGate.

Provides REST API endpoints for the Next.js dashboard:
- GET /api/events - Paginated event log
- GET /api/sessions - Session list
- GET /api/sessions/{id} - Session detail
- GET /api/stats - Dashboard statistics
- GET /api/policies - Policy status
- POST /api/policies - Save policies (triggers hot-reload)
"""

import logging
import os
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, func, text
from sqlalchemy.ext.asyncio import AsyncSession

from server.core.auth import verify_auth
from server.core.database import get_db
from server.core.policy_engine import get_policy_engine
from server.models.db import HookEvent, Session, Approval, PolicyChange

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["dashboard"])


# --- Response Models ---

class EventItem(BaseModel):
    id: str
    session_id: str
    hook_event_name: str
    tool_name: Optional[str]
    decision: str
    decision_reason: Optional[str]
    created_at: str
    severity: Optional[str]


class EventsListResponse(BaseModel):
    events: list[EventItem]
    total: int
    has_more: bool


class SessionItem(BaseModel):
    id: str
    started_at: str
    ended_at: Optional[str]
    end_reason: Optional[str]
    model: Optional[str]
    cwd: str
    total_events: int
    blocked_events: int
    status: str  # "active" or "ended"


class SessionsListResponse(BaseModel):
    sessions: list[SessionItem]
    total: int


class SessionDetail(BaseModel):
    id: str
    started_at: str
    ended_at: Optional[str]
    end_reason: Optional[str]
    model: Optional[str]
    cwd: str
    total_events: int
    blocked_events: int
    escalated_events: int
    summary: Optional[str]
    events: list[EventItem]


class StatsResponse(BaseModel):
    active_sessions: int
    total_sessions_today: int
    today_events: int
    today_blocked: int
    today_escalated: int
    pending_approvals: int
    policy_rules: int


class PolicyStatus(BaseModel):
    version: str
    rule_count: int
    active_rules: int
    path: str
    last_loaded: str


class PolicyResponse(BaseModel):
    status: PolicyStatus
    content: Optional[str] = None  # Only on GET


class SavePolicyRequest(BaseModel):
    content: str
    changed_by: Optional[str] = None


class SavePolicyResponse(BaseModel):
    success: bool
    message: str
    new_hash: str


# --- Event Endpoints ---

@router.get("/events", response_model=EventsListResponse)
async def list_events(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session_id: Optional[str] = Query(default=None),
    decision: Optional[str] = Query(default=None),
    since: Optional[str] = Query(default=None),  # ISO 8601
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> EventsListResponse:
    """
    List recent hook events with pagination and filters.

    Query params:
    - limit: Number of events (1-500)
    - offset: Pagination offset
    - session_id: Filter by session
    - decision: Filter by decision (allow/deny/escalate)
    - since: Filter events since ISO 8601 timestamp
    """
    # Build query
    query = select(HookEvent).order_by(HookEvent.created_at.desc())

    if session_id:
        query = query.where(HookEvent.session_id == session_id)
    if decision:
        query = query.where(HookEvent.decision == decision)
    if since:
        try:
            since_dt = datetime.fromisoformat(since.replace("Z", "+00:00"))
            query = query.where(HookEvent.created_at >= since_dt)
        except ValueError:
            pass

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Apply pagination
    query = query.offset(offset).limit(limit)
    result = await db.execute(query)
    events = result.scalars().all()

    items = [
        EventItem(
            id=e.id,
            session_id=e.session_id,
            hook_event_name=e.hook_event_name,
            tool_name=e.tool_name,
            decision=e.decision,
            decision_reason=e.decision_reason,
            created_at=e.created_at.isoformat() if e.created_at else None,
            severity=e.severity,
        )
        for e in events
    ]

    return EventsListResponse(
        events=items,
        total=total,
        has_more=(offset + limit) < total,
    )


# --- Session Endpoints ---

@router.get("/sessions", response_model=SessionsListResponse)
async def list_sessions(
    limit: int = Query(default=50, ge=1, le=500),
    active: Optional[bool] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> SessionsListResponse:
    """
    List sessions with optional active filter.

    Query params:
    - limit: Number of sessions (1-500)
    - active: true=only active, false=only ended, null=all
    """
    query = select(Session).order_by(Session.started_at.desc())

    if active is True:
        query = query.where(Session.ended_at.is_(None))
    elif active is False:
        query = query.where(Session.ended_at.is_not(None))

    # Get total
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    query = query.limit(limit)
    result = await db.execute(query)
    sessions = result.scalars().all()

    items = [
        SessionItem(
            id=s.id,
            started_at=s.started_at.isoformat() if s.started_at else None,
            ended_at=s.ended_at.isoformat() if s.ended_at else None,
            end_reason=s.end_reason,
            model=s.model,
            cwd=s.cwd or "",
            total_events=s.total_events or 0,
            blocked_events=s.blocked_events or 0,
            status="active" if s.ended_at is None else "ended",
        )
        for s in sessions
    ]

    return SessionsListResponse(sessions=items, total=total)


@router.get("/sessions/{session_id}", response_model=SessionDetail)
async def get_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> SessionDetail:
    """
    Get detailed session information with all events.

    Returns full session record plus chronological event list.
    """
    result = await db.execute(
        select(Session).where(Session.id == session_id)
    )
    session = result.scalar_one_or_none()

    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    # Get session events
    events_result = await db.execute(
        select(HookEvent)
        .where(HookEvent.session_id == session_id)
        .order_by(HookEvent.created_at.asc())
        .limit(200)
    )
    events = events_result.scalars().all()

    event_items = [
        EventItem(
            id=e.id,
            session_id=e.session_id,
            hook_event_name=e.hook_event_name,
            tool_name=e.tool_name,
            decision=e.decision,
            decision_reason=e.decision_reason,
            created_at=e.created_at.isoformat() if e.created_at else None,
            severity=e.severity,
        )
        for e in events
    ]

    return SessionDetail(
        id=session.id,
        started_at=session.started_at.isoformat() if session.started_at else None,
        ended_at=session.ended_at.isoformat() if session.ended_at else None,
        end_reason=session.end_reason,
        model=session.model,
        cwd=session.cwd or "",
        total_events=session.total_events or 0,
        blocked_events=session.blocked_events or 0,
        escalated_events=session.escalated_events or 0,
        summary=session.summary,
        events=event_items,
    )


# --- Stats Endpoint ---

@router.get("/stats", response_model=StatsResponse)
async def get_stats(
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> StatsResponse:
    """
    Get dashboard statistics.

    Returns counts for active sessions, today's events, blocks, escalations,
    pending approvals, and policy rules.
    """
    # Active sessions
    active_result = await db.execute(
        select(func.count()).where(Session.ended_at.is_(None))
    )
    active_sessions = active_result.scalar() or 0

    # Today's stats
    today_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    today_result = await db.execute(
        select(
            func.count().label("total"),
            func.sum(func.case((HookEvent.decision == "deny", 1), else_=0)).label("blocked"),
            func.sum(func.case((HookEvent.decision == "escalate", 1), else_=0)).label("escalated"),
        ).where(HookEvent.created_at >= today_start)
    )
    today_row = today_result.one()
    today_events = today_row.total or 0
    today_blocked = today_row.blocked or 0
    today_escalated = today_row.escalated or 0

    # Sessions today
    sessions_today_result = await db.execute(
        select(func.count()).where(
            Session.started_at >= today_start
        )
    )
    total_sessions_today = sessions_today_result.scalar() or 0

    # Pending approvals
    pending_result = await db.execute(
        select(func.count()).where(Approval.status == "pending")
    )
    pending_approvals = pending_result.scalar() or 0

    # Policy rules
    policy_engine = get_policy_engine()
    policy_count = policy_engine._policy_count if hasattr(policy_engine, "_policy_count") else 0
    if policy_count == 0:
        # Fallback: count from loaded policies
        policy_set = policy_engine._policy_set
        if policy_set:
            policy_count = len(policy_set.get_enabled_rules())

    return StatsResponse(
        active_sessions=active_sessions,
        total_sessions_today=total_sessions_today,
        today_events=today_events,
        today_blocked=today_blocked,
        today_escalated=today_escalated,
        pending_approvals=pending_approvals,
        policy_rules=policy_count,
    )


# --- Policy Endpoints ---

@router.get("/policies", response_model=PolicyResponse)
async def get_policies(
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> PolicyResponse:
    """
    Get current policy status and optionally the YAML content.

    Returns policy metadata including version, rule count, and load time.
    """
    policy_engine = get_policy_engine()

    # Get policy set info
    policy_set = policy_engine._policy_set
    version = policy_set.version if policy_set else "unknown"
    enabled_rules = policy_set.get_enabled_rules() if policy_set else []

    # Get policies path
    policies_path = policy_engine.policies_path or "policies.yaml"

    # Try to read content
    content = None
    try:
        with open(policies_path, "r") as f:
            content = f.read()
    except (FileNotFoundError, PermissionError):
        pass

    return PolicyResponse(
        status=PolicyStatus(
            version=version,
            rule_count=len(policy_set.rules) if policy_set else 0,
            active_rules=len(enabled_rules),
            path=policies_path,
            last_loaded=datetime.now(timezone.utc).isoformat(),
        ),
        content=content,
    )


@router.post("/policies", response_model=SavePolicyResponse)
async def save_policies(
    request: SavePolicyRequest,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> SavePolicyResponse:
    """
    Save new policies.yaml content.

    Validates YAML syntax, computes diff, logs to policy_changes,
    and triggers hot-reload in the policy engine.
    """
    import hashlib
    import yaml

    policy_engine = get_policy_engine()
    policies_path = policy_engine.policies_path

    if not policies_path:
        raise HTTPException(status_code=500, detail="Policies path not configured")

    # Validate YAML syntax
    try:
        data = yaml.safe_load(request.content)
        if not isinstance(data, dict) or "rules" not in data:
            raise ValueError("Missing 'rules' key")
    except yaml.YAMLError as e:
        raise HTTPException(status_code=400, detail=f"Invalid YAML: {e}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Compute new hash
    new_hash = hashlib.sha256(request.content.encode()).hexdigest()

    # Get old hash
    try:
        with open(policies_path, "r") as f:
            old_content = f.read()
        old_hash = hashlib.sha256(old_content.encode()).hexdigest()
    except FileNotFoundError:
        old_hash = None

    # Write new content
    try:
        with open(policies_path, "w") as f:
            f.write(request.content)
    except (PermissionError, IOError) as e:
        raise HTTPException(status_code=500, detail=f"Failed to write: {e}")

    # Log policy change
    old_rule_count = len(policy_engine._policy_set.rules) if policy_engine._policy_set else 0
    new_rule_count = len(data.get("rules", []))

    policy_change = PolicyChange(
        changed_by=request.changed_by or "dashboard",
        old_hash=old_hash,
        new_hash=new_hash,
        old_rule_count=old_rule_count,
        new_rule_count=new_rule_count,
    )
    db.add(policy_change)

    # Force policy engine reload
    policy_engine._load_policies()

    logger.info(
        "Policies saved: %d -> %d rules by %s",
        old_rule_count,
        new_rule_count,
        request.changed_by or "unknown",
    )

    return SavePolicyResponse(
        success=True,
        message=f"Saved {new_rule_count} policy rules",
        new_hash=new_hash,
    )
