"""
Authentication middleware for AgentGate.

Validates Bearer token against AGENTGATE_TOKEN environment variable
on every request.
"""

import os
from functools import wraps
from typing import Callable

from fastapi import HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

security = HTTPBearer(auto_error=False)


def get_auth_token() -> str:
    """
    Extract and validate Bearer token from Authorization header.

    Returns:
        Valid bearer token string

    Raises:
        HTTPException: If token is missing or invalid
    """
    credentials = Security(security)

    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    expected_token = os.getenv("AGENTGATE_TOKEN")

    if not expected_token:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="AGENTGATE_TOKEN not configured",
        )

    if credentials.credentials != expected_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return credentials.credentials


async def verify_auth(
    credentials: HTTPAuthorizationCredentials | None = Security(security),
) -> str:
    """
    Async dependency for FastAPI routes to verify auth token.

    Args:
        credentials: HTTP Authorization credentials from Security

    Returns:
        Validated token string

    Raises:
        HTTPException: If authentication fails
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    expected_token = os.getenv("AGENTGATE_TOKEN")

    if not expected_token:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="AGENTGATE_TOKEN not configured",
        )

    if credentials.credentials != expected_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return credentials.credentials
