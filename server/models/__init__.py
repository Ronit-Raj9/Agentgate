"""
Pydantic models for Claude Code hook payloads.

These models match the exact JSON structure that CC sends to HTTP hooks.
"""

from pydantic import BaseModel, Field
from typing import Any, Optional


class ToolInput(BaseModel):
    """Generic tool input - extended per tool type."""

    command: Optional[str] = None  # For Bash
    file_path: Optional[str] = None  # For Read/Write/Edit
    content: Optional[str] = None  # For Write
    old_string: Optional[str] = None  # For Edit
    new_string: Optional[str] = None  # For Edit
    description: Optional[str] = None  # For Bash
    pattern: Optional[str] = None  # For Glob/Grep
    url: Optional[str] = None  # For WebFetch
    query: Optional[str] = None  # For WebSearch
    prompt: Optional[str] = None  # For Agent
    subagent_type: Optional[str] = None  # For Agent

    class Config:
        extra = "allow"  # Allow additional fields per tool type


class PreToolUsePayload(BaseModel):
    """Payload for PreToolUse hook event."""

    session_id: str
    transcript_path: Optional[str] = None
    cwd: str
    permission_mode: Optional[str] = None
    hook_event_name: str = Field(default="PreToolUse")
    tool_name: str
    tool_input: ToolInput
    tool_use_id: Optional[str] = None
    agent_id: Optional[str] = None
    agent_type: Optional[str] = None

    class Config:
        extra = "allow"


class PermissionRequestPayload(BaseModel):
    """Payload for PermissionRequest hook event."""

    session_id: str
    hook_event_name: str = Field(default="PermissionRequest")
    tool_name: str
    tool_input: ToolInput
    permission_suggestions: Optional[list[dict[str, Any]]] = None
    cwd: Optional[str] = None
    agent_id: Optional[str] = None
    agent_type: Optional[str] = None

    class Config:
        extra = "allow"


class SessionStartPayload(BaseModel):
    """Payload for SessionStart hook event."""

    session_id: str
    cwd: str
    source: str  # "startup", "resume", "clear", "compact"
    hook_event_name: str = Field(default="SessionStart")
    model: Optional[str] = None
    agent_id: Optional[str] = None
    agent_type: Optional[str] = None

    class Config:
        extra = "allow"


class UserPromptSubmitPayload(BaseModel):
    """Payload for UserPromptSubmit hook event."""

    session_id: str
    hook_event_name: str = Field(default="UserPromptSubmit")
    prompt: str
    cwd: Optional[str] = None
    agent_id: Optional[str] = None
    agent_type: Optional[str] = None

    class Config:
        extra = "allow"


class PostToolUsePayload(BaseModel):
    """Payload for PostToolUse hook event."""

    session_id: str
    hook_event_name: str = Field(default="PostToolUse")
    tool_name: str
    tool_input: ToolInput
    tool_output: Optional[Any] = None
    success: bool = True
    cwd: Optional[str] = None
    agent_id: Optional[str] = None
    agent_type: Optional[str] = None

    class Config:
        extra = "allow"


class StopPayload(BaseModel):
    """Payload for Stop hook event."""

    session_id: str
    hook_event_name: str = Field(default="Stop")
    reason: Optional[str] = None
    cwd: Optional[str] = None
    agent_id: Optional[str] = None
    agent_type: Optional[str] = None

    class Config:
        extra = "allow"


class SessionEndPayload(BaseModel):
    """Payload for SessionEnd hook event."""

    session_id: str
    hook_event_name: str = Field(default="SessionEnd")
    reason: Optional[str] = None
    cwd: Optional[str] = None
    agent_id: Optional[str] = None
    agent_type: Optional[str] = None

    class Config:
        extra = "allow"


class WorktreeCreatePayload(BaseModel):
    """Payload for WorktreeCreate hook event."""

    session_id: str
    cwd: str
    hook_event_name: str = Field(default="WorktreeCreate")
    branch: Optional[str] = None
    agent_id: Optional[str] = None
    agent_type: Optional[str] = None

    class Config:
        extra = "allow"


class ConfigChangePayload(BaseModel):
    """Payload for ConfigChange hook event."""

    session_id: str
    hook_event_name: str = Field(default="ConfigChange")
    config_path: str
    old_hash: Optional[str] = None
    new_hash: Optional[str] = None
    cwd: Optional[str] = None
    agent_id: Optional[str] = None
    agent_type: Optional[str] = None

    class Config:
        extra = "allow"


# Union type for all hook payloads
HookPayload = (
    PreToolUsePayload
    | PermissionRequestPayload
    | SessionStartPayload
    | UserPromptSubmitPayload
    | PostToolUsePayload
    | StopPayload
    | SessionEndPayload
    | WorktreeCreatePayload
    | ConfigChangePayload
)
