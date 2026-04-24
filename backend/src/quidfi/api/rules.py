from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from quidfi.api.deps import CurrentHouseholdDep, CurrentUserIdDep, DbDep
from quidfi.repositories.rules import RuleRepository

router = APIRouter(prefix="/rules", tags=["rules"])


class RuleCreate(BaseModel):
    name: str = ""
    priority: int = 0
    match_payee_regex: str | None = None
    match_amount_min: Decimal | None = None
    match_amount_max: Decimal | None = None
    match_account_id: uuid.UUID | None = None
    action_category_id: uuid.UUID | None = None
    action_payee: str | None = None
    action_tags: list[str] = []


class RuleOut(BaseModel):
    id: uuid.UUID
    name: str
    priority: int
    match_payee_regex: str | None
    match_amount_min: str | None
    match_amount_max: str | None
    match_account_id: uuid.UUID | None
    action_category_id: uuid.UUID | None
    action_payee: str | None
    action_tags: list[str]

    model_config = {"from_attributes": True}


def _to_out(rule: object) -> RuleOut:
    from quidfi.db.models import Rule
    assert isinstance(rule, Rule)
    return RuleOut(
        id=rule.id,
        name=rule.name,
        priority=rule.priority,
        match_payee_regex=rule.match_payee_regex,
        match_amount_min=str(rule.match_amount_min) if rule.match_amount_min is not None else None,
        match_amount_max=str(rule.match_amount_max) if rule.match_amount_max is not None else None,
        match_account_id=rule.match_account_id,
        action_category_id=rule.action_category_id,
        action_payee=rule.action_payee,
        action_tags=rule.action_tags or [],
    )


@router.get("", response_model=list[RuleOut])
async def list_rules(db: DbDep, household_id: CurrentHouseholdDep) -> list[RuleOut]:
    repo = RuleRepository(db)
    return [_to_out(r) for r in await repo.list(household_id)]


@router.post("", response_model=RuleOut, status_code=status.HTTP_201_CREATED)
async def create_rule(
    body: RuleCreate,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> RuleOut:
    repo = RuleRepository(db)
    rule = await repo.create(household_id=household_id, **body.model_dump())
    await db.commit()
    return _to_out(rule)


@router.patch("/{rule_id}", response_model=RuleOut)
async def update_rule(
    rule_id: uuid.UUID,
    body: RuleCreate,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> RuleOut:
    repo = RuleRepository(db)
    rule = await repo.get(household_id, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    rule = await repo.update(rule, **body.model_dump(exclude_none=True))
    await db.commit()
    return _to_out(rule)


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(
    rule_id: uuid.UUID,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> None:
    repo = RuleRepository(db)
    rule = await repo.get(household_id, rule_id)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    await repo.delete(rule)
    await db.commit()
