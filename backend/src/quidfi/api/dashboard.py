from __future__ import annotations

# ruff: noqa: TC001,TC003
import datetime
import uuid
from decimal import Decimal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import case, func, select

from quidfi.api.deps import CurrentHouseholdDep, DbDep
from quidfi.core.config import settings
from quidfi.db.models import Account, AccountType, Category, CategoryType, Transaction
from quidfi.domain.dashboard_advisor import (
    DashboardAdvice,
    DashboardAdviceInput,
    SpendingCategorySnapshot,
    generate_dashboard_advice,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

_LIABILITY_TYPES = [AccountType.credit_card, AccountType.loan, AccountType.mortgage]


class SpendingByCategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    group_name: str | None
    spent: str
    tx_count: int
    share_of_spend: float


class DashboardAdviceOut(BaseModel):
    headline: str
    summary: str
    focus_category_name: str | None
    ideas: list[str]
    wealth_moves: list[str]
    disclaimer: str
    generated_by: str


class DashboardInsightsOut(BaseModel):
    days: int
    from_date: datetime.date
    to_date: datetime.date
    total_spent: str
    total_income: str
    net_cashflow: str
    net_worth: str
    liability_balance: str
    spending_by_category: list[SpendingByCategoryOut]
    advice: DashboardAdviceOut


@router.get("/insights", response_model=DashboardInsightsOut)
async def get_dashboard_insights(
    db: DbDep,
    household_id: CurrentHouseholdDep,
    days: int = Query(default=30, ge=7, le=365),
) -> DashboardInsightsOut:
    to_date = datetime.date.today()
    from_date = to_date - datetime.timedelta(days=days - 1)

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

    spending_rows = (
        await db.execute(
            select(
                Category.id,
                Category.name,
                Category.group_name,
                func.count(Transaction.id).label("tx_count"),
                func.sum(-signed_amount).label("spent"),
            )
            .join(Transaction, Transaction.category_id == Category.id)
            .join(Account, Transaction.account_id == Account.id)
            .where(
                Transaction.household_id == household_id,
                Transaction.date >= from_date,
                Transaction.date <= to_date,
                Category.type == CategoryType.expense,
            )
            .group_by(Category.id, Category.name, Category.group_name)
        )
    ).fetchall()

    category_snapshots: list[SpendingCategorySnapshot] = []
    for row in spending_rows:
        spent = Decimal(str(row.spent or "0"))
        if spent <= 0:
            continue
        category_snapshots.append(
            SpendingCategorySnapshot(
                name=row.name,
                group_name=row.group_name,
                spent=spent,
                tx_count=int(row.tx_count or 0),
                share_of_spend=0.0,
            )
        )

    category_snapshots.sort(key=lambda category: category.spent, reverse=True)
    total_spent = sum((category.spent for category in category_snapshots), Decimal("0"))
    if total_spent > 0:
        for category in category_snapshots:
            category.share_of_spend = float(category.spent / total_spent)

    income_total_raw = await db.scalar(
        select(func.coalesce(func.sum(signed_amount), 0))
        .select_from(Transaction)
        .join(Account, Transaction.account_id == Account.id)
        .join(Category, Transaction.category_id == Category.id)
        .where(
            Transaction.household_id == household_id,
            Transaction.date >= from_date,
            Transaction.date <= to_date,
            Category.type == CategoryType.income,
        )
    )
    total_income = Decimal(str(income_total_raw or "0"))
    net_cashflow = total_income - total_spent

    account_rows = (
        await db.execute(
            select(
                Account.type,
                Account.include_in_net_worth,
                func.coalesce(func.sum(Transaction.amount), 0).label("balance"),
            )
            .select_from(Account)
            .outerjoin(
                Transaction,
                (Transaction.account_id == Account.id)
                & (Transaction.household_id == household_id),
            )
            .where(
                Account.household_id == household_id,
                ~Account.is_closed,
            )
            .group_by(Account.id, Account.type, Account.include_in_net_worth)
        )
    ).fetchall()

    net_worth = Decimal("0")
    liability_balance = Decimal("0")
    for row in account_rows:
        balance = Decimal(str(row.balance or "0"))
        if row.type in _LIABILITY_TYPES:
            effective = -abs(balance)
            liability_balance += abs(balance)
        else:
            effective = balance
        if row.include_in_net_worth:
            net_worth += effective

    advice = await generate_dashboard_advice(
        DashboardAdviceInput(
            days=days,
            total_spent=total_spent,
            total_income=total_income,
            net_cashflow=net_cashflow,
            net_worth=net_worth,
            liability_balance=liability_balance,
            categories=category_snapshots,
        ),
        ollama_url=settings.ollama_url,
        model=settings.ollama_model,
    )

    category_lookup = {
        (row.name, row.group_name): row.id
        for row in spending_rows
    }

    return DashboardInsightsOut(
        days=days,
        from_date=from_date,
        to_date=to_date,
        total_spent=str(total_spent),
        total_income=str(total_income),
        net_cashflow=str(net_cashflow),
        net_worth=str(net_worth),
        liability_balance=str(liability_balance),
        spending_by_category=[
            SpendingByCategoryOut(
                id=category_lookup[(category.name, category.group_name)],
                name=category.name,
                group_name=category.group_name,
                spent=str(category.spent),
                tx_count=category.tx_count,
                share_of_spend=category.share_of_spend,
            )
            for category in category_snapshots
        ],
        advice=_to_advice_out(advice),
    )


def _to_advice_out(advice: DashboardAdvice) -> DashboardAdviceOut:
    return DashboardAdviceOut(
        headline=advice.headline,
        summary=advice.summary,
        focus_category_name=advice.focus_category_name,
        ideas=advice.ideas,
        wealth_moves=advice.wealth_moves,
        disclaimer=advice.disclaimer,
        generated_by=advice.generated_by,
    )
