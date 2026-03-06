"""
SSE Broadcaster for AgentGate.

Handles Redis pub/sub for real-time event broadcasting to dashboard clients.
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

import redis.asyncio as redis

logger = logging.getLogger(__name__)

# Redis channel names
CHANNEL_EVENTS = "agentgate:events"
CHANNEL_APPROVALS = "agentgate:approvals"


class SSEBroadcaster:
    """
    Broadcasts events to dashboard clients via Redis pub/sub.

    All workers publish to Redis channels, and each SSE connection
    subscribes to receive real-time updates.
    """

    def __init__(self, redis_url: Optional[str] = None):
        """
        Initialize the SSE broadcaster.

        Args:
            redis_url: Redis connection URL
        """
        self.redis_url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379")
        self._redis: Optional[redis.Redis] = None

    async def get_redis(self) -> redis.Redis:
        """Get or create Redis connection."""
        if self._redis is None:
            self._redis = redis.Redis.from_url(self.redis_url, decode_responses=True)
        return self._redis

    async def publish_event(self, event_data: dict[str, Any]) -> None:
        """
        Publish a hook event to all connected dashboard clients.

        Args:
            event_data: Event data dictionary
        """
        try:
            redis_client = await self.get_redis()
            message = {
                "type": "hook_event",
                "ts": datetime.now(timezone.utc).isoformat(),
                **event_data,
            }
            await redis_client.publish(CHANNEL_EVENTS, json.dumps(message))
            logger.debug("Published event to %s", CHANNEL_EVENTS)
        except Exception as e:
            logger.warning(f"Failed to publish event: {e}")

    async def publish_approval_pending(self, approval_data: dict[str, Any]) -> None:
        """
        Publish a pending approval notification.

        Args:
            approval_data: Approval data dictionary
        """
        try:
            redis_client = await self.get_redis()
            message = {
                "type": "approval_pending",
                "ts": datetime.now(timezone.utc).isoformat(),
                **approval_data,
            }
            await redis_client.publish(CHANNEL_APPROVALS, json.dumps(message))
            logger.info("Published pending approval to %s", CHANNEL_APPROVALS)
        except Exception as e:
            logger.warning(f"Failed to publish approval: {e}")

    async def publish_approval_resolved(self, approval_data: dict[str, Any]) -> None:
        """
        Publish an approval resolution notification.

        Args:
            approval_data: Approval data dictionary
        """
        try:
            redis_client = await self.get_redis()
            message = {
                "type": "approval_resolved",
                "ts": datetime.now(timezone.utc).isoformat(),
                **approval_data,
            }
            await redis_client.publish(CHANNEL_APPROVALS, json.dumps(message))
            logger.debug("Published resolved approval to %s", CHANNEL_APPROVALS)
        except Exception as e:
            logger.warning(f"Failed to publish approval resolution: {e}")

    async def publish_heartbeat(self) -> None:
        """
        Publish a heartbeat event to keep SSE connections alive.

        Sent every 15 seconds to prevent client disconnect.
        """
        try:
            redis_client = await self.get_redis()
            message = {
                "type": "heartbeat",
                "ts": datetime.now(timezone.utc).isoformat(),
            }
            await redis_client.publish(CHANNEL_EVENTS, json.dumps(message))
        except Exception as e:
            logger.debug(f"Failed to publish heartbeat: {e}")

    async def close(self) -> None:
        """Close Redis connection."""
        if self._redis:
            await self._redis.close()
            self._redis = None


# Global instance
_broadcaster: Optional[SSEBroadcaster] = None


def get_broadcaster() -> SSEBroadcaster:
    """Get or create the global SSE broadcaster instance."""
    global _broadcaster
    if _broadcaster is None:
        _broadcaster = SSEBroadcaster()
    return _broadcaster


import os
