"""
AgentGate FastAPI Application.

Main entrypoint for the AgentGate hook server.
Configures CORS, authentication, database, and routers.
"""

import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from server.core.database import init_db
from server.core.escalation_engine import get_escalation_engine
from server.core.policy_engine import get_policy_engine

# Configure logging
log_level = os.getenv("LOG_LEVEL", "INFO").upper()
logging.basicConfig(
    level=getattr(logging, log_level, logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan manager.

    Initializes database, policy engine, and cleanup on shutdown.
    """
    # Startup
    logger.info("Starting AgentGate server...")

    # Initialize database schema
    await init_db()
    logger.info("Database initialized")

    # Initialize policy engine with hot-reload
    policy_engine = get_policy_engine()
    policy_engine.start_hot_reload()
    logger.info("Policy engine loaded")

    logger.info("AgentGate server started")

    yield

    # Shutdown
    logger.info("Shutting down AgentGate server...")
    policy_engine.stop_hot_reload()
    await get_escalation_engine().close()
    logger.info("AgentGate server stopped")


# Create FastAPI app
app = FastAPI(
    title="AgentGate",
    description="HTTP hook server for Claude Code",
    version="1.0.0",
    lifespan=lifespan,
)

# Configure CORS
cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000")
allowed_origins = [origin.strip() for origin in cors_origins.split(",")]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Import and register routers
from server.routers import hooks, approvals, events_sse, dashboard

app.include_router(hooks.router, prefix="/hook", tags=["hooks"])
app.include_router(approvals.router, prefix="/api/approvals", tags=["approvals"])
app.include_router(events_sse.router, tags=["events"])
app.include_router(dashboard.router, tags=["dashboard"])


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy"}


@app.get("/")
async def root() -> dict[str, str]:
    """Root endpoint with API info."""
    return {
        "name": "AgentGate",
        "version": "1.0.0",
        "description": "HTTP hook server for Claude Code",
    }
