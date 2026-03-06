"""
Tests for hook endpoints.

Covers all /hook/* endpoints with valid and invalid requests.
"""

import os
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport

from server.main import app

# Test database URL (in-memory SQLite for testing)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest_asyncio.fixture
async def client():
    """Create test client."""
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest.fixture
def auth_headers():
    """Get authentication headers for tests."""
    # Set test token in environment
    os.environ["AGENTGATE_TOKEN"] = "test-token-123"
    return {"Authorization": "Bearer test-token-123"}


class TestAuthMiddleware:
    """Test authentication middleware."""

    @pytest.mark.asyncio
    async def test_missing_auth(self, client):
        """Test request without auth header."""
        response = await client.post(
            "/hook/session-start",
            json={"session_id": "test", "cwd": "/tmp", "source": "startup"},
        )
        assert response.status_code == 401

    @pytest.mark.asyncio
    async def test_invalid_auth(self, client):
        """Test request with invalid token."""
        response = await client.post(
            "/hook/session-start",
            json={"session_id": "test", "cwd": "/tmp", "source": "startup"},
            headers={"Authorization": "Bearer wrong-token"},
        )
        assert response.status_code == 401


class TestSessionStart:
    """Test SessionStart endpoint."""

    @pytest.mark.asyncio
    async def test_session_start_valid(self, client, auth_headers):
        """Test valid SessionStart request."""
        payload = {
            "session_id": "test-session-123",
            "cwd": "/home/user/project",
            "source": "startup",
            "model": "claude-sonnet-4-5-20250929",
        }

        response = await client.post(
            "/hook/session-start",
            json=payload,
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert "hookSpecificOutput" in data
        assert data["hookSpecificOutput"]["hookEventName"] == "SessionStart"
        assert "additionalContext" in data["hookSpecificOutput"]

    @pytest.mark.asyncio
    async def test_session_start_minimal(self, client, auth_headers):
        """Test SessionStart with minimal fields."""
        payload = {
            "session_id": "test-minimal",
            "cwd": "/tmp",
            "source": "startup",
        }

        response = await client.post(
            "/hook/session-start",
            json=payload,
            headers=auth_headers,
        )

        assert response.status_code == 200


class TestPreToolUse:
    """Test PreToolUse endpoint."""

    @pytest.mark.asyncio
    async def test_pre_tool_use_allow(self, client, auth_headers):
        """Test PreToolUse for allowed operation."""
        payload = {
            "session_id": "test-session",
            "cwd": "/home/user/project",
            "hook_event_name": "PreToolUse",
            "tool_name": "Read",
            "tool_input": {"file_path": "/etc/config"},
        }

        response = await client.post(
            "/hook/pre-tool-use",
            json=payload,
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["hookSpecificOutput"]["hookEventName"] == "PreToolUse"
        assert data["hookSpecificOutput"]["permissionDecision"] in ["allow", "deny"]

    @pytest.mark.asyncio
    async def test_pre_tool_use_deny(self, client, auth_headers):
        """Test PreToolUse for denied operation (rm -rf)."""
        payload = {
            "session_id": "test-session",
            "cwd": "/home/user/project",
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "tool_input": {"command": "rm -rf /tmp/test"},
        }

        response = await client.post(
            "/hook/pre-tool-use",
            json=payload,
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = response.json()
        # Should be denied
        assert data["hookSpecificOutput"]["permissionDecision"] == "deny"


class TestPostToolUse:
    """Test PostToolUse endpoint."""

    @pytest.mark.asyncio
    async def test_post_tool_use(self, client, auth_headers):
        """Test PostToolUse request."""
        payload = {
            "session_id": "test-session",
            "cwd": "/home/user/project",
            "hook_event_name": "PostToolUse",
            "tool_name": "Read",
            "tool_input": {"file_path": "/etc/config"},
            "tool_output": "file contents",
            "success": True,
        }

        response = await client.post(
            "/hook/post-tool-use",
            json=payload,
            headers=auth_headers,
        )

        assert response.status_code == 200
        data = response.json()
        assert data["hookSpecificOutput"]["hookEventName"] == "PostToolUse"


class TestSessionEnd:
    """Test SessionEnd endpoint."""

    @pytest.mark.asyncio
    async def test_session_end(self, client, auth_headers):
        """Test SessionEnd request."""
        payload = {
            "session_id": "test-session",
            "cwd": "/home/user/project",
            "hook_event_name": "SessionEnd",
            "reason": "Task completed",
        }

        response = await client.post(
            "/hook/session-end",
            json=payload,
            headers=auth_headers,
        )

        assert response.status_code == 200


class TestStop:
    """Test Stop endpoint."""

    @pytest.mark.asyncio
    async def test_stop(self, client, auth_headers):
        """Test Stop request."""
        payload = {
            "session_id": "test-session",
            "cwd": "/home/user/project",
            "hook_event_name": "Stop",
            "reason": "User requested",
        }

        response = await client.post(
            "/hook/stop",
            json=payload,
            headers=auth_headers,
        )

        assert response.status_code == 200


class TestHealthEndpoint:
    """Test health check endpoint."""

    @pytest.mark.asyncio
    async def test_health(self, client):
        """Test health check doesn't require auth."""
        response = await client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"


class TestRootEndpoint:
    """Test root endpoint."""

    @pytest.mark.asyncio
    async def test_root(self, client):
        """Test root endpoint."""
        response = await client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "AgentGate" in data["name"]
