"""
SQLAlchemy ORM models for AgentGate database tables.

These models provide type-safe database access for:
- hook_events: Immutable audit log of all CC events
- sessions: CC session tracking
- approvals: Human-in-the-loop approval queue
- policy_changes: Audit trail for policy modifications
- project_context: Project-specific context injection
"""

from datetime import datetime, timezone
from typing import Optional, List, Any
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Float,
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import relationship, Mapped, mapped_column

from server.core.database import Base


class HookEvent(Base):
    """
    Immutable audit log of every hook event from Claude Code.

    Each row represents one lifecycle event (PreToolUse, SessionStart, etc.)
    with the policy decision and full payload for compliance/replay.
    """

    __tablename__ = "hook_events"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    session_id: Mapped[str] = mapped_column(
        String,
        nullable=False,
        index=True,
    )
    agent_id: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    agent_type: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    hook_event_name: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )
    tool_name: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    tool_input: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
    )
    raw_payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )
    policy_id: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    decision: Mapped[str] = mapped_column(
        String,
        nullable=False,
        index=True,
    )
    decision_reason: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    rewritten_input: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
    )
    cwd: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    permission_mode: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    transcript_path: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    resolved_by: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    tags: Mapped[Optional[list[str]]] = mapped_column(
        ARRAY(String),
        nullable=True,
    )
    severity: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )

    # Relationships
    session: Mapped[Optional["Session"]] = relationship(
        "Session",
        back_populates="events",
        foreign_keys=[session_id],
        primaryjoin="HookEvent.session_id == Session.id",
    )
    approval: Mapped[Optional["Approval"]] = relationship(
        "Approval",
        back_populates="event",
        uselist=False,
        foreign_keys="Approval.event_id",
        primaryjoin="HookEvent.id == Approval.event_id",
    )

    __table_args__ = (
        Index("idx_events_session", "session_id"),
        Index("idx_events_created", "created_at", postgresql_using="DESC"),
        Index("idx_events_decision", "decision"),
        Index(
            "idx_events_severity",
            "severity",
            postgresql_where="severity IS NOT NULL AND severity != 'info'",
        ),
    )

    def __repr__(self) -> str:
        return f"<HookEvent {self.id} session={self.session_id} decision={self.decision}>"


class Session(Base):
    """
    Claude Code session tracking.

    One row per CC session, tracking lifecycle from SessionStart to SessionEnd.
    """

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    ended_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    end_reason: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    cwd: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    model: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    permission_mode: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    total_events: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )
    blocked_events: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )
    escalated_events: Mapped[int] = mapped_column(
        Integer,
        default=0,
    )
    summary: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    source: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )

    # Relationships
    events: Mapped[List["HookEvent"]] = relationship(
        "HookEvent",
        back_populates="session",
        foreign_keys="HookEvent.session_id",
        primaryjoin="Session.id == HookEvent.session_id",
    )

    __table_args__ = (
        Index("idx_sessions_started", "started_at", postgresql_using="DESC"),
        Index("idx_sessions_cwd", "cwd"),
        Index(
            "idx_sessions_active",
            "ended_at",
            postgresql_where="ended_at IS NULL",
        ),
    )

    def __repr__(self) -> str:
        status = "active" if self.ended_at is None else "ended"
        return f"<Session {self.id} {status}>"


class Approval(Base):
    """
    Human-in-the-loop approval queue.

    Created when policy decision is "escalate".
    Resolved when human clicks Approve/Deny in dashboard.
    """

    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    event_id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        ForeignKey("hook_events.id", ondelete="CASCADE"),
        nullable=False,
    )
    policy_id: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String,
        default="pending",
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    resolved_by: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    decision_override: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
    )
    notify_sent: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )
    notify_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
    )
    policy_reason: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # Relationships
    event: Mapped["HookEvent"] = relationship(
        "HookEvent",
        back_populates="approval",
        foreign_keys=[event_id],
        primaryjoin="Approval.event_id == HookEvent.id",
    )

    __table_args__ = (
        Index(
            "idx_approvals_status",
            "status",
            postgresql_where="status = 'pending'",
        ),
        Index(
            "idx_approvals_expiry",
            "expires_at",
            postgresql_where="status = 'pending'",
        ),
    )

    def __repr__(self) -> str:
        return f"<Approval {self.id} status={self.status}>"


class PolicyChange(Base):
    """
    Audit trail for policy.yaml modifications.

    Each row captures a policy change with SHA256 hashes and unified diff.
    """

    __tablename__ = "policy_changes"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    changed_by: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    old_hash: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    new_hash: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )
    old_rule_count: Mapped[Optional[int]] = mapped_column(
        Integer,
        nullable=True,
    )
    new_rule_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    diff: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    def __repr__(self) -> str:
        return f"<PolicyChange {self.id} rules={self.new_rule_count}>"


class ProjectContext(Base):
    """
    Project-specific context for SessionStart injection.

    Each row defines context for projects matching cwd_pattern.
    """

    __tablename__ = "project_context"

    id: Mapped[str] = mapped_column(
        UUID(as_uuid=False),
        primary_key=True,
        default=lambda: str(uuid4()),
    )
    cwd_pattern: Mapped[str] = mapped_column(
        String,
        nullable=False,
    )
    project_name: Mapped[Optional[str]] = mapped_column(
        String,
        nullable=True,
    )
    additional_rules: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    sprint_context: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self) -> str:
        status = "active" if self.active else "inactive"
        return f"<ProjectContext {self.project_name} {status}>"
