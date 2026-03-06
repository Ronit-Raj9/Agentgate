"""
Audit logger for AgentGate.

Records every hook event to the PostgreSQL hook_events table
for an immutable, append-only audit trail.
"""

import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from server.models.db import HookEvent, Session, Approval

logger = logging.getLogger(__name__)


def compute_payload_hash(payload: dict[str, Any]) -> str:
    """
    Compute SHA-256 hash of a hook payload for deduplication.

    Args:
        payload: Raw hook payload dictionary

    Returns:
        Hex-encoded SHA-256 hash string
    """
    normalized = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(normalized.encode()).hexdigest()


async def log_hook_event(
    db: AsyncSession,
    session_id: str,
    hook_event_name: str,
    decision: str,
    decision_reason: Optional[str] = None,
    tool_name: Optional[str] = None,
    tool_input: Optional[dict[str, Any]] = None,
    raw_payload: Optional[dict[str, Any]] = None,
    policy_id: Optional[str] = None,
    rewritten_input: Optional[dict[str, Any]] = None,
    cwd: Optional[str] = None,
    permission_mode: Optional[str] = None,
    agent_id: Optional[str] = None,
    agent_type: Optional[str] = None,
    transcript_path: Optional[str] = None,
    tags: Optional[list[str]] = None,
    severity: Optional[str] = None,
) -> str:
    """
    Log a hook event to the audit database.

    Args:
        db: Async SQLAlchemy session
        session_id: Claude Code session identifier
        hook_event_name: Type of hook event (PreToolUse, SessionStart, etc.)
        decision: Policy decision (allow, deny, escalate, hold)
        decision_reason: Human-readable reason for the decision
        tool_name: Name of tool being used (if applicable)
        tool_input: Structured tool input (if applicable)
        raw_payload: Complete raw payload from CC
        policy_id: ID of the matching policy rule
        rewritten_input: Modified input if policy rewrote it
        cwd: Current working directory
        permission_mode: Permission mode from the session
        agent_id: Agent identifier if using subagents
        agent_type: Agent type if using subagents
        transcript_path: Path to CC transcript file
        tags: Policy tags for filtering
        severity: Event severity (info/low/medium/high/critical)

    Returns:
        Event ID (UUID string) that was logged
    """
    from uuid import uuid4
    event_id = str(uuid4())

    event = HookEvent(
        id=event_id,
        session_id=session_id,
        agent_id=agent_id,
        agent_type=agent_type,
        hook_event_name=hook_event_name,
        tool_name=tool_name,
        tool_input=tool_input,
        raw_payload=raw_payload,
        policy_id=policy_id,
        decision=decision,
        decision_reason=decision_reason,
        rewritten_input=rewritten_input,
        cwd=cwd,
        permission_mode=permission_mode,
        transcript_path=transcript_path,
        tags=tags,
        severity=severity,
    )

    db.add(event)
    await db.flush()  # Ensures ID is generated

    logger.info(
        "Audit log: %s session=%s decision=%s",
        hook_event_name,
        session_id,
        decision,
    )

    return event_id


async def create_or_update_session(
    db: AsyncSession,
    session_id: str,
    cwd: str,
    model: Optional[str] = None,
    permission_mode: Optional[str] = None,
    source: Optional[str] = None,
) -> None:
    """
    Create a new session record or update existing one.

    Args:
        db: Async SQLAlchemy session
        session_id: Claude Code session identifier
        cwd: Current working directory
        model: Model name if known
        permission_mode: Permission mode for this session
        source: Session source (startup, resume, clear, compact)
    """
    # Check if session exists
    result = await db.execute(
        select(Session).where(Session.id == session_id)
    )
    existing = result.scalar_one_or_none()

    if existing is None:
        session = Session(
            id=session_id,
            cwd=cwd,
            model=model,
            permission_mode=permission_mode,
            source=source,
        )
        db.add(session)
    else:
        # Update existing session with new info if provided
        if model and not existing.model:
            existing.model = model
        if permission_mode and not existing.permission_mode:
            existing.permission_mode = permission_mode


async def end_session(
    db: AsyncSession,
    session_id: str,
    end_reason: Optional[str] = None,
) -> None:
    """
    Mark a session as ended.

    Args:
        db: Async SQLAlchemy session
        session_id: Claude Code session identifier
        end_reason: Reason for session ending
    """
    await db.execute(
        update(Session)
        .where(Session.id == session_id)
        .values(
            ended_at=datetime.now(timezone.utc),
            end_reason=end_reason,
        )
    )


