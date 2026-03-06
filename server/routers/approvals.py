"""
Approvals router for AgentGate.
"""

import logging
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from server.core.auth import verify_auth
from server.core.database import get_db
from server.core.escalation_engine import get_escalation_engine

logger = logging.getLogger(__name__)

router = APIRouter()


class ApprovalItem(BaseModel):
    id: str
    event_id: str
    status: str
    event_type: Optional[str]
    tool_name: Optional[str]
    input_preview: Optional[str]
    policy_reason: Optional[str]
    session_id: Optional[str]
    created_at: str


class ApprovalsListResponse(BaseModel):
    approvals: list[ApprovalItem]


class ResolveRequest(BaseModel):
    decision: str
    resolver: Optional[str] = "dashboard"


class ResolveResponse(BaseModel):
    success: bool
    message: str


@router.get("", response_model=ApprovalsListResponse)
async def list_approvals(
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> ApprovalsListResponse:
    """List all pending approvals."""
    result = await db.execute(
        text("""
            SELECT a.id, a.event_id, a.status, h.hook_event_name as event_type,
                   h.tool_name, a.payload, a.policy_reason, h.session_id, a.created_at
            FROM approvals a
            LEFT JOIN hook_events h ON a.event_id = h.id
            WHERE a.status = 'pending'
            ORDER BY a.created_at ASC
        """),
    )

    rows = result.fetchall()
    approvals = []

    for row in rows:
        payload = row.payload or {}
        if isinstance(payload, str):
            payload = json.loads(payload)

        input_preview = None
        tool_input = payload.get("tool_input", {})
        if isinstance(tool_input, dict):
            input_preview = str(tool_input.get("command", ""))[:100]
            if not input_preview:
                input_preview = str(tool_input.get("file_path", ""))[:100]

        approvals.append(ApprovalItem(
            id=str(row.id), event_id=str(row.event_id) if row.event_id else None,
            status=row.status, event_type=row.event_type, tool_name=row.tool_name,
            input_preview=input_preview, policy_reason=row.policy_reason,
            session_id=row.session_id,
            created_at=row.created_at.isoformat() if row.created_at else None,
        ))

    return ApprovalsListResponse(approvals=approvals)


@router.get("/history", response_model=ApprovalsListResponse)
async def approvals_history(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> ApprovalsListResponse:
    """List resolved approvals (history)."""
    result = await db.execute(
        text("""
            SELECT a.id, a.event_id, a.status, h.hook_event_name as event_type,
                   h.tool_name, a.payload, a.policy_reason, h.session_id, a.created_at
            FROM approvals a
            LEFT JOIN hook_events h ON a.event_id = h.id
            WHERE a.status IN ('approved', 'denied', 'timed_out')
            ORDER BY a.resolved_at DESC NULLS LAST, a.created_at DESC
            LIMIT :limit
        """),
        {"limit": limit},
    )

    rows = result.fetchall()
    approvals = []

    for row in rows:
        payload = row.payload or {}
        if isinstance(payload, str):
            payload = json.loads(payload)

        input_preview = None
        tool_input = payload.get("tool_input", {})
        if isinstance(tool_input, dict):
            input_preview = str(tool_input.get("command", ""))[:100]

        approvals.append(ApprovalItem(
            id=str(row.id), event_id=str(row.event_id) if row.event_id else None,
            status=row.status, event_type=row.event_type, tool_name=row.tool_name,
            input_preview=input_preview, policy_reason=row.policy_reason,
            session_id=row.session_id,
            created_at=row.created_at.isoformat() if row.created_at else None,
        ))

    return ApprovalsListResponse(approvals=approvals)


@router.post("/{approval_id}/resolve", response_model=ResolveResponse)
async def resolve_approval(
    approval_id: str,
    request: ResolveRequest,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> ResolveResponse:
    """Resolve a pending approval."""
    if request.decision not in ("approved", "denied"):
        raise HTTPException(status_code=400, detail="Invalid decision")

    result = await db.execute(
        text("SELECT status FROM approvals WHERE id = :id"),
        {"id": approval_id},
    )
    row = result.first()

    if row is None:
        raise HTTPException(status_code=404, detail="Approval not found")

    if row.status != "pending":
        raise HTTPException(status_code=400, detail=f"Approval is already {row.status}")

    approved = request.decision == "approved"
    escalation = get_escalation_engine()
    success = await escalation.resolve_approval(
        approval_id=approval_id, approved=approved, resolver=request.resolver or "dashboard",
    )

    if not success:
        raise HTTPException(status_code=500, detail="Failed to resolve approval")

    await db.execute(
        text("UPDATE approvals SET status = :status, resolved_at = NOW(), resolved_by = :resolver WHERE id = :id"),
        {"status": request.decision, "resolver": request.resolver or "dashboard", "id": approval_id},
    )

    logger.info(f"Approval {approval_id} resolved: {request.decision}")
    return ResolveResponse(success=True, message=f"Approval {request.decision}")
