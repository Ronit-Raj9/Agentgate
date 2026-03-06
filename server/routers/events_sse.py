"""
Server-Sent Events router for AgentGate.

Provides real-time event stream to dashboard via SSE.
Events are broadcast via Redis pub/sub channels.
"""

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from typing import AsyncGenerator, Optional

import redis.asyncio as redis
from fastapi import APIRouter, Request, Depends
from fastapi.responses import StreamingResponse

from server.core.auth import verify_auth

logger = logging.getLogger(__name__)

router = APIRouter()

# Redis channel names
CHANNEL_EVENTS = "agentgate:events"
CHANNEL_APPROVALS = "agentgate:approvals"


async def get_redis_client() -> redis.Redis:
    """Get Redis client from environment URL."""
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    return redis.Redis.from_url(redis_url, decode_responses=True)


async def event_generator(request: Request) -> AsyncGenerator[str, None]:
    """
    Generate SSE events from Redis pub/sub.

    Subscribes to both events and approvals channels.
    Sends heartbeat every 15 seconds to keep connection alive.
    """
    redis_client = await get_redis_client()
    pubsub = redis_client.pubsub()

    # Subscribe to both channels
    await pubsub.subscribe(CHANNEL_EVENTS)
    await pubsub.subscribe(CHANNEL_APPROVALS)

    last_heartbeat = datetime.now(timezone.utc)
    heartbeat_interval = 15  # seconds

    try:
        while True:
            # Check if client disconnected
            if await request.is_disconnected():
                logger.info("Client disconnected from SSE stream")
                break

            # Get message with timeout
            message = await pubsub.get_message(
                ignore_subscribe_messages=True,
                timeout=1.0,
            )

            if message and message["type"] == "message":
                data = message["data"]
                event_type = "hook_event"

                # Parse to determine event type
                try:
                    parsed = json.loads(data)
                    event_type = parsed.get("type", "hook_event")
                except (json.JSONDecodeError, TypeError):
                    pass

                # Format as SSE event
                yield f"event: {event_type}\n"
                yield f"id: {asyncio.get_event_loop().time()}\n"
                yield f"data: {data}\n\n"

                last_heartbeat = datetime.now(timezone.utc)

            # Send heartbeat if no messages for a while
            elif (datetime.now(timezone.utc) - last_heartbeat).total_seconds() >= heartbeat_interval:
                heartbeat = {
                    "type": "heartbeat",
                    "ts": datetime.now(timezone.utc).isoformat(),
                }
                yield f"event: heartbeat\n"
                yield f"data: {json.dumps(heartbeat)}\n\n"
                last_heartbeat = datetime.now(timezone.utc)

    except asyncio.CancelledError:
        logger.info("SSE stream cancelled")
    except Exception as e:
        logger.error(f"SSE stream error: {e}")
    finally:
        await pubsub.unsubscribe(CHANNEL_EVENTS)
        await pubsub.unsubscribe(CHANNEL_APPROVALS)
        await redis_client.close()


@router.get("/events")
async def events_stream(
    request: Request,
    token: str = Depends(verify_auth),
) -> StreamingResponse:
    """
    Server-Sent Events endpoint for real-time dashboard updates.

    Streams events as they occur:
    - hook_event: Hook event processed
    - approval_pending: New approval needs human decision
    - approval_resolved: Approval was approved/denied
    - heartbeat: Keep-alive ping every 15s

    Requires Authorization header (Bearer token).
    """
    logger.info("New SSE connection from authenticated client")

    return StreamingResponse(
        event_generator(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable nginx buffering
        },
    )


@router.get("/health")
async def events_health() -> dict[str, str]:
    """Health check for events endpoint."""
    try:
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
        redis_client = redis.Redis.from_url(redis_url, decode_responses=True)
        await redis_client.ping()
        await redis_client.close()
        return {"status": "healthy", "redis": "connected"}
    except Exception as e:
        return {"status": "degraded", "redis": f"error: {e}"}
