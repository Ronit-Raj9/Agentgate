"""
Policy engine for AgentGate.

Loads policies from YAML file, evaluates rules against incoming
hook payloads, and supports hot-reload on file changes.
"""

import logging
import os
import re
from pathlib import Path
from typing import Any, Optional
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileModifiedEvent

from server.core.policy_models import (
    PolicyRule,
    PolicySet,
    PolicyAction,
    PolicyEvent,
    MatchCondition,
)

logger = logging.getLogger(__name__)


class PolicyDecision:
    """Result of policy evaluation."""

    def __init__(
        self,
        action: PolicyAction,
        reason: str,
        matched_rule: Optional[PolicyRule] = None,
        rewritten_input: Optional[dict[str, Any]] = None,
    ):
        self.action = action
        self.reason = reason
        self.matched_rule = matched_rule
        self.rewritten_input = rewritten_input

    @property
    def policy_id(self) -> Optional[str]:
        """Get the matched rule name as policy ID."""
        return self.matched_rule.name if self.matched_rule else None


class PolicyEngine(FileSystemEventHandler):
    """
    Policy evaluation engine with hot-reload support.

    Loads rules from policies.yaml and evaluates incoming hook
    payloads against them. First matching rule wins.
    """

    def __init__(self, policies_path: Optional[str] = None):
        """
        Initialize the policy engine.

        Args:
            policies_path: Path to policies.yaml file
        """
        self.policies_path = policies_path or self._find_policies_path()
        self._policy_set: Optional[PolicySet] = None
        self._last_modified: Optional[float] = None
        self._observer: Optional[Observer] = None
        self._load_policies()

    def _find_policies_path(self) -> str:
        """Search for policies.yaml in common locations."""
        search_paths = [
            "policies.yaml",
            "../policies.yaml",
            "../../policies.yaml",
            "/etc/agentgate/policies.yaml",
        ]

        for path in search_paths:
            full_path = Path(path).resolve()
            if full_path.exists():
                return str(full_path)

        return ""

    def _load_policies(self) -> None:
        """Load policies from YAML file."""
        if not self.policies_path or not os.path.exists(self.policies_path):
            logger.warning(f"Policies file not found: {self.policies_path}")
            self._policy_set = PolicySet(rules=[])
            return

        try:
            import yaml

            with open(self.policies_path, "r") as f:
                data = yaml.safe_load(f)

            self._policy_set = PolicySet.model_validate(data)
            self._last_modified = os.path.getmtime(self.policies_path)

            rule_count = len(self._policy_set.get_enabled_rules())
            logger.info(f"Loaded {rule_count} enabled policy rules")

        except Exception as e:
            logger.error(f"Failed to load policies: {e}")
            self._policy_set = PolicySet(rules=[])

    def on_modified(self, event):
        """Handle file modification events for hot-reload."""
        if isinstance(event, FileModifiedEvent):
            if event.src_path == self.policies_path:
                logger.info("Policy file modified, reloading...")
                self._load_policies()

    def start_hot_reload(self) -> None:
        """Start watching the policies file for changes."""
        if not self.policies_path:
            return

        policy_dir = os.path.dirname(self.policies_path)
        if not policy_dir:
            return

        self._observer = Observer()
        self._observer.schedule(self, policy_dir, recursive=False)
        self._observer.start()
        logger.debug(f"Started hot-reload watcher on {self.policies_path}")

    def stop_hot_reload(self) -> None:
        """Stop the hot-reload watcher."""
        if self._observer:
            self._observer.stop()
            self._observer.join()
            self._observer = None

    def evaluate(
        self,
        event_type: str,
        tool_name: Optional[str] = None,
        tool_input: Optional[dict[str, Any]] = None,
        session_id: Optional[str] = None,
    ) -> PolicyDecision:
        """
        Evaluate a hook event against policy rules.

        Args:
            event_type: Hook event name (PreToolUse, SessionStart, etc.)
            tool_name: Name of tool being used
            tool_input: Tool input dictionary
            session_id: Session identifier

        Returns:
            PolicyDecision with action, reason, and matched rule
        """
        # Check for modified file first (hot-reload)
        if (
            self.policies_path
            and os.path.exists(self.policies_path)
            and os.path.getmtime(self.policies_path) != self._last_modified
        ):
            logger.info("Policy file changed, reloading...")
            self._load_policies()

        if not self._policy_set:
            return PolicyDecision(
                action=PolicyAction.ALLOW,
                reason="No policies loaded, allowing by default",
            )

        # Convert string event type to enum
        try:
            policy_event = PolicyEvent(event_type)
        except ValueError:
            logger.warning(f"Unknown event type: {event_type}")
            return PolicyDecision(
                action=PolicyAction.ALLOW,
                reason=f"Unknown event type {event_type}",
            )

        # Get rules for this event type
        rules = self._policy_set.get_rules_for_event(policy_event)

        # Evaluate rules in priority order
        for rule in rules:
            if self._matches_rule(rule, tool_name, tool_input, session_id):
                logger.info(
                    f"Policy match: {rule.name} -> {rule.action.value}"
                )
                return PolicyDecision(
                    action=rule.action,
                    reason=rule.reason,
                    matched_rule=rule,
                )

        # No matching rule - default to allow
        return PolicyDecision(
            action=PolicyAction.ALLOW,
            reason="No matching policy rule, allowing by default",
        )

    def _matches_rule(
        self,
        rule: PolicyRule,
        tool_name: Optional[str],
        tool_input: Optional[dict[str, Any]],
        session_id: Optional[str],
    ) -> bool:
        """
        Check if an event matches a policy rule's conditions.

        All conditions must match (AND logic).
        """
        match = rule.match

        # Check tool_name exact match
        if match.tool_name:
            if tool_name != match.tool_name:
                return False

        # Check tool_name regex
        if match.tool_name_regex:
            if not tool_name:
                return False
            if not re.search(match.tool_name_regex, tool_name):
                return False

        # Check session_id match
        if match.session_id:
            if session_id != match.session_id:
                return False

        # Build input string for contains/regex checks
        input_str = self._flatten_input(tool_input)

        # Check input_contains
        if match.input_contains:
            for substring in match.input_contains:
                if substring not in input_str:
                    return False

        # Check input_regex
        if match.input_regex:
            for pattern in match.input_regex:
                if not re.search(pattern, input_str):
                    return False

        return True

    def _flatten_input(self, tool_input: Optional[dict[str, Any]]) -> str:
        """
        Flatten tool input dictionary to searchable string.

        Combines all string values for pattern matching.
        """
        if not tool_input:
            return ""

        parts = []
        for key, value in tool_input.items():
            if isinstance(value, str):
                parts.append(value)
            elif isinstance(value, (list, tuple)):
                parts.extend(str(v) for v in value)
            else:
                parts.append(str(value))

        return " ".join(parts)


# Global instance
_policy_engine: Optional[PolicyEngine] = None


def get_policy_engine() -> PolicyEngine:
    """Get or create the global policy engine instance."""
    global _policy_engine
    if _policy_engine is None:
        _policy_engine = PolicyEngine()
    return _policy_engine
