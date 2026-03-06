"""
Hook routers for AgentGate.

Handles all Claude Code lifecycle events:
- PreToolUse
- SessionStart
- PermissionRequest
- UserPromptSubmit
- PostToolUse
- Stop
- SessionEnd
- WorktreeCreate
- ConfigChange
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from server.core.auth import verify_auth
from server.core.audit_logger import (
    log_hook_event,
    create_or_update_session,
    increment_session_counters,
    end_session,
    create_approval,
    resolve_approval as resolve_approval_db,
    get_pending_approval,
)
from server.core.database import get_db
from server.core.escalation_engine import get_escalation_engine
from server.core.policy_engine import get_policy_engine, PolicyAction
from server.core.sse_broadcaster import get_broadcaster
from server.models.responses import (
    PreToolUseResponse,
    PermissionDecisionOutput,
    SessionStartResponse,
    SessionStartOutput,
    PermissionRequestResponse,
    PermissionRequestOutput,
    PermissionRequestDecision,
    UserPromptSubmitResponse,
    UserPromptSubmitOutput,
    PostToolUseResponse,
    PostToolUseOutput,
    StopResponse,
    SessionEndResponse,
    GenericHookResponse,
)
from server.models import (
    PreToolUsePayload,
    SessionStartPayload,
    PermissionRequestPayload,
    UserPromptSubmitPayload,
    PostToolUsePayload,
    StopPayload,
    SessionEndPayload,
    WorktreeCreatePayload,
    ConfigChangePayload,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/pre-tool-use")
async def pre_tool_use(
    payload: PreToolUsePayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> PreToolUseResponse:
    """
    Handle PreToolUse hook event.

    Claude Code calls this before executing any tool.
    Policy engine evaluates the request and returns allow/deny/escalate.
    """
    logger.info("PreToolUse: %s session=%s", payload.tool_name, payload.session_id)

    # Ensure session exists
    await create_or_update_session(
        db,
        session_id=payload.session_id,
        cwd=payload.cwd,
    )

    # Evaluate policy
    policy_engine = get_policy_engine()
    decision = policy_engine.evaluate(
        event_type="PreToolUse",
        tool_name=payload.tool_name,
        tool_input=payload.tool_input.model_dump(mode="json"),
        session_id=payload.session_id,
    )

    # Determine severity based on decision
    severity = "info"
    if decision.action == PolicyAction.DENY:
        severity = "high"
    elif decision.action == PolicyAction.ESCALATE:
        severity = "critical"

    # Log the event
    event_id = await log_hook_event(
        db=db,
        session_id=payload.session_id,
        hook_event_name="PreToolUse",
        decision=decision.action.value,
        decision_reason=decision.reason,
        tool_name=payload.tool_name,
        tool_input=payload.tool_input.model_dump(mode="json"),
        raw_payload=payload.model_dump(mode="json"),
        policy_id=decision.policy_id,
        cwd=payload.cwd,
        agent_id=payload.agent_id,
        agent_type=payload.agent_type,
        severity=severity,
    )

    # Broadcast to SSE
    broadcaster = get_broadcaster()
    await broadcaster.publish_event({
        "session_id": payload.session_id,
        "tool_name": payload.tool_name,
        "decision": decision.action.value,
        "policy_id": decision.policy_id,
        "event_id": event_id,
    })

    # Handle escalate action - create approval request
    if decision.action == PolicyAction.ESCALATE:
        approval_id = await create_approval(
            db=db,
            event_id=event_id,
            payload=payload.model_dump(mode="json"),
            policy_id=decision.policy_id,
            policy_reason=decision.reason,
            timeout_seconds=300,
        )

        # Create escalation and wait for resolution
        escalation = get_escalation_engine()
        await escalation.create_escalation(
            event_id=event_id,
            approval_id=approval_id,
            event_type="PreToolUse",
            tool_name=payload.tool_name,
            input_preview=str(payload.tool_input.model_dump(mode="json"))[:200],
            policy_reason=decision.reason,
            session_id=payload.session_id,
        )

        # Broadcast to approvals channel
        await broadcaster.publish_approval_pending({
            "id": approval_id,
            "event_id": event_id,
            "event_type": "PreToolUse",
            "tool_name": payload.tool_name,
            "input_preview": str(payload.tool_input.model_dump(mode="json"))[:200],
            "reason": decision.reason,
            "session_id": payload.session_id,
        })

        # Wait for human decision
        approved = await escalation.wait_for_approval(approval_id)

        if approved:
            decision.action = PolicyAction.ALLOW
            decision.reason = "Approved by human"
        else:
            decision.action = PolicyAction.DENY
            decision.reason = "Denied by human"

        # Update approval record
        await resolve_approval_db(
            db=db,
            approval_id=approval_id,
            status="approved" if approved else "denied",
            resolved_by="human",
        )

        # Broadcast resolution
        await broadcaster.publish_approval_resolved({
            "id": approval_id,
            "status": "approved" if approved else "denied",
            "resolver": "human",
        })

    # Increment session counters
    await increment_session_counters(
        db,
        payload.session_id,
        blocked=(decision.action == PolicyAction.DENY),
        escalated=(decision.action == PolicyAction.ESCALATE),
    )

    # Build response
    permission_decision = "allow" if decision.action == PolicyAction.ALLOW else "deny"

    return PreToolUseResponse(
        hookSpecificOutput=PermissionDecisionOutput(
            hookEventName="PreToolUse",
            permissionDecision=permission_decision,
            permissionDecisionReason=decision.reason,
        )
    )


@router.post("/session-start")
async def session_start(
    payload: SessionStartPayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> SessionStartResponse:
    """
    Handle SessionStart hook event.

    Claude Code calls this when starting a new session.
    Returns additional context to inject into the session.
    """
    logger.info("SessionStart: session=%s", payload.session_id)

    # Create session record
    await create_or_update_session(
        db,
        session_id=payload.session_id,
        cwd=payload.cwd,
        model=payload.model,
        source=payload.source,
    )

    # Log the event
    event_id = await log_hook_event(
        db=db,
        session_id=payload.session_id,
        hook_event_name="SessionStart",
        decision="allow",
        raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd,
        agent_id=payload.agent_id,
        agent_type=payload.agent_type,
    )

    # Broadcast to SSE
    broadcaster = get_broadcaster()
    await broadcaster.publish_event({
        "session_id": payload.session_id,
        "decision": "allow",
        "event_id": event_id,
    })

    # Build additional context
    from server.core.context_injector import get_context_injector

    context_injector = get_context_injector()
    additional_context = await context_injector.get_context_async(
        db=db,
        cwd=payload.cwd,
        session_id=payload.session_id,
        source=payload.source,
    )

    return SessionStartResponse(
        hookSpecificOutput=SessionStartOutput(
            hookEventName="SessionStart",
            additionalContext=additional_context,
        )
    )


@router.post("/permission-request")
async def permission_request(
    payload: PermissionRequestPayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> PermissionRequestResponse:
    """
    Handle PermissionRequest hook event.

    Claude Code calls this when requesting elevated permissions.
    Escalates to human for approval.
    """
    logger.info("PermissionRequest: %s session=%s", payload.tool_name, payload.session_id)

    # Log the event
    event_id = await log_hook_event(
        db=db,
        session_id=payload.session_id,
        hook_event_name="PermissionRequest",
        decision="hold",
        tool_name=payload.tool_name,
        tool_input=payload.tool_input.model_dump(mode="json") if payload.tool_input else None,
        raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd,
        agent_id=payload.agent_id,
        agent_type=payload.agent_type,
        severity="high",
    )

    # Create approval request
    approval_id = await create_approval(
        db=db,
        event_id=event_id,
        payload=payload.model_dump(mode="json"),
        policy_id="permission_request",
        policy_reason="Elevated permission requested",
        timeout_seconds=300,
    )

    # Create escalation and wait
    escalation = get_escalation_engine()
    await escalation.create_escalation(
        event_id=event_id,
        approval_id=approval_id,
        event_type="PermissionRequest",
        tool_name=payload.tool_name,
        input_preview=str(payload.tool_input.model_dump(mode="json"))[:200] if payload.tool_input else "",
        policy_reason="Elevated permission requested",
        session_id=payload.session_id,
    )

    # Broadcast to approvals
    broadcaster = get_broadcaster()
    await broadcaster.publish_approval_pending({
        "id": approval_id,
        "event_id": event_id,
        "event_type": "PermissionRequest",
        "tool_name": payload.tool_name,
        "reason": "Elevated permission requested",
        "session_id": payload.session_id,
    })

    approved = await escalation.wait_for_approval(approval_id)

    # Update approval record
    await resolve_approval_db(
        db=db,
        approval_id=approval_id,
        status="approved" if approved else "denied",
        resolved_by="human",
    )

    # Broadcast resolution
    await broadcaster.publish_approval_resolved({
        "id": approval_id,
        "status": "approved" if approved else "denied",
        "resolver": "human",
    })

    behavior = "allow" if approved else "deny"

    return PermissionRequestResponse(
        hookSpecificOutput=PermissionRequestOutput(
            hookEventName="PermissionRequest",
            decision=PermissionRequestDecision(
                behavior=behavior,
                reason="Approved by human" if approved else "Denied by human",
            ),
        )
    )


@router.post("/user-prompt-submit")
async def user_prompt_submit(
    payload: UserPromptSubmitPayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> UserPromptSubmitResponse:
    """
    Handle UserPromptSubmit hook event.

    Claude Code calls this when user submits a prompt.
    Currently passthrough with optional context injection.
    """
    logger.info("UserPromptSubmit: session=%s", payload.session_id)

    # Log the event
    event_id = await log_hook_event(
        db=db,
        session_id=payload.session_id,
        hook_event_name="UserPromptSubmit",
        decision="allow",
        raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd,
        agent_id=payload.agent_id,
        agent_type=payload.agent_type,
    )

    # Broadcast to SSE
    broadcaster = get_broadcaster()
    await broadcaster.publish_event({
        "session_id": payload.session_id,
        "decision": "allow",
        "event_id": event_id,
    })

    return UserPromptSubmitResponse(
        hookSpecificOutput=UserPromptSubmitOutput(
            hookEventName="UserPromptSubmit",
            additionalContext="",
        )
    )


@router.post("/post-tool-use")
async def post_tool_use(
    payload: PostToolUsePayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> PostToolUseResponse:
    """
    Handle PostToolUse hook event.

    Claude Code calls this after tool execution completes.
    Logs the result for audit trail.
    """
    logger.info("PostToolUse: %s session=%s success=%s", payload.tool_name, payload.session_id, payload.success)

    # Log the event
    event_id = await log_hook_event(
        db=db,
        session_id=payload.session_id,
        hook_event_name="PostToolUse",
        decision="allow",
        tool_name=payload.tool_name,
        tool_input=payload.tool_input.model_dump(mode="json") if payload.tool_input else None,
        raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd,
        agent_id=payload.agent_id,
        agent_type=payload.agent_type,
    )

    # Broadcast to SSE
    broadcaster = get_broadcaster()
    await broadcaster.publish_event({
        "session_id": payload.session_id,
        "tool_name": payload.tool_name,
        "decision": "allow",
        "success": payload.success,
        "event_id": event_id,
    })

    return PostToolUseResponse(
        hookSpecificOutput=PostToolUseOutput(
            hookEventName="PostToolUse",
        )
    )


@router.post("/stop")
async def stop_hook(
    payload: StopPayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> StopResponse:
    """
    Handle Stop hook event.

    Claude Code calls this when stopping a session.
    Logs the final state.
    """
    logger.info("Stop: session=%s reason=%s", payload.session_id, payload.reason)

    # Log the event
    event_id = await log_hook_event(
        db=db,
        session_id=payload.session_id,
        hook_event_name="Stop",
        decision="allow",
        decision_reason=payload.reason or "User requested stop",
        raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd,
        agent_id=payload.agent_id,
        agent_type=payload.agent_type,
    )

    # Broadcast to SSE
    broadcaster = get_broadcaster()
    await broadcaster.publish_event({
        "session_id": payload.session_id,
        "decision": "allow",
        "event_id": event_id,
    })

    return StopResponse()


@router.post("/session-end")
async def session_end_hook(
    payload: SessionEndPayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> SessionEndResponse:
    """
    Handle SessionEnd hook event.

    Claude Code calls this when session ends.
    Closes the session record.
    """
    logger.info("SessionEnd: session=%s reason=%s", payload.session_id, payload.reason)

    # End the session
    await end_session(
        db=db,
        session_id=payload.session_id,
        end_reason=payload.reason,
    )

    # Log the event
    event_id = await log_hook_event(
        db=db,
        session_id=payload.session_id,
        hook_event_name="SessionEnd",
        decision="allow",
        decision_reason=payload.reason or "Session completed",
        raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd,
        agent_id=payload.agent_id,
        agent_type=payload.agent_type,
    )

    # Broadcast to SSE
    broadcaster = get_broadcaster()
    await broadcaster.publish_event({
        "session_id": payload.session_id,
        "decision": "allow",
        "event_id": event_id,
    })

    return SessionEndResponse()


@router.post("/worktree-create")
async def worktree_create(
    payload: WorktreeCreatePayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> GenericHookResponse:
    """
    Handle WorktreeCreate hook event.

    Claude Code calls this when creating a git worktree.
    Currently passthrough with logging.
    """
    logger.info("WorktreeCreate: session=%s branch=%s", payload.session_id, payload.branch)

    # Log the event
    event_id = await log_hook_event(
        db=db,
        session_id=payload.session_id,
        hook_event_name="WorktreeCreate",
        decision="allow",
        raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd,
        agent_id=payload.agent_id,
        agent_type=payload.agent_type,
    )

    # Broadcast to SSE
    broadcaster = get_broadcaster()
    await broadcaster.publish_event({
        "session_id": payload.session_id,
        "decision": "allow",
        "event_id": event_id,
    })

    return GenericHookResponse()


@router.post("/config-change")
async def config_change(
    payload: ConfigChangePayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> GenericHookResponse:
    """
    Handle ConfigChange hook event.

    Claude Code calls this when configuration changes.
    Logs the change for audit trail.
    """
    logger.info("ConfigChange: session=%s path=%s", payload.session_id, payload.config_path)

    # Log the event
    event_id = await log_hook_event(
        db=db,
        session_id=payload.session_id,
        hook_event_name="ConfigChange",
        decision="allow",
        raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd,
        agent_id=payload.agent_id,
        agent_type=payload.agent_type,
        severity="medium",
    )

    # Broadcast to SSE
    broadcaster = get_broadcaster()
    await broadcaster.publish_event({
        "session_id": payload.session_id,
        "decision": "allow",
        "event_id": event_id,
    })

    return GenericHookResponse()
