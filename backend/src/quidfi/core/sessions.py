"""
Redis-backed session store. Sessions are keyed by a random token stored in an
httpOnly cookie. The cookie value maps to a Redis key holding user_id + metadata.
"""
from __future__ import annotations

import json
import uuid
from datetime import timedelta
from typing import Any

import redis.asyncio as aioredis

from quidfi.core.config import settings
from quidfi.core.security import generate_session_token

_SESSION_PREFIX = "session:"


def _key(token: str) -> str:
    return f"{_SESSION_PREFIX}{token}"


async def create_session(
    redis: aioredis.Redis,  # type: ignore[type-arg]
    user_id: uuid.UUID,
    extra: dict[str, Any] | None = None,
) -> str:
    token = generate_session_token()
    data = {"user_id": str(user_id), **(extra or {})}
    await redis.setex(
        _key(token),
        timedelta(seconds=settings.session_expire_seconds),
        json.dumps(data),
    )
    return token


async def get_session(
    redis: aioredis.Redis,  # type: ignore[type-arg]
    token: str,
) -> dict[str, Any] | None:
    raw = await redis.get(_key(token))
    if raw is None:
        return None
    return json.loads(raw)  # type: ignore[no-any-return]


async def delete_session(
    redis: aioredis.Redis,  # type: ignore[type-arg]
    token: str,
) -> None:
    await redis.delete(_key(token))


async def refresh_session(
    redis: aioredis.Redis,  # type: ignore[type-arg]
    token: str,
) -> bool:
    """Extend TTL. Returns False if session does not exist."""
    result = await redis.expire(_key(token), timedelta(seconds=settings.session_expire_seconds))
    return bool(result)
