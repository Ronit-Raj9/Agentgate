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
)
from server.core.database import get_db
from server.core.escalation_engine import get_escalation_engine
from server.core.policy_engine import get_policy_engine, PolicyAction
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
    """Handle PreToolUse hook event."""
    logger.info(f"PreToolUse: {payload.tool_name} session={payload.session_id}")

    await create_or_update_session(db, session_id=payload.session_id, cwd=payload.cwd)

    policy_engine = get_policy_engine()
    decision = policy_engine.evaluate(
        event_type="PreToolUse",
        tool_name=payload.tool_name,
        tool_input=payload.tool_input.model_dump(mode="json"),
        session_id=payload.session_id,
    )

    await log_hook_event(
        db=db, session_id=payload.session_id, hook_event_name="PreToolUse",
        decision=decision.action.value, decision_reason=decision.reason,
        tool_name=payload.tool_name,
        tool_input=payload.tool_input.model_dump(mode="json"),
        raw_payload=payload.model_dump(mode="json"),
        policy_id=decision.policy_id, cwd=payload.cwd,
        agent_id=payload.agent_id, agent_type=payload.agent_type,
    )

    if decision.action == PolicyAction.ESCALATE:
        from sqlalchemy import text
        from uuid import uuid4

        approval_id = str(uuid4())
        event_id = str(uuid4())

        await db.execute(
            text("""
                INSERT INTO approvals (id, event_id, status, payload, policy_id, policy_reason)
                VALUES (:id, :event_id, 'pending', :payload, :policy_id, :policy_reason)
            """),
            {"id": approval_id, "event_id": event_id, "payload": payload.model_dump(mode="json"),
             "policy_id": decision.policy_id, "policy_reason": decision.reason},
        )

        escalation = get_escalation_engine()
        await escalation.create_escalation(
            event_id=event_id, approval_id=approval_id, event_type="PreToolUse",
            tool_name=payload.tool_name,
            input_preview=str(payload.tool_input.model_dump(mode="json"))[:200],
            policy_reason=decision.reason, session_id=payload.session_id,
        )

        approved = await escalation.wait_for_approval(approval_id)

        if approved:
            decision.action = PolicyAction.ALLOW
            decision.reason = "Approved by human"
        else:
            decision.action = PolicyAction.DENY
            decision.reason = "Denied by human"

        await db.execute(
            text("UPDATE approvals SET status = :status, resolved_at = NOW() WHERE id = :approval_id"),
            {"status": "approved" if approved else "denied", "approval_id": approval_id},
        )

    await increment_session_counters(db, payload.session_id, blocked=(decision.action == PolicyAction.DENY))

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
    """Handle SessionStart hook event."""
    logger.info(f"SessionStart: session={payload.session_id}")

    await create_or_update_session(db, session_id=payload.session_id, cwd=payload.cwd, model=payload.model)

    await log_hook_event(
        db=db, session_id=payload.session_id, hook_event_name="SessionStart",
        decision="allow", raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd, agent_id=payload.agent_id, agent_type=payload.agent_type,
    )

    from server.core.context_injector import get_context_injector
    context_injector = get_context_injector()
    additional_context = context_injector.get_context()

    return SessionStartResponse(
        hookSpecificOutput=SessionStartOutput(
            hookEventName="SessionStart", additionalContext=additional_context,
        )
    )


