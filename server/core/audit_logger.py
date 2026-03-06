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
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


def compute_payload_hash(payload: dict[str, Any]) -> str:
    """
    Compute SHA-256 hash of a hook payload for deduplication.

    Args:
        payload: Raw hook payload dictionary

    Returns:
        Hex-encoded SHA-256 hash string
    """
    # Normalize JSON for consistent hashing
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

    Returns:
        Event ID (UUID string) that was logged
    """
    event_id = str(uuid4())

    # Use raw SQL for maximum compatibility
    await db.execute(
        text("""
            INSERT INTO hook_events (
                id, session_id, agent_id, agent_type, hook_event_name,
                tool_name, tool_input, raw_payload, policy_id, decision,
                decision_reason, rewritten_input, cwd, permission_mode, created_at
            ) VALUES (
                :id, :session_id, :agent_id, :agent_type, :hook_event_name,
                :tool_name, :tool_input, :raw_payload, :policy_id, :decision,
                :decision_reason, :rewritten_input, :cwd, :permission_mode, :created_at
            )
        """),
        {
            "id": event_id,
            "session_id": session_id,
            "agent_id": agent_id,
            "agent_type": agent_type,
            "hook_event_name": hook_event_name,
            "tool_name": tool_name,
            "tool_input": json.dumps(tool_input) if tool_input else None,
            "raw_payload": json.dumps(raw_payload) if raw_payload else None,
            "policy_id": policy_id,
            "decision": decision,
            "decision_reason": decision_reason,
            "rewritten_input": json.dumps(rewritten_input) if rewritten_input else None,
            "cwd": cwd,
            "permission_mode": permission_mode,
            "created_at": datetime.now(timezone.utc),
        },
    )

    logger.info(
        f"Audit log: {hook_event_name} session={session_id} decision={decision}"
    )

    return event_id


async def create_or_update_session(
    db: AsyncSession,
    session_id: str,
    cwd: str,
    model: Optional[str] = None,
    started_at: Optional[datetime] = None,
) -> None:
    """
    Create a new session record or update existing one.

    Args:
        db: Async SQLAlchemy session
        session_id: Claude Code session identifier
        cwd: Current working directory
        model: Model name if known
        started_at: Session start time (defaults to now)
    """
    await db.execute(
        text("""
            INSERT INTO sessions (id, cwd, model, started_at, total_events, blocked_events)
            VALUES (:id, :cwd, :model, :started_at, 0, 0)
            ON CONFLICT (id) DO NOTHING
        """),
        {
            "id": session_id,
            "cwd": cwd,
            "model": model,
            "started_at": started_at or datetime.now(timezone.utc),
        },
    )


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
        text("""
            UPDATE sessions
            SET ended_at = :ended_at, end_reason = :end_reason
            WHERE id = :session_id
        """),
        {
            "session_id": session_id,
            "ended_at": datetime.now(timezone.utc),
            "end_reason": end_reason,
        },
    )


async def increment_session_counters(
    db: AsyncSession,
    session_id: str,
    blocked: bool = False,
) -> None:
    """
    Increment event counters for a session.

    Args:
        db: Async SQLAlchemy session
        session_id: Claude Code session identifier
        blocked: Whether the event was blocked
    """
    if blocked:
        await db.execute(
            text("""
                UPDATE sessions
                SET total_events = total_events + 1, blocked_events = blocked_events + 1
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
