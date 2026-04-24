"""Auth endpoints: register, login, logout, /me."""
from __future__ import annotations

import uuid
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from quidfi.api.deps import CurrentUserIdDep, DbDep, RedisDep
from quidfi.core.config import settings
from quidfi.core.security import hash_password, needs_rehash, verify_password
from quidfi.core.sessions import create_session, delete_session
from quidfi.db.models import Household, HouseholdMember, HouseholdRole, User

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    household_name: str = "My Household"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    is_totp_enabled: bool

    model_config = {"from_attributes": True}


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, db: DbDep, redis: RedisDep, response: Response) -> User:
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    user = User(email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    await db.flush()  # get user.id

    household = Household(name=body.household_name)
    db.add(household)
    await db.flush()

    membership = HouseholdMember(
        household_id=household.id, user_id=user.id, role=HouseholdRole.owner
    )
    db.add(membership)
    await db.commit()
    await db.refresh(user)

    token = await create_session(redis, user.id)
    _set_session_cookie(response, token)
    return user


@router.post("/login", response_model=UserOut)
async def login(body: LoginRequest, db: DbDep, redis: RedisDep, response: Response) -> User:
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials"
        )

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
        await db.commit()

    token = await create_session(redis, user.id)
    _set_session_cookie(response, token)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    redis: RedisDep,
    response: Response,
    session_token: Annotated[str | None, Cookie(alias=settings.session_cookie_name)] = None,
) -> None:
    if session_token:
        await delete_session(redis, session_token)
    response.delete_cookie(settings.session_cookie_name)


@router.get("/me", response_model=UserOut)
async def me(current_user_id: CurrentUserIdDep, db: DbDep) -> User:
    result = await db.execute(select(User).where(User.id == current_user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=settings.session_expire_seconds,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )
