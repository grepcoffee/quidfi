from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import case, func, select

from quidfi.api.deps import CurrentHouseholdDep, CurrentUserIdDep, DbDep
from quidfi.db.models import Account, AccountType, CategoryType, RolloverBehavior, Transaction
from quidfi.repositories.categories import CategoryRepository

_LIABILITY_TYPES = [AccountType.credit_card, AccountType.loan, AccountType.mortgage]

router = APIRouter(prefix="/categories", tags=["categories"])


class CategoryCreate(BaseModel):
    name: str
    type: CategoryType = CategoryType.expense
    group_name: str | None = None
    rollover_behavior: RolloverBehavior = RolloverBehavior.reset


class CategoryUpdate(BaseModel):
    name: str | None = None
    type: CategoryType | None = None
    group_name: str | None = None
    rollover_behavior: RolloverBehavior | None = None


class CategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    type: CategoryType
    group_name: str | None
    rollover_behavior: RolloverBehavior

    model_config = {"from_attributes": True}


class PayeeSummary(BaseModel):
    payee: str
    tx_count: int
    total_amount: str


class CategoryWithPayees(BaseModel):
    id: uuid.UUID | None
    name: str
    group_name: str | None
    type: CategoryType | None
    payees: list[PayeeSummary]


@router.get("/with-payees", response_model=list[CategoryWithPayees])
async def list_categories_with_payees(
    db: DbDep,
    household_id: CurrentHouseholdDep,
) -> list[CategoryWithPayees]:
    categories = await CategoryRepository(db).list(household_id)

    # Mirror TransactionsPage sign logic:
    # Liability accounts (credit_card/loan/mortgage) negate amounts so charges
    # appear as negative (liability). Skip negation if the payee/memo looks like
    # a payment or credit coming back onto the account.
    combined_text = func.lower(
        func.concat(
            func.coalesce(Transaction.payee, ""),
            " ",
            func.coalesce(Transaction.memo, ""),
        )
    )
    looks_like_credit = (
        combined_text.contains("payment")
        | combined_text.contains("autopay")
        | combined_text.contains("refund")
        | combined_text.contains("credit")
        | combined_text.contains("reward")
    )
    signed_amount = case(
        (
            Account.type.in_(_LIABILITY_TYPES)
            & (Transaction.amount > 0)
            & ~looks_like_credit,
            -Transaction.amount,
        ),
        else_=Transaction.amount,
    )
    rows = (await db.execute(
        select(
            Transaction.category_id,
            Transaction.payee,
            func.count(Transaction.id).label("tx_count"),
            func.sum(signed_amount).label("total_amount"),
        )
        .join(Account, Transaction.account_id == Account.id)
        .where(Transaction.household_id == household_id)
        .group_by(Transaction.category_id, Transaction.payee)
        .order_by(Transaction.payee)
    )).fetchall()

    payees_by_cat: dict[uuid.UUID | None, list[PayeeSummary]] = {}
    for row in rows:
        key = row.category_id
        payees_by_cat.setdefault(key, []).append(
            PayeeSummary(
                payee=row.payee,
                tx_count=row.tx_count,
                total_amount=str(row.total_amount or "0"),
            )
        )

    result: list[CategoryWithPayees] = []
    uncategorized = payees_by_cat.get(None, [])
    if uncategorized:
        result.append(CategoryWithPayees(
            id=None,
            name="Uncategorized",
            group_name=None,
            type=None,
            payees=sorted(uncategorized, key=lambda p: p.tx_count, reverse=True),
        ))
    for cat in categories:
        result.append(CategoryWithPayees(
            id=cat.id,
            name=cat.name,
            group_name=cat.group_name,
            type=cat.type,
            payees=payees_by_cat.get(cat.id, []),
        ))
    return result


@router.get("", response_model=list[CategoryOut])
async def list_categories(db: DbDep, household_id: CurrentHouseholdDep) -> list[CategoryOut]:
    repo = CategoryRepository(db)
    cats = await repo.list(household_id)
    return [CategoryOut.model_validate(c) for c in cats]


@router.post("", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
async def create_category(
    body: CategoryCreate,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> CategoryOut:
    repo = CategoryRepository(db)
    cat = await repo.create(
        household_id=household_id,
        name=body.name,
        type=body.type,
        group_name=body.group_name,
        rollover_behavior=body.rollover_behavior,
    )
    await db.commit()
    return CategoryOut.model_validate(cat)


@router.post("/seed", response_model=list[CategoryOut], status_code=status.HTTP_201_CREATED)
async def seed_categories(
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> list[CategoryOut]:
    repo = CategoryRepository(db)
    added = await repo.seed_defaults(household_id)
    await db.commit()
    return [CategoryOut.model_validate(c) for c in added]


@router.patch("/{category_id}", response_model=CategoryOut)
async def update_category(
    category_id: uuid.UUID,
    body: CategoryUpdate,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> CategoryOut:
    repo = CategoryRepository(db)
    cat = await repo.get(household_id, category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    cat = await repo.update(cat, **body.model_dump(exclude_none=True))
    await db.commit()
    return CategoryOut.model_validate(cat)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: uuid.UUID,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> None:
    repo = CategoryRepository(db)
    cat = await repo.get(household_id, category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    await repo.delete(cat)
    await db.commit()