@router.post("/permission-request")
async def permission_request(
    payload: PermissionRequestPayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> PermissionRequestResponse:
    """Handle PermissionRequest hook event."""
    logger.info(f"PermissionRequest: {payload.tool_name} session={payload.session_id}")

    from sqlalchemy import text
    from uuid import uuid4

    event_id = await log_hook_event(
        db=db, session_id=payload.session_id, hook_event_name="PermissionRequest",
        decision="hold", tool_name=payload.tool_name,
        tool_input=payload.tool_input.model_dump(mode="json") if payload.tool_input else None,
        raw_payload=payload.model_dump(mode="json"), cwd=payload.cwd,
        agent_id=payload.agent_id, agent_type=payload.agent_type,
    )

    approval_id = str(uuid4())
    await db.execute(
        text("""
            INSERT INTO approvals (id, event_id, status, payload, policy_reason)
            VALUES (:id, :event_id, 'pending', :payload, 'permission_request', 'Elevated permission requested')
        """),
        {"id": approval_id, "event_id": event_id, "payload": payload.model_dump(mode="json")},
    )

    escalation = get_escalation_engine()
    await escalation.create_escalation(
        event_id=event_id, approval_id=approval_id, event_type="PermissionRequest",
        tool_name=payload.tool_name,
        input_preview=str(payload.tool_input.model_dump(mode="json"))[:200] if payload.tool_input else "",
        policy_reason="Elevated permission requested", session_id=payload.session_id,
    )

    approved = await escalation.wait_for_approval(approval_id)

    await db.execute(
        text("UPDATE approvals SET status = :status, resolved_at = NOW() WHERE id = :approval_id"),
        {"status": "approved" if approved else "denied", "approval_id": approval_id},
    )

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
    """Handle UserPromptSubmit hook event."""
    logger.info(f"UserPromptSubmit: session={payload.session_id}")

    await log_hook_event(
        db=db, session_id=payload.session_id, hook_event_name="UserPromptSubmit",
        decision="allow", raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd, agent_id=payload.agent_id, agent_type=payload.agent_type,
    )

    return UserPromptSubmitResponse(
        hookSpecificOutput=UserPromptSubmitOutput(
            hookEventName="UserPromptSubmit", additionalContext="",
        )
    )


@router.post("/post-tool-use")
async def post_tool_use(
    payload: PostToolUsePayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> PostToolUseResponse:
    """Handle PostToolUse hook event."""
    logger.info(f"PostToolUse: {payload.tool_name} session={payload.session_id} success={payload.success}")

    await log_hook_event(
        db=db, session_id=payload.session_id, hook_event_name="PostToolUse",
        decision="allow", tool_name=payload.tool_name,
        tool_input=payload.tool_input.model_dump(mode="json") if payload.tool_input else None,
        raw_payload=payload.model_dump(mode="json"), cwd=payload.cwd,
        agent_id=payload.agent_id, agent_type=payload.agent_type,
    )

    return PostToolUseResponse(
        hookSpecificOutput=PostToolUseOutput(hookEventName="PostToolUse")
    )


@router.post("/stop")
async def stop_hook(
    payload: StopPayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> StopResponse:
    """Handle Stop hook event."""
    logger.info(f"Stop: session={payload.session_id} reason={payload.reason}")

    await log_hook_event(
        db=db, session_id=payload.session_id, hook_event_name="Stop",
        decision="allow", decision_reason=payload.reason or "User requested stop",
        raw_payload=payload.model_dump(mode="json"), cwd=payload.cwd,
        agent_id=payload.agent_id, agent_type=payload.agent_type,
    )

    return StopResponse()


@router.post("/session-end")
async def session_end_hook(
    payload: SessionEndPayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> SessionEndResponse:
    """Handle SessionEnd hook event."""
    logger.info(f"SessionEnd: session={payload.session_id} reason={payload.reason}")

    await end_session(db=db, session_id=payload.session_id, end_reason=payload.reason)

    await log_hook_event(
        db=db, session_id=payload.session_id, hook_event_name="SessionEnd",
        decision="allow", decision_reason=payload.reason or "Session completed",
        raw_payload=payload.model_dump(mode="json"), cwd=payload.cwd,
        agent_id=payload.agent_id, agent_type=payload.agent_type,
    )

    return SessionEndResponse()


@router.post("/worktree-create")
async def worktree_create(
    payload: WorktreeCreatePayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> GenericHookResponse:
    """Handle WorktreeCreate hook event."""
    logger.info(f"WorktreeCreate: session={payload.session_id} branch={payload.branch}")

    await log_hook_event(
        db=db, session_id=payload.session_id, hook_event_name="WorktreeCreate",
        decision="allow", raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd, agent_id=payload.agent_id, agent_type=payload.agent_type,
    )

    return GenericHookResponse()


@router.post("/config-change")
async def config_change(
    payload: ConfigChangePayload,
    db: AsyncSession = Depends(get_db),
    token: str = Depends(verify_auth),
) -> GenericHookResponse:
    """Handle ConfigChange hook event."""
    logger.info(f"ConfigChange: session={payload.session_id} path={payload.config_path}")

    await log_hook_event(
        db=db, session_id=payload.session_id, hook_event_name="ConfigChange",
        decision="allow", raw_payload=payload.model_dump(mode="json"),
        cwd=payload.cwd, agent_id=payload.agent_id, agent_type=payload.agent_type,
    )

    return GenericHookResponse()
