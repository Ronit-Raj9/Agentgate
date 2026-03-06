"""
Escalation engine for AgentGate.

Handles human-in-the-loop approval requests by:
1. Creating an asyncio.Future to hold the request
2. Broadcasting to Redis pub/sub for dashboard
3. Sending push notification via ntfy.sh
4. Waiting for human resolution with timeout
"""

import asyncio
import json
import logging
import os
from typing import Any, Optional
from uuid import uuid4

import httpx
from redis.asyncio import Redis

logger = logging.getLogger(__name__)


class EscalationEngine:
    """
    Manages escalation requests requiring human approval.

    Uses asyncio.Future for async hold pattern, Redis for pub/sub
    broadcasting, and ntfy.sh for push notifications.
    """

    def __init__(
        self,
        redis_url: Optional[str] = None,
        ntfy_topic: Optional[str] = None,
        ntfy_server: str = "https://ntfy.sh",
    ):
        """
        Initialize the escalation engine.

        Args:
            redis_url: Redis connection URL
            ntfy_topic: ntfy.sh topic for push notifications
            ntfy_server: Custom ntfy server URL (default: https://ntfy.sh)
        """
        self.redis_url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379")
        self.ntfy_topic = ntfy_topic or os.getenv("NTFY_TOPIC")
        self.ntfy_server = ntfy_server.rstrip("/")
        self._pending_approvals: dict[str, asyncio.Future] = {}
        self._redis: Optional[Redis] = None

    async def get_redis(self) -> Redis:
        """Get or create Redis connection."""
        if self._redis is None:
            self._redis = Redis.from_url(self.redis_url, decode_responses=True)
        return self._redis

    async def create_escalation(
        self,
        event_id: str,
        approval_id: str,
        event_type: str,
        tool_name: str,
        input_preview: str,
        policy_reason: str,
        session_id: str,
    ) -> asyncio.Future:
        """
        Create a new escalation request.

        Args:
            event_id: Hook event ID in database
            approval_id: Approval record ID
            event_type: Type of hook event
            tool_name: Name of tool requiring approval
            input_preview: Preview of the tool input
            policy_reason: Reason from matching policy

        Returns:
            asyncio.Future that resolves when human approves/denies
        """
        future: asyncio.Future = asyncio.get_event_loop().create_future()
        self._pending_approvals[approval_id] = future

        # Broadcast to Redis for SSE dashboard updates
        try:
            redis = await self.get_redis()
            await redis.publish(
                "approvals",
                json.dumps({
                    "type": "approval_request",
                    "id": approval_id,
                    "event_id": event_id,
                    "event_type": event_type,
                    "tool_name": tool_name,
                    "input_preview": input_preview[:200],
                    "reason": policy_reason,
                    "session_id": session_id,
                }),
            )
        except Exception as e:
            logger.warning(f"Failed to broadcast to Redis: {e}")

        # Send push notification via ntfy.sh
        if self.ntfy_topic:
            await self._send_ntfy_notification(
                tool_name=tool_name,
                input_preview=input_preview,
                reason=policy_reason,
                approval_id=approval_id,
            )

        logger.info(f"Created escalation {approval_id} for event {event_id}")
        return future

    async def _send_ntfy_notification(
        self,
        tool_name: str,
        input_preview: str,
        reason: str,
        approval_id: str,
    ) -> None:
        """
        Send push notification via ntfy.sh.

        Args:
            tool_name: Tool requiring approval
            input_preview: Preview of tool input
            reason: Policy reason
            approval_id: Approval record ID for actions
        """
        if not self.ntfy_topic:
            return

        title = f"AgentGate: {tool_name} requires approval"
        message = f"{reason}\n\nPreview: {input_preview[:100]}"

        # Action buttons for approve/deny
        actions = [
            {
                "action": "view",
                "label": "Open Dashboard",
                "url": f"{os.getenv('DASHBOARD_URL', 'http://localhost:3000')}/approvals",
            },
        ]

        try:
            async with httpx.AsyncClient() as client:
                await client.post(
                    f"{self.ntfy_server}/{self.ntfy_topic}",
                    json={
                        "topic": self.ntfy_topic,
                        "title": title,
                        "message": message,
                        "actions": actions,
                        "priority": "high",
                        "tag": "warning",
                    },
                    timeout=5.0,
                )
            logger.debug(f"Sent ntfy notification for approval {approval_id}")
        except Exception as e:
            logger.warning(f"Failed to send ntfy notification: {e}")

    async def resolve_approval(
        self,
        approval_id: str,
        approved: bool,
        resolver: str = "human",
    ) -> bool:
        """
        Resolve a pending approval.

        Args:
            approval_id: Approval record ID
            approved: Whether the request was approved
            resolver: Identifier of who resolved it

        Returns:
            True if future was resolved, False if approval_id not found
        """
        future = self._pending_approvals.pop(approval_id, None)

        if future is None:
            logger.warning(f"No pending approval found for {approval_id}")
            return False

        # Set the future result
        future.set_result(approved)

        # Broadcast resolution to Redis
        try:
            redis = await self.get_redis()
            await redis.publish(
                "approvals",
                json.dumps({
                    "type": "approval_resolved",
                    "id": approval_id,
                    "status": "approved" if approved else "denied",
                    "resolver": resolver,
                }),
            )
        except Exception as e:
            logger.warning(f"Failed to broadcast approval resolution: {e}")

        logger.info(f"Resolved approval {approval_id}: {'approved' if approved else 'denied'}")
        return True

    async def wait_for_approval(
        self,
        approval_id: str,
        timeout: float = 300.0,
    ) -> Optional[bool]:
        """
        Wait for an approval decision with timeout.

        Args:
            approval_id: Approval record ID
            timeout: Maximum wait time in seconds (default: 5 minutes)

        Returns:
            True if approved, False if denied or timed out, None if not found
        """
        future = self._pending_approvals.get(approval_id)

        if future is None:
            logger.warning(f"No pending approval found for {approval_id}")
            return None

        try:
            result = await asyncio.wait_for(future, timeout=timeout)
            return result
        except asyncio.TimeoutError:
            logger.warning(f"Approval {approval_id} timed out after {timeout}s")
            # Remove from pending and mark as timed out
            self._pending_approvals.pop(approval_id, None)
            return False

    async def close(self) -> None:
        """Close Redis connection."""
        if self._redis:
            await self._redis.close()
            self._redis = None


# Global instance
_escalation_engine: Optional[EscalationEngine] = None


def get_escalation_engine() -> EscalationEngine:
    """Get or create the global escalation engine instance."""
    global _escalation_engine
    if _escalation_engine is None:
        _escalation_engine = EscalationEngine()
    return _escalation_engine
