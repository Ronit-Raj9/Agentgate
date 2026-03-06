"""
Pydantic models for policy rules.

Defines the structure for YAML policy rules and match conditions.
"""

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class PolicyAction(str, Enum):
    """Valid policy actions."""
    ALLOW = "allow"
    DENY = "deny"
    ESCALATE = "escalate"


class PolicyEvent(str, Enum):
    """Valid hook event types that policies can match."""
    PRE_TOOL_USE = "PreToolUse"
    SESSION_START = "SessionStart"
    PERMISSION_REQUEST = "PermissionRequest"
    USER_PROMPT_SUBMIT = "UserPromptSubmit"
    POST_TOOL_USE = "PostToolUse"
    STOP = "Stop"
    SESSION_END = "SessionEnd"
    WORKTREE_CREATE = "WorktreeCreate"
    CONFIG_CHANGE = "ConfigChange"


class MatchCondition(BaseModel):
    """
    Matching conditions for a policy rule.

    All specified conditions must match (AND logic).
    """

    tool_name: Optional[str] = Field(
        default=None,
        description="Exact tool name to match (case-sensitive)",
    )
    tool_name_regex: Optional[str] = Field(
        default=None,
        description="Regex pattern for tool name matching",
    )
    input_contains: Optional[list[str]] = Field(
        default=None,
        description="List of substrings that must appear in tool input",
    )
    input_regex: Optional[list[str]] = Field(
        default=None,
        description="List of regex patterns to match against tool input",
    )
    session_id: Optional[str] = Field(
        default=None,
        description="Specific session ID to match (for session-scoped rules)",
    )

    class Config:
        extra = "allow"  # Allow additional match fields


class PolicyRule(BaseModel):
    """
    A single policy rule definition.

    Rules are evaluated in order; first match wins.
    """

    name: str = Field(..., description="Human-readable name for this rule")
    event: PolicyEvent = Field(..., description="Hook event type this rule applies to")
    match: MatchCondition = Field(
        default_factory=MatchCondition,
        description="Conditions that must match for this rule to apply",
    )
    action: PolicyAction = Field(..., description="Action to take when rule matches")
    reason: str = Field(
        default="",
        description="Human-readable reason shown to user when rule triggers",
    )
    priority: int = Field(
        default=0,
        description="Rule priority (higher = evaluated first)",
    )
    enabled: bool = Field(
        default=True,
        description="Whether this rule is active",
    )

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, v: str, info) -> str:
        """Ensure deny/escalate actions have a reason."""
        if not v and info.data.get("action") in [PolicyAction.DENY, PolicyAction.ESCALATE]:
            return "Blocked by policy"
        return v


class PolicySet(BaseModel):
    """
    Collection of policy rules with metadata.
    """

    version: str = Field(default="1.0", description="Policy schema version")
    description: Optional[str] = Field(
        default=None,
        description="Description of this policy set",
    )
    rules: list[PolicyRule] = Field(
        default_factory=list,
        description="List of policy rules",
    )

    def get_enabled_rules(self) -> list[PolicyRule]:
        """Get only enabled rules, sorted by priority descending."""
        enabled = [r for r in self.rules if r.enabled]
        return sorted(enabled, key=lambda r: r.priority, reverse=True)

    def get_rules_for_event(self, event_type: PolicyEvent) -> list[PolicyRule]:
        """Get enabled rules that match a specific event type."""
        return [
            r for r in self.get_enabled_rules()
            if r.event == event_type
        ]

    class Config:
        extra = "allow"
