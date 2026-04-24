"""Quidly FastAPI application entry point."""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

import redis.asyncio as aioredis
import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from quidfi.api.accounts import router as accounts_router
from quidfi.api.analytics import router as analytics_router
from quidfi.api.auth import router as auth_router
from quidfi.api.budgets import router as budgets_router
from quidfi.api.categories import router as categories_router
from quidfi.api.dashboard import router as dashboard_router
from quidfi.api.goals import router as goals_router
from quidfi.api.import_ import router as import_router
from quidfi.api.rules import router as rules_router
from quidfi.api.subscriptions import router as subscriptions_router
from quidfi.api.transactions import router as transactions_router
from quidfi.core.config import settings
from quidfi.core.logging import configure_logging

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_logging(json_logs=settings.is_production)
    log.info("starting quidfi", environment=settings.environment)

    redis = aioredis.from_url(settings.redis_url, decode_responses=True)
    app.state.redis = redis

    yield

    await redis.aclose()
    log.info("shutdown complete")


app = FastAPI(
    title="Quidly",
    version="0.1.0",
    docs_url="/api/docs" if not settings.is_production else None,
    redoc_url="/api/redoc" if not settings.is_production else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api/v1")
app.include_router(accounts_router, prefix="/api/v1")
app.include_router(analytics_router, prefix="/api/v1")
app.include_router(budgets_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(categories_router, prefix="/api/v1")
app.include_router(goals_router, prefix="/api/v1")
app.include_router(subscriptions_router, prefix="/api/v1")
app.include_router(transactions_router, prefix="/api/v1")
app.include_router(rules_router, prefix="/api/v1")
app.include_router(import_router, prefix="/api/v1")


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
async def readyz() -> dict[str, str]:
    return {"status": "ok"}
