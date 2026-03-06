"""
Approvals router for AgentGate.

Handles human-in-the-loop approval management:
- List pending approvals
- View approval history
- Resolve approvals (approve/deny/edit)
"""

import logging
import json
from typing import Optional, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from server.core.auth import verify_auth
from server.core.database import get_db
from server.core.escalation_engine import get_escalation_engine
from server.core.sse_broadcaster import get_broadcaster
from server.core.audit_logger import (
    get_pending_approvals,
    get_approval_history,
    resolve_approval as resolve_approval_db,
    get_pending_approval,
)
from server.models.db import Approval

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
    expires_at: Optional[str]


class ApprovalsListResponse(BaseModel):
    approvals: list[ApprovalItem]


class ResolveRequest(BaseModel):
    decision: str  # "approved" or "denied"
    resolver: Optional[str] = "dashboard"
    modified_input: Optional[dict[str, Any]] = None  # For "edit and approve"
    note: Optional[str] = None


class ResolveResponse(BaseModel):
    success: bool
    message: str


@router.get("", response_model=ApprovalsListResponse)
async def list_approvals(
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> ApprovalsListResponse:
    """
    List all pending approvals.

    Returns approvals that are waiting for human decision.
    CC sessions are blocked holding HTTP connections until these are resolved.
    """
    approvals = await get_pending_approvals(db)

    items = []
    for approval in approvals:
        payload = approval.payload or {}
        if isinstance(payload, str):
            payload = json.loads(payload)

        # Extract input preview from payload
        input_preview = None
        tool_input = payload.get("tool_input", {})
        if isinstance(tool_input, dict):
            input_preview = str(tool_input.get("command", ""))[:200]
            if not input_preview:
                input_preview = str(tool_input.get("file_path", ""))[:200]

        # Determine event type from payload
        event_type = payload.get("hook_event_name", "Unknown")

        items.append(ApprovalItem(
            id=str(approval.id),
            event_id=str(approval.event_id) if approval.event_id else None,
            status=approval.status,
            event_type=event_type,
            tool_name=payload.get("tool_name"),
            input_preview=input_preview,
            policy_reason=approval.policy_reason,
            session_id=payload.get("session_id"),
            created_at=approval.created_at.isoformat() if approval.created_at else None,
            expires_at=approval.expires_at.isoformat() if approval.expires_at else None,
        ))

    return ApprovalsListResponse(approvals=items)


@router.get("/history", response_model=ApprovalsListResponse)
async def approvals_history(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> ApprovalsListResponse:
    """
    List resolved approvals (history).

    Shows approved, denied, and timed_out approvals.
    """
    approvals = await get_approval_history(db, limit=limit)

    items = []
    for approval in approvals:
        payload = approval.payload or {}
        if isinstance(payload, str):
            payload = json.loads(payload)

        input_preview = None
        tool_input = payload.get("tool_input", {})
        if isinstance(tool_input, dict):
            input_preview = str(tool_input.get("command", ""))[:200]

        event_type = payload.get("hook_event_name", "Unknown")

        items.append(ApprovalItem(
            id=str(approval.id),
            event_id=str(approval.event_id) if approval.event_id else None,
            status=approval.status,
            event_type=event_type,
            tool_name=payload.get("tool_name"),
            input_preview=input_preview,
            policy_reason=approval.policy_reason,
            session_id=payload.get("session_id"),
            created_at=approval.created_at.isoformat() if approval.created_at else None,
        ))

    return ApprovalsListResponse(approvals=items)


@router.get("/{approval_id}", response_model=ApprovalItem)
async def get_approval(
    approval_id: str,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> ApprovalItem:
    """
    Get a single approval by ID.

    Returns full details including payload and policy context.
    """
    approval = await get_pending_approval(db, approval_id)

    if approval is None:
        # Try history
        history = await get_approval_history(db, limit=1)
        for item in history:
            if item.id == approval_id:
                payload = item.payload or {}
                if isinstance(payload, str):
                    payload = json.loads(payload)
                input_preview = None
                tool_input = payload.get("tool_input", {})
                if isinstance(tool_input, dict):
                    input_preview = str(tool_input.get("command", ""))[:200]
                return ApprovalItem(
                    id=str(item.id),
                    event_id=str(item.event_id) if item.event_id else None,
                    status=item.status,
                    event_type=payload.get("hook_event_name", "Unknown"),
                    tool_name=payload.get("tool_name"),
                    input_preview=input_preview,
                    policy_reason=item.policy_reason,
                    session_id=payload.get("session_id"),
                    created_at=item.created_at.isoformat() if item.created_at else None,
                )
        raise HTTPException(status_code=404, detail="Approval not found")

    payload = approval.payload or {}
    if isinstance(payload, str):
        payload = json.loads(payload)

    input_preview = None
    tool_input = payload.get("tool_input", {})
    if isinstance(tool_input, dict):
        input_preview = str(tool_input.get("command", ""))[:200]

    return ApprovalItem(
        id=str(approval.id),
        event_id=str(approval.event_id) if approval.event_id else None,
        status=approval.status,
        event_type=payload.get("hook_event_name", "Unknown"),
        tool_name=payload.get("tool_name"),
        input_preview=input_preview,
        policy_reason=approval.policy_reason,
        session_id=payload.get("session_id"),
        created_at=approval.created_at.isoformat() if approval.created_at else None,
        expires_at=approval.expires_at.isoformat() if approval.expires_at else None,
    )


@router.post("/{approval_id}/resolve", response_model=ResolveResponse)
async def resolve_approval(
    approval_id: str,
    request: ResolveRequest,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> ResolveResponse:
    """
    Resolve a pending approval.

    Called when human clicks Approve or Deny in dashboard.
    Unblocks the waiting CC session via asyncio.Future.

    For "edit and approve", pass modified_input to rewrite the tool input.
    """
    if request.decision not in ("approved", "denied"):
        raise HTTPException(status_code=400, detail="Invalid decision")

    # Check approval exists and is pending
    approval = await get_pending_approval(db, approval_id)
    if approval is None:
        history = await get_approval_history(db, limit=1)
        for item in history:
            if item.id == approval_id:
                raise HTTPException(
                    status_code=400,
                    detail=f"Approval is already {item.status}",
                )
        raise HTTPException(status_code=404, detail="Approval not found")

    # Resolve via escalation engine (unblocks waiting CC)
    approved = request.decision == "approved"
    escalation = get_escalation_engine()
    success = await escalation.resolve_approval(
        approval_id=approval_id,
        approved=approved,
        resolver=request.resolver or "dashboard",
    )

    if not success:
        raise HTTPException(status_code=500, detail="Failed to resolve approval")

    # Update database
    await resolve_approval_db(
        db=db,
        approval_id=approval_id,
        status=request.decision,
        resolved_by=request.resolver or "dashboard",
        decision_override=request.modified_input,
    )

    # Broadcast resolution via SSE
    broadcaster = get_broadcaster()
    await broadcaster.publish_approval_resolved({
        "id": approval_id,
        "status": request.decision,
        "resolver": request.resolver or "dashboard",
    })

    logger.info("Approval %s resolved: %s by %s", approval_id, request.decision, request.resolver)

    response_msg = f"Approval {request.decision}"
    if request.modified_input and request.decision == "approved":
        response_msg += " with modified input"
    if request.note:
        response_msg += f" - {request.note}"

    return ResolveResponse(success=True, message=response_msg)


@router.delete("/{approval_id}", response_model=ResolveResponse)
async def cancel_approval(
    approval_id: str,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> ResolveResponse:
    """
    Cancel a pending approval (admin only).

    Forces denial without notifying the escalation engine.
    Use only for cleanup of stale approvals.
    """
    approval = await get_pending_approval(db, approval_id)
    if approval is None:
        raise HTTPException(status_code=404, detail="Approval not found")

    # Mark as denied without unblocking (CC already timed out)
    await resolve_approval_db(
        db=db,
        approval_id=approval_id,
        status="timed_out",
        resolved_by="admin",
    )

    # Broadcast resolution
    broadcaster = get_broadcaster()
    await broadcaster.publish_approval_resolved({
        "id": approval_id,
        "status": "timed_out",
        "resolver": "admin",
    })

    logger.info("Approval %s cancelled by admin", approval_id)
    return ResolveResponse(success=True, message="Approval cancelled")
