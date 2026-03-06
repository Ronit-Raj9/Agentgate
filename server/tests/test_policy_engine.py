"""
Tests for the policy engine.

Covers rule matching, pattern matching, hot-reload, and edge cases.
"""

import os
import tempfile
import time
import pytest
from pathlib import Path

from server.core.policy_engine import PolicyEngine, PolicyDecision
from server.core.policy_models import PolicyAction, PolicyEvent, PolicyRule, MatchCondition


@pytest.fixture
def temp_policies():
    """Create a temporary policies file for testing."""
    content = """
version: "1.0"
rules:
  - name: "Block rm -rf"
    event: PreToolUse
    match:
      tool_name: "Bash"
      input_contains: ["rm -rf"]
    action: deny
    reason: "Destructive operation blocked"

  - name: "Allow file reads"
    event: PreToolUse
    match:
      tool_name: "Read"
    action: allow
    reason: "Read operations allowed"

  - name: "Escalate git push"
    event: PreToolUse
    match:
      tool_name: "Bash"
      input_contains: ["git push"]
    action: escalate
    reason: "Git push requires approval"
"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        f.write(content)
        temp_path = f.name

    yield temp_path

    os.unlink(temp_path)


@pytest.fixture
def policy_engine(temp_policies):
    """Create a policy engine with test policies."""
    return PolicyEngine(policies_path=temp_policies)


class TestPolicyMatching:
    """Test policy rule matching."""

    def test_block_destructive_operation(self, policy_engine):
        """Test that rm -rf is blocked."""
        decision = policy_engine.evaluate(
            event_type="PreToolUse",
            tool_name="Bash",
            tool_input={"command": "rm -rf /tmp/test"},
        )

        assert decision.action == PolicyAction.DENY
        assert "rm -rf" in decision.matched_rule.name
        assert "Destructive" in decision.reason

    def test_allow_read_operation(self, policy_engine):
        """Test that Read tool is allowed."""
        decision = policy_engine.evaluate(
            event_type="PreToolUse",
            tool_name="Read",
            tool_input={"file_path": "/etc/config"},
        )

        assert decision.action == PolicyAction.ALLOW

    def test_escalate_git_push(self, policy_engine):
        """Test that git push is escalated."""
        decision = policy_engine.evaluate(
            event_type="PreToolUse",
            tool_name="Bash",
            tool_input={"command": "git push origin main"},
        )

        assert decision.action == PolicyAction.ESCALATE
        assert "git push" in decision.matched_rule.name

    def test_default_allow_no_match(self, policy_engine):
        """Test that unmatched operations are allowed by default."""
        decision = policy_engine.evaluate(
            event_type="PreToolUse",
            tool_name="Glob",
            tool_input={"pattern": "**/*.py"},
        )

        # Should fall through to default allow
        assert decision.action in [PolicyAction.ALLOW]


class TestPatternMatching:
    """Test pattern matching in rules."""

    def test_substring_match(self, policy_engine):
        """Test substring matching in input_contains."""
        decision = policy_engine.evaluate(
            event_type="PreToolUse",
            tool_name="Bash",
            tool_input={"command": "echo test && rm -rf /tmp"},
        )

        assert decision.action == PolicyAction.DENY

    def test_no_match_different_command(self, policy_engine):
        """Test that similar but different commands don't match."""
        decision = policy_engine.evaluate(
            event_type="PreToolUse",
            tool_name="Bash",
            tool_input={"command": "rm -r /tmp/test"},  # Missing -f
        )

        # Should not match rm -rf rule
        assert decision.action != PolicyAction.DENY or decision.matched_rule.name != "Block rm -rf"


class TestPolicyEngine:
    """Test policy engine functionality."""

    def test_empty_policies(self):
        """Test engine with no policies file."""
        engine = PolicyEngine(policies_path="/nonexistent/path.yaml")
        decision = engine.evaluate(
            event_type="PreToolUse",
            tool_name="Bash",
            tool_input={"command": "anything"},
        )

        # Should allow by default when no policies
        assert decision.action == PolicyAction.ALLOW

    def test_malformed_yaml(self):
        """Test handling of malformed YAML."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            f.write("this is not: valid: yaml: :")
            temp_path = f.name

        try:
            engine = PolicyEngine(policies_path=temp_path)
            # Should not crash, should have empty rules
            assert engine._policy_set is not None
        finally:
            os.unlink(temp_path)

    def test_hot_reload(self, temp_policies):
        """Test that policy changes are detected."""
        engine = PolicyEngine(policies_path=temp_policies)

        # Modify the file
        time.sleep(0.1)  # Ensure mtime changes
        with open(temp_policies, 'a') as f:
            f.write("\n# Comment to trigger reload\n")

        # Next evaluation should reload
        decision = engine.evaluate(
            event_type="PreToolUse",
            tool_name="Bash",
            tool_input={"command": "rm -rf test"},
        )

        # Should still work after reload
        assert decision.action == PolicyAction.DENY


class TestRulePriority:
    """Test rule priority ordering."""

    def test_higher_priority_evaluated_first(self):
        """Test that higher priority rules are evaluated first."""
        content = """
version: "1.0"
rules:
  - name: "Low priority deny"
    event: PreToolUse
    match:
      tool_name: "Bash"
    action: deny
    reason: "Low priority"
    priority: 10

  - name: "High priority allow"
    event: PreToolUse
    match:
      tool_name: "Bash"
    action: allow
    reason: "High priority"
    priority: 20
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            f.write(content)
            temp_path = f.name

        try:
            engine = PolicyEngine(policies_path=temp_path)
            decision = engine.evaluate(
                event_type="PreToolUse",
                tool_name="Bash",
                tool_input={"command": "ls"},
            )

            # Higher priority rule should match first
            assert decision.action == PolicyAction.ALLOW
            assert decision.matched_rule.name == "High priority allow"
        finally:
            os.unlink(temp_path)


class TestDisabledRules:
    """Test disabled rule handling."""

    def test_disabled_rule_not_evaluated(self, temp_policies):
        """Test that disabled rules are not evaluated."""
        # Add a disabled rule
        with open(temp_policies, 'a') as f:
            f.write("""
  - name: "Disabled block all"
    event: PreToolUse
    match: {}
    action: deny
    reason: "This should not trigger"
    enabled: false
""")

        engine = PolicyEngine(policies_path=temp_policies)

        # This should not match the disabled rule
        decision = engine.evaluate(
            event_type="PreToolUse",
            tool_name="Bash",
            tool_input={"command": "anything"},
        )

        # Should not be denied by disabled rule
        if decision.action == PolicyAction.DENY:
            assert "Disabled" not in decision.reason
