"""
Context injector for AgentGate.

Builds additionalContext string for SessionStart responses
based on project configuration and session state.
"""

import os
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class ContextInjector:
    """
    Generates contextual information to inject into SessionStart responses.

    Provides CC with relevant project information, active policies,
    and session constraints.
    """

    def __init__(self, policies_path: Optional[str] = None):
        """
        Initialize the context injector.

        Args:
            policies_path: Path to policies.yaml file
        """
        self.policies_path = policies_path or self._find_policies_path()
        self._context_cache: Optional[str] = None
        self._last_modified: Optional[float] = None

    def _find_policies_path(self) -> str:
        """
        Search for policies.yaml in common locations.

        Returns:
            Path to policies.yaml or empty string if not found
        """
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

    def _load_context(self) -> str:
        """
        Load and build context string from policies and environment.

        Returns:
            Formatted context string for injection
        """
        context_parts = []

        # Add active policy count
        policy_count = self._count_active_policies()
        if policy_count > 0:
            context_parts.append(
                f"Active policies: {policy_count} rules loaded from policies.yaml"
            )

        # Add environment info
        env_context = self._get_environment_context()
        if env_context:
            context_parts.append(env_context)

        # Add any custom context from environment
        custom_context = os.getenv("AGENTGATE_CONTEXT")
        if custom_context:
            context_parts.append(custom_context)

        return "\n".join(context_parts) if context_parts else ""

    def _count_active_policies(self) -> int:
        """
        Count active policy rules in the policies file.

        Returns:
            Number of policy rules, or 0 if file not found
        """
        if not self.policies_path or not os.path.exists(self.policies_path):
            return 0

        try:
            import yaml
            with open(self.policies_path, "r") as f:
                data = yaml.safe_load(f)
                rules = data.get("rules", [])
                return len([r for r in rules if r.get("action") != "disabled"])
        except Exception as e:
            logger.warning(f"Failed to load policies: {e}")
            return 0

    def _get_environment_context(self) -> str:
        """
        Get environment-based context information.

        Returns:
            Environment context string
        """
        parts = []

        # Add log level context
        log_level = os.getenv("LOG_LEVEL", "INFO")
        parts.append(f"Log level: {log_level}")

        # Add ntfy context if configured
        if os.getenv("NTFY_TOPIC"):
            parts.append("Notifications: enabled via ntfy.sh")

        # Add Redis context if configured
        if os.getenv("REDIS_URL"):
            parts.append("Real-time events: enabled via Redis")

        return "; ".join(parts) if parts else ""

    def get_context(self, force_reload: bool = False) -> str:
        """
        Get the current context string.

        Args:
            force_reload: Force reload even if cached

        Returns:
            Context string for SessionStart response
        """
        # Check if policies file has been modified
        current_mtime = None
        if self.policies_path and os.path.exists(self.policies_path):
            current_mtime = os.path.getmtime(self.policies_path)

        if (
            not force_reload
            and self._context_cache is not None
            and current_mtime == self._last_modified
        ):
            return self._context_cache

        # Reload context
        self._context_cache = self._load_context()
        self._last_modified = current_mtime

        return self._context_cache

    def invalidate_cache(self) -> None:
        """Invalidate the context cache to force reload."""
        self._context_cache = None
        self._last_modified = None


# Global instance
_context_injector: Optional[ContextInjector] = None


def get_context_injector() -> ContextInjector:
    """Get or create the global context injector instance."""
    global _context_injector
    if _context_injector is None:
        _context_injector = ContextInjector()
    return _context_injector
