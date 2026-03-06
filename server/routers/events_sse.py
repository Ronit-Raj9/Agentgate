"""
Server-Sent Events router for AgentGate.
"""

import asyncio
import json
import logging
from typing import AsyncGenerator

import redis.asyncio as redis
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)

router = APIRouter()

REDIS_CHANNEL = "approvals"


async def get_redis_client() -> redis.Redis:
    """Get Redis client from environment URL."""
    import os
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    return redis.Redis.from_url(redis_url, decode_responses=True)


async def event_generator(request: Request) -> AsyncGenerator[str, None]:
    """Generate SSE events from Redis pub/sub."""
    redis_client = await get_redis_client()
    pubsub = redis_client.pubsub()

    await pubsub.subscribe(REDIS_CHANNEL)

    try:
        while True:
            if await request.is_disconnected():
                logger.info("Client disconnected from SSE stream")
                break

            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)

            if message and message["type"] == "message":
                data = message["data"]
                event_type = "hook_event"

                try:
                    parsed = json.loads(data)
                    event_type = parsed.get("type", "hook_event")
                except (json.JSONDecodeError, TypeError):
                    pass

                yield f"event: {event_type}\ndata: {data}\n\n"

    except asyncio.CancelledError:
        logger.info("SSE stream cancelled")
    except Exception as e:
        logger.error(f"SSE stream error: {e}")
    finally:
        await pubsub.unsubscribe(REDIS_CHANNEL)
        await redis_client.close()


@router.get("/events")
async def events_stream(request: Request) -> StreamingResponse:
    """Server-Sent Events endpoint for real-time dashboard updates."""
    logger.info("New SSE connection")

    return StreamingResponse(
        event_generator(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/health")
async def events_health() -> dict[str, str]:
    """Health check for events endpoint."""
    try:
        redis_client = await get_redis_client()
        await redis_client.ping()
        await redis_client.close()
        return {"status": "healthy", "redis": "connected"}
    except Exception as e:
        return {"status": "degraded", "redis": f"error: {e}"}
