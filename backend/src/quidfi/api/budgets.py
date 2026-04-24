from __future__ import annotations

import calendar
import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Query, status
from pydantic import BaseModel
from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from quidfi.api.deps import CurrentHouseholdDep, DbDep
from quidfi.db.models import Account, AccountType, BudgetEntry, Category, CategoryType, Transaction

router = APIRouter(prefix="/budgets", tags=["budgets"])

_LIABILITY_TYPES = [AccountType.credit_card, AccountType.loan, AccountType.mortgage]


class BudgetCategoryOut(BaseModel):
    category_id: uuid.UUID
    category_name: str
    group_name: str | None
    category_type: str
    rollover_behavior: str
    budgeted: str
    rollover: str
    effective_budget: str
    actual: str
    remaining: str


class BudgetMonthOut(BaseModel):
    year: int
    month: int
    categories: list[BudgetCategoryOut]
    total_budgeted: str
    total_actual: str
    total_remaining: str


class BudgetSetRequest(BaseModel):
    amount: Decimal


def _prev_month(year: int, month: int) -> tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


def _month_range(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


async def _actual_by_category(
    db: object,
    household_id: uuid.UUID,
    from_date: date,
    to_date: date,
) -> dict[uuid.UUID, Decimal]:
    """Returns cost per category_id for the given date range.

    Positive = money spent (expenses), negative = income received.
    Caller should negate for income categories.
    """
    combined_text = func.lower(
        func.concat(func.coalesce(Transaction.payee, ""), " ", func.coalesce(Transaction.memo, ""))
    )
    looks_like_credit = (
        combined_text.contains("payment")
        | combined_text.contains("autopay")
        | combined_text.contains("refund")
        | combined_text.contains("credit")
        | combined_text.contains("reward")
    )
    signed_amount = case(
        (Account.type.in_(_LIABILITY_TYPES) & (Transaction.amount > 0) & ~looks_like_credit,
         -Transaction.amount),
        else_=Transaction.amount,
    )
    # cost = -signed_amount: positive means expense (money out)
    rows = (
        await db.execute(
            select(Transaction.category_id, func.sum(-signed_amount).label("cost"))
            .join(Account, Transaction.account_id == Account.id)
            .where(
                Transaction.household_id == household_id,
                Transaction.date >= from_date,
                Transaction.date <= to_date,
                Transaction.category_id.is_not(None),
            )
            .group_by(Transaction.category_id)
        )
    ).fetchall()
    return {row.category_id: Decimal(str(row.cost or "0")) for row in rows}


async def _budget_entries_for_period(
    db: object,
    household_id: uuid.UUID,
    year: int,
    month: int,
) -> dict[uuid.UUID, Decimal]:
    rows = (
        await db.execute(
            select(BudgetEntry.category_id, BudgetEntry.budgeted_amount)
            .where(
                BudgetEntry.household_id == household_id,
                BudgetEntry.year == year,
                BudgetEntry.month == month,
            )
        )
    ).fetchall()
    return {row.category_id: Decimal(str(row.budgeted_amount or "0")) for row in rows}


@router.get("", response_model=BudgetMonthOut)
async def get_budget(
    db: DbDep,
    household_id: CurrentHouseholdDep,
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
) -> BudgetMonthOut:
    categories = (
        await db.execute(
            select(Category).where(Category.household_id == household_id)
            .order_by(Category.group_name.nulls_last(), Category.name)
        )
    ).scalars().all()

    from_date, to_date = _month_range(year, month)
    prev_year, prev_month = _prev_month(year, month)
    prev_from, prev_to = _month_range(prev_year, prev_month)

    current_budgets = await _budget_entries_for_period(db, household_id, year, month)
    prev_budgets = await _budget_entries_for_period(db, household_id, prev_year, prev_month)
    current_actual_raw = await _actual_by_category(db, household_id, from_date, to_date)
    prev_actual_raw = await _actual_by_category(db, household_id, prev_from, prev_to)

    result: list[BudgetCategoryOut] = []
    total_budgeted = Decimal("0")
    total_actual = Decimal("0")

    for cat in categories:
        if cat.type == CategoryType.transfer:
            continue

        budgeted = current_budgets.get(cat.id, Decimal("0"))
        prev_budgeted = prev_budgets.get(cat.id, Decimal("0"))

        # actual cost: positive for expense, negative for income in raw form
        raw_cost = current_actual_raw.get(cat.id, Decimal("0"))
        prev_raw_cost = prev_actual_raw.get(cat.id, Decimal("0"))

        if cat.type == CategoryType.expense:
            actual = raw_cost          # positive = spent
            prev_actual = prev_raw_cost
        else:  # income
            actual = -raw_cost         # negate: income was negative cost
            prev_actual = -prev_raw_cost

        # Rollover: based on prev month's leftover (prev_budgeted - prev_actual)
        prev_leftover = prev_budgeted - prev_actual
        if cat.rollover_behavior == "carry_positive":
            rollover = max(Decimal("0"), prev_leftover)
        elif cat.rollover_behavior == "carry_negative":
            rollover = min(Decimal("0"), prev_leftover)
        else:
            rollover = Decimal("0")

        effective_budget = budgeted + rollover
        remaining = effective_budget - actual

        total_budgeted += budgeted
        total_actual += actual

        result.append(BudgetCategoryOut(
            category_id=cat.id,
            category_name=cat.name,
            group_name=cat.group_name,
            category_type=cat.type.value,
            rollover_behavior=cat.rollover_behavior.value,
            budgeted=str(budgeted),
            rollover=str(rollover),
            effective_budget=str(effective_budget),
            actual=str(actual),
            remaining=str(remaining),
        ))

    return BudgetMonthOut(
        year=year,
        month=month,
        categories=result,
        total_budgeted=str(total_budgeted),
        total_actual=str(total_actual),
        total_remaining=str(total_budgeted - total_actual),
    )


@router.put("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def set_budget(
    category_id: uuid.UUID,
    body: BudgetSetRequest,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
) -> None:
    new_id = uuid.uuid4()
    stmt = (
        pg_insert(BudgetEntry)
        .values(
            id=new_id,
            household_id=household_id,
            category_id=category_id,
            year=year,
            month=month,
            budgeted_amount=body.amount,
        )
        .on_conflict_do_update(
            constraint="uq_budget_entries_hh_cat_period",
            set_={"budgeted_amount": body.amount},
        )
    )
    await db.execute(stmt)
    await db.commit()
