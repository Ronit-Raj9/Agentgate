"""
Pydantic models for AgentGate hook responses.

These models produce the exact JSON structure that CC expects from HTTP hooks.
"""

from pydantic import BaseModel, Field
from typing import Optional, Literal, Union


class PermissionDecisionOutput(BaseModel):
    """hookSpecificOutput for PreToolUse events."""

    hookEventName: str = Field(default="PreToolUse")
    permissionDecision: Literal["allow", "deny", "ask"]
    permissionDecisionReason: Optional[str] = None
    updatedInput: Optional[dict] = None
    additionalContext: Optional[str] = None


class SessionStartOutput(BaseModel):
    """hookSpecificOutput for SessionStart events."""

    hookEventName: str = Field(default="SessionStart")
    additionalContext: str = ""


class PermissionRequestDecision(BaseModel):
    """Nested decision for PermissionRequest hookSpecificOutput."""

    behavior: Literal["allow", "deny"]
    reason: Optional[str] = None


class PermissionRequestOutput(BaseModel):
    """hookSpecificOutput for PermissionRequest events."""

    hookEventName: str = Field(default="PermissionRequest")
    decision: PermissionRequestDecision


class UserPromptSubmitOutput(BaseModel):
    """hookSpecificOutput for UserPromptSubmit events."""

    hookEventName: str = Field(default="UserPromptSubmit")
    additionalContext: str = ""


class PostToolUseOutput(BaseModel):
    """hookSpecificOutput for PostToolUse events."""

    hookEventName: str = Field(default="PostToolUse")


class GenericHookResponse(BaseModel):
    """Generic response for passthrough hooks (PostToolUse, Stop, SessionEnd, etc.)."""

    decision: Optional[Literal["allow", "block"]] = None
    reason: Optional[str] = None
    hookSpecificOutput: Optional[dict] = None


class PreToolUseResponse(BaseModel):
    """Complete response for PreToolUse hook."""

    hookSpecificOutput: PermissionDecisionOutput


class SessionStartResponse(BaseModel):
    """Complete response for SessionStart hook."""

    hookSpecificOutput: SessionStartOutput


class PermissionRequestResponse(BaseModel):
    """Complete response for PermissionRequest hook."""

    hookSpecificOutput: PermissionRequestOutput


class UserPromptSubmitResponse(BaseModel):
    """Complete response for UserPromptSubmit hook."""

    decision: Optional[Literal["allow", "block"]] = None
    reason: Optional[str] = None
    hookSpecificOutput: UserPromptSubmitOutput


class PostToolUseResponse(BaseModel):
    """Complete response for PostToolUse hook."""

    decision: Optional[Literal["allow", "block"]] = None
    reason: Optional[str] = None
    hookSpecificOutput: PostToolUseOutput


class StopResponse(BaseModel):
    """Complete response for Stop hook."""

    decision: Optional[Literal["allow", "block"]] = None
    reason: Optional[str] = None


class SessionEndResponse(BaseModel):
    """Complete response for SessionEnd hook."""

    decision: Optional[Literal["allow", "block"]] = None
    reason: Optional[str] = None


class WorktreeCreateResponse(BaseModel):
    """Response for WorktreeCreate hook - returns path as plain text or JSON."""

    # Can return plain text path or JSON with path
    pass


class ConfigChangeResponse(BaseModel):
    """Complete response for ConfigChange hook."""

    decision: Optional[Literal["allow", "block"]] = None
    reason: Optional[str] = None
