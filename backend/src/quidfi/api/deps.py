"""FastAPI dependency injection helpers."""
from __future__ import annotations

import uuid
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from quidfi.core.config import settings
from quidfi.core.sessions import get_session
from quidfi.db.session import get_db


async def get_redis(request: Request) -> aioredis.Redis:  # type: ignore[type-arg]
    return request.app.state.redis  # type: ignore[no-any-return]


DbDep = Annotated[AsyncSession, Depends(get_db)]
RedisDep = Annotated[aioredis.Redis, Depends(get_redis)]  # type: ignore[type-arg]


async def get_current_user_id(
    redis: RedisDep,
    session_token: Annotated[str | None, Cookie(alias=settings.session_cookie_name)] = None,
) -> uuid.UUID:
    if session_token is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    data = await get_session(redis, session_token)
    if data is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    return uuid.UUID(data["user_id"])


CurrentUserIdDep = Annotated[uuid.UUID, Depends(get_current_user_id)]


async def get_current_household_id(
    db: DbDep,
    user_id: CurrentUserIdDep,
) -> uuid.UUID:
    from sqlalchemy import select
    from quidfi.db.models import HouseholdMember
    result = await db.execute(
        select(HouseholdMember.household_id)
        .where(HouseholdMember.user_id == user_id)
        .limit(1)
    )
    household_id = result.scalar_one_or_none()
    if household_id is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No household found")
    return household_id


CurrentHouseholdDep = Annotated[uuid.UUID, Depends(get_current_household_id)]
