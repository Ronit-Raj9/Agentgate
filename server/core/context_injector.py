"""
Context injector for AgentGate.

Builds additionalContext string for SessionStart responses
based on project configuration, git state, and database context.
"""

import os
import logging
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from server.models.db import ProjectContext, HookEvent

logger = logging.getLogger(__name__)


class ContextInjector:
    """
    Generates contextual information to inject into SessionStart responses.

    Provides CC with relevant project information, active policies,
    git state, recent session history, and team rules.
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
        self._policy_count: int = 0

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

    def _load_context(
        self,
        cwd: str,
        session_id: Optional[str] = None,
        source: str = "startup",
    ) -> str:
        """
        Load and build context string from multiple sources.

        Args:
            cwd: Current working directory
            session_id: Session identifier
            source: Session source (startup, resume, clear, compact)

        Returns:
            Formatted context string for injection
        """
        context_parts = []

        # Header
        context_parts.append("=== AgentGate Session Context ===")

        # Git context (always available, local only)
        git_context = self._get_git_context(cwd)
        if git_context:
            context_parts.append(git_context)

        # Policy info
        policy_context = self._get_policy_context()
        if policy_context:
            context_parts.append(policy_context)

        # Project-specific rules from database
        project_context = self._get_project_context(cwd)
        if project_context:
            context_parts.append(project_context)

        # Session recovery context (for resume/compact)
        if source in ("resume", "compact"):
            recovery_context = self._get_recovery_context(session_id, source)
            if recovery_context:
                context_parts.append(recovery_context)

        # Recent blocked events warning
        blocked_context = self._get_recent_blocked_context(cwd)
        if blocked_context:
            context_parts.append(blocked_context)

        # Environment context
        env_context = self._get_environment_context()
        if env_context:
            context_parts.append(env_context)

        context_parts.append("=================================")

        return "\n".join(context_parts)

    def _get_git_context(self, cwd: str) -> Optional[str]:
        """
        Get git repository context.

        Args:
            cwd: Current working directory

        Returns:
            Git context string
        """
        try:
            # Current branch
            branch = subprocess.run(
                ["git", "branch", "--show-current"],
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=5,
            ).stdout.strip()

            if not branch:
                return None

            parts = [f"Branch: {branch}"]

            # Last commit
            commit = subprocess.run(
                ["git", "log", "-1", "--format=%s (%cr)"],
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=5,
            ).stdout.strip()
            if commit:
                parts.append(f"Last commit: {commit}")

            # Modified files
            modified = subprocess.run(
                ["git", "diff", "--name-only", "HEAD"],
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=5,
            ).stdout.strip()
            if modified:
                files = modified.split("\n")[:5]  # Limit to 5
                parts.append(f"Modified: {', '.join(files)}")

            return "\n".join(parts)

        except (subprocess.TimeoutExpired, FileNotFoundError, Exception) as e:
            logger.debug(f"Failed to get git context: {e}")
            return None

    def _get_policy_context(self) -> Optional[str]:
        """
        Get active policy information.

        Returns:
            Policy context string
        """
        if not self.policies_path or not os.path.exists(self.policies_path):
            return None

        try:
            import yaml
            with open(self.policies_path, "r") as f:
                data = yaml.safe_load(f)
                rules = data.get("rules", [])
                active_rules = [r for r in rules if r.get("enabled", True)]
                self._policy_count = len(active_rules)

            if active_rules:
                # Get unique action types
                actions = set(r.get("action") for r in active_rules)
                action_summary = ", ".join(sorted(actions))
                return f"Policy version: v{data.get('version', '1.0')} ({len(active_rules)} rules: {action_summary})"
        except Exception as e:
            logger.warning(f"Failed to load policies: {e}")

        return None

    def _get_project_context(self, cwd: str) -> Optional[str]:
        """
        Get project-specific context from database.

        Args:
            cwd: Current working directory

        Returns:
            Project context string
        """
        # This requires DB session - return placeholder for now
        # Will be populated when called from within a request
        return None

    async def get_project_context_async(
        self,
        db: AsyncSession,
        cwd: str,
    ) -> Optional[str]:
        """
        Get project-specific context from database asynchronously.

        Args:
            db: Async SQLAlchemy session
            cwd: Current working directory

        Returns:
            Project context string
        """
        # Find matching project context by cwd pattern
        result = await db.execute(
            select(ProjectContext)
            .where(ProjectContext.active == True)  # noqa: E712
        )
        contexts = result.scalars().all()

        for ctx in contexts:
            # Simple glob-like pattern matching
            import fnmatch
            if fnmatch.fnmatch(cwd, ctx.cwd_pattern):
                parts = []

                if ctx.project_name:
                    parts.append(f"Project: {ctx.project_name}")

                if ctx.additional_rules:
                    parts.append(f"Project rules: {ctx.additional_rules}")

                if ctx.sprint_context:
                    parts.append(f"Sprint: {ctx.sprint_context}")

                return "\n".join(parts) if parts else None

        return None

    def _get_recovery_context(
        self,
        session_id: Optional[str],
        source: str,
    ) -> Optional[str]:
        """
        Get context for session recovery after compact/resume.

        Args:
            session_id: Session identifier
            source: Source type (resume, compact)

        Returns:
            Recovery context string
        """
        if source == "compact":
            return "Context was compacted. Session resumed with reduced context window."
        elif source == "resume":
            return "Session resumed from previous state."

        return None

    def _get_recent_blocked_context(self, cwd: str) -> Optional[str]:
        """
        Get recent blocked events as warnings.

        Args:
            cwd: Current working directory

        Returns:
            Blocked events context string
        """
        # This would require DB access - return None for now
        # Can be populated via get_recent_blocked_async
        return None

    def _get_environment_context(self) -> str:
        """
        Get environment-based context information.

        Returns:
            Environment context string
        """
        parts = []

        # Log level
        log_level = os.getenv("LOG_LEVEL", "INFO")
        parts.append(f"Log level: {log_level}")

        # Notifications
        if os.getenv("NTFY_TOPIC"):
            parts.append("Notifications: enabled via ntfy.sh")

        # Redis
        if os.getenv("REDIS_URL"):
            parts.append("Real-time events: enabled via Redis")

        # Database
        if os.getenv("DATABASE_URL"):
            parts.append("Audit logging: enabled (PostgreSQL)")

        return "; ".join(parts) if parts else ""

    def get_context(
        self,
        cwd: str = ".",
        session_id: Optional[str] = None,
        source: str = "startup",
        force_reload: bool = False,
    ) -> str:
        """
        Get the current context string.

        Args:
            cwd: Current working directory
            session_id: Session identifier
            source: Session source type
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
        self._context_cache = self._load_context(cwd, session_id, source)
        self._last_modified = current_mtime

        return self._context_cache

    async def get_context_async(
        self,
        db: AsyncSession,
        cwd: str,
        session_id: Optional[str] = None,
        source: str = "startup",
    ) -> str:
        """
        Get context with database-backed project info.

        Args:
            db: Async SQLAlchemy session
            cwd: Current working directory
            session_id: Session identifier
            source: Session source type

        Returns:
            Full context string with project info
        """
        base_context = self._load_context(cwd, session_id, source)

        # Add project context from database
        project_ctx = await self.get_project_context_async(db, cwd)
        if project_ctx:
            base_context = base_context.replace(
                "=== AgentGate Session Context ===",
                f"=== AgentGate Session Context ===\n{project_ctx}",
            )

        return base_context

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
