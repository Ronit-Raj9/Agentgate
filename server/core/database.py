"""
Database connection and session management for AgentGate.

Provides async SQLAlchemy database connectivity with PostgreSQL.
"""

import os
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

# Database URL from environment
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/agentgate")


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
    pass


# Create async engine
engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    future=True,
    pool_pre_ping=True,
)

# Async session factory
async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency that provides async database session.

    Yields:
        AsyncSession: SQLAlchemy async session

    Usage:
        db: AsyncSession = Depends(get_db)
    """
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


@asynccontextmanager
async def get_db_context() -> AsyncGenerator[AsyncSession, None]:
    """
    Context manager for database sessions outside of FastAPI routes.

    Yields:
        AsyncSession: SQLAlchemy async session

    Usage:
        async with get_db_context() as session:
            # use session
    """
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """
    Initialize database schema.

    Reads schema.sql and applies it to the database.
    Safe to call multiple times (uses IF NOT EXISTS).
    """
    schema_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "schema.sql",
    )

    try:
        with open(schema_path, "r") as f:
            schema_sql = f.read()

        # Split by semicolons and execute each statement
        statements = [stmt.strip() for stmt in schema_sql.split(";") if stmt.strip()]

        async with engine.begin() as conn:
            for statement in statements:
                if statement and not statement.startswith("--"):
                    await conn.execute(statement)

    except FileNotFoundError:
        # Schema file not found - tables may already exist
        pass
