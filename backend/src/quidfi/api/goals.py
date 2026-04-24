from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select

from quidfi.api.deps import CurrentHouseholdDep, DbDep
from quidfi.db.models import SavingsGoal

router = APIRouter(prefix="/goals", tags=["goals"])


class GoalOut(BaseModel):
    id: uuid.UUID
    name: str
    target_amount: str
    current_amount: str
    target_date: date | None
    color: str
    account_id: uuid.UUID | None


class GoalCreateRequest(BaseModel):
    name: str
    target_amount: Decimal
    current_amount: Decimal = Decimal("0")
    target_date: date | None = None
    color: str = "#6366f1"
    account_id: uuid.UUID | None = None


class GoalUpdateRequest(BaseModel):
    name: str | None = None
    target_amount: Decimal | None = None
    current_amount: Decimal | None = None
    target_date: date | None = None
    color: str | None = None
    account_id: uuid.UUID | None = None


def _to_out(g: SavingsGoal) -> GoalOut:
    return GoalOut(
        id=g.id,
        name=g.name,
        target_amount=str(g.target_amount),
        current_amount=str(g.current_amount),
        target_date=g.target_date,
        color=g.color,
        account_id=g.account_id,
    )


@router.get("", response_model=list[GoalOut])
async def list_goals(db: DbDep, household_id: CurrentHouseholdDep) -> list[GoalOut]:
    rows = (await db.execute(
        select(SavingsGoal)
        .where(SavingsGoal.household_id == household_id)
        .order_by(SavingsGoal.created_at)
    )).scalars().all()
    return [_to_out(g) for g in rows]


@router.post("", response_model=GoalOut, status_code=status.HTTP_201_CREATED)
async def create_goal(
    body: GoalCreateRequest,
    db: DbDep,
    household_id: CurrentHouseholdDep,
) -> GoalOut:
    g = SavingsGoal(
        household_id=household_id,
        name=body.name,
        target_amount=body.target_amount,
        current_amount=body.current_amount,
        target_date=body.target_date,
        color=body.color,
        account_id=body.account_id,
    )
    db.add(g)
    await db.commit()
    await db.refresh(g)
    return _to_out(g)


@router.patch("/{goal_id}", response_model=GoalOut)
async def update_goal(
    goal_id: uuid.UUID,
    body: GoalUpdateRequest,
    db: DbDep,
    household_id: CurrentHouseholdDep,
) -> GoalOut:
    g = (await db.execute(
        select(SavingsGoal).where(
            SavingsGoal.id == goal_id,
            SavingsGoal.household_id == household_id,
        )
    )).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Goal not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(g, field, value)
    await db.commit()
    await db.refresh(g)
    return _to_out(g)


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_goal(
    goal_id: uuid.UUID,
    db: DbDep,
    household_id: CurrentHouseholdDep,
) -> None:
    g = (await db.execute(
        select(SavingsGoal).where(
            SavingsGoal.id == goal_id,
            SavingsGoal.household_id == household_id,
        )
    )).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Goal not found")
    await db.delete(g)
    await db.commit()
