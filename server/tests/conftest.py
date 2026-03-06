"""
Fixtures for AgentGate tests.

Common fixtures used across test modules.
"""

import os
import pytest


@pytest.fixture(autouse=True)
def set_test_environment():
    """Set test environment variables."""
    os.environ["AGENTGATE_TOKEN"] = "test-token-123"
    os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
    os.environ["REDIS_URL"] = "redis://localhost:6379"
    os.environ["LOG_LEVEL"] = "DEBUG"
    yield