async def increment_session_counters(
    db: AsyncSession,
    session_id: str,
    blocked: bool = False,
    escalated: bool = False,
) -> None:
    """
    Increment event counters for a session.

    Args:
        db: Async SQLAlchemy session
        session_id: Claude Code session identifier
        blocked: Whether the event was blocked
        escalated: Whether the event was escalated
    """
    # Use atomic increment via SQL expression
    from sqlalchemy import text

    if blocked:
        await db.execute(
            text("""
                UPDATE sessions
                SET total_events = total_events + 1,
                    blocked_events = blocked_events + 1
                WHERE id = :session_id
            """),
            {"session_id": session_id},
        )
    elif escalated:
        await db.execute(
            text("""
                UPDATE sessions
                SET total_events = total_events + 1,
                    escalated_events = escalated_events + 1
                WHERE id = :session_id
            """),
            {"session_id": session_id},
        )
    else:
        await db.execute(
            text("""
                UPDATE sessions
                SET total_events = total_events + 1
                WHERE id = :session_id
            """),
            {"session_id": session_id},
        )


async def get_session(db: AsyncSession, session_id: str) -> Optional[Session]:
    """
    Get a session by ID.

    Args:
        db: Async SQLAlchemy session
        session_id: Session identifier

    Returns:
        Session object or None if not found
    """
    result = await db.execute(
        select(Session).where(Session.id == session_id)
    )
    return result.scalar_one_or_none()


async def get_active_sessions(db: AsyncSession) -> list[Session]:
    """
    Get all active (non-ended) sessions.

    Args:
        db: Async SQLAlchemy session

    Returns:
        List of active Session objects
    """
    result = await db.execute(
        select(Session).where(Session.ended_at.is_(None))
    )
    return list(result.scalars().all())


async def create_approval(
    db: AsyncSession,
    event_id: str,
    payload: dict[str, Any],
    policy_id: Optional[str] = None,
    policy_reason: Optional[str] = None,
    timeout_seconds: int = 300,
) -> str:
    """
    Create a new approval record.

    Args:
        db: Async SQLAlchemy session
        event_id: Related hook event ID
        payload: Full hook payload for context
        policy_id: Policy rule that triggered escalation
        policy_reason: Reason from the policy
        timeout_seconds: Seconds until auto-deny

    Returns:
        Approval ID (UUID string)
    """
    from uuid import uuid4
    from datetime import timedelta

    approval_id = str(uuid4())
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=timeout_seconds)

    approval = Approval(
        id=approval_id,
        event_id=event_id,
        status="pending",
        payload=payload,
        policy_id=policy_id,
        policy_reason=policy_reason,
        expires_at=expires_at,
    )

    db.add(approval)
    await db.flush()

    logger.info("Created approval %s for event %s", approval_id, event_id)
    return approval_id


async def resolve_approval(
    db: AsyncSession,
    approval_id: str,
    status: str,
    resolved_by: Optional[str] = None,
    decision_override: Optional[dict[str, Any]] = None,
) -> None:
    """
    Resolve a pending approval.

    Args:
        db: Async SQLAlchemy session
        approval_id: Approval record ID
        status: New status (approved/denied/timed_out)
        resolved_by: Identifier of who resolved it
        decision_override: Modified input if edited before approval
    """
    await db.execute(
        update(Approval)
        .where(Approval.id == approval_id)
        .values(
            status=status,
            resolved_at=datetime.now(timezone.utc),
            resolved_by=resolved_by,
            decision_override=decision_override,
        )
    )

    logger.info("Resolved approval %s as %s by %s", approval_id, status, resolved_by)


async def get_pending_approval(
    db: AsyncSession,
    approval_id: str,
) -> Optional[Approval]:
    """
    Get a pending approval by ID.

    Args:
        db: Async SQLAlchemy session
        approval_id: Approval record ID

    Returns:
        Approval object or None if not found/expired
    """
    result = await db.execute(
        select(Approval)
        .where(Approval.id == approval_id)
        .where(Approval.status == "pending")
    )
    return result.scalar_one_or_none()


async def get_pending_approvals(db: AsyncSession) -> list[Approval]:
    """
    Get all pending approvals.

    Args:
        db: Async SQLAlchemy session

    Returns:
        List of pending Approval objects
    """
    result = await db.execute(
        select(Approval)
        .where(Approval.status == "pending")
        .order_by(Approval.created_at.desc())
    )
    return list(result.scalars().all())


async def get_approval_history(
    db: AsyncSession,
    limit: int = 50,
) -> list[Approval]:
    """
    Get resolved approval history.

    Args:
        db: Async SQLAlchemy session
        limit: Maximum number of records to return

    Returns:
        List of resolved Approval objects
    """
    result = await db.execute(
        select(Approval)
        .where(Approval.status.in_(["approved", "denied", "timed_out"]))
        .order_by(Approval.resolved_at.desc())
        .limit(limit)
    )
    return list(result.scalars().all())
