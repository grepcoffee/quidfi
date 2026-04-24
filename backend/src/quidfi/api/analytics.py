from __future__ import annotations

import datetime
import uuid
from decimal import Decimal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import case, func, select

from quidfi.api.deps import CurrentHouseholdDep, DbDep
from quidfi.db.models import Account, AccountType, Category, CategoryType, Transaction

router = APIRouter(prefix="/analytics", tags=["analytics"])

_LIABILITY_TYPES = [AccountType.credit_card, AccountType.loan, AccountType.mortgage]


class SpendingAlert(BaseModel):
    category_id: uuid.UUID
    category_name: str
    group_name: str | None
    current_spent: str
    baseline_avg: str
    multiplier: float
    alert_type: str  # "overspend" | "new_spending"


class AlertsOut(BaseModel):
    alerts: list[SpendingAlert]
    current_from: datetime.date
    current_to: datetime.date
    baseline_from: datetime.date
    baseline_to: datetime.date


def _signed_amount_expr():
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
    return case(
        (Account.type.in_(_LIABILITY_TYPES) & (Transaction.amount > 0) & ~looks_like_credit,
         -Transaction.amount),
        else_=Transaction.amount,
    )


async def _spending_by_category(
    db: object,
    household_id: uuid.UUID,
    from_date: datetime.date,
    to_date: datetime.date,
) -> dict[uuid.UUID, Decimal]:
    signed = _signed_amount_expr()
    rows = (
        await db.execute(
            select(Transaction.category_id, func.sum(-signed).label("cost"))
            .join(Account, Transaction.account_id == Account.id)
            .join(Category, Transaction.category_id == Category.id)
            .where(
                Transaction.household_id == household_id,
                Transaction.date >= from_date,
                Transaction.date <= to_date,
                Transaction.category_id.is_not(None),
                Category.type == CategoryType.expense,
            )
            .group_by(Transaction.category_id)
        )
    ).fetchall()
    return {
        row.category_id: Decimal(str(row.cost or "0"))
        for row in rows
        if (row.cost or 0) > 0
    }


@router.get("/alerts", response_model=AlertsOut)
async def get_spending_alerts(
    db: DbDep,
    household_id: CurrentHouseholdDep,
    current_days: int = Query(default=30, ge=7, le=90),
    baseline_days: int = Query(default=90, ge=30, le=365),
    min_multiplier: float = Query(default=1.5, ge=1.1, le=10.0),
    min_amount: float = Query(default=20.0, ge=0.0),
) -> AlertsOut:
    today = datetime.date.today()
    current_to = today
    current_from = today - datetime.timedelta(days=current_days - 1)
    baseline_to = current_from - datetime.timedelta(days=1)
    baseline_from = baseline_to - datetime.timedelta(days=baseline_days - 1)

    current_spend = await _spending_by_category(db, household_id, current_from, current_to)
    baseline_spend = await _spending_by_category(db, household_id, baseline_from, baseline_to)

    categories = (
        await db.execute(
            select(Category)
            .where(
                Category.household_id == household_id,
                Category.type == CategoryType.expense,
            )
        )
    ).scalars().all()
    cat_by_id = {c.id: c for c in categories}

    # Normalize baseline to same period length as current
    scale = Decimal(str(current_days)) / Decimal(str(baseline_days))

    alerts: list[SpendingAlert] = []
    for cat_id, current in current_spend.items():
        if float(current) < min_amount:
            continue
        cat = cat_by_id.get(cat_id)
        if not cat:
            continue

        baseline_raw = baseline_spend.get(cat_id, Decimal("0"))
        baseline_avg = baseline_raw * scale  # normalized to current_days length

        if baseline_avg <= 0:
            # Category had no spending in baseline — flag if meaningful amount
            if current >= Decimal("50"):
                alerts.append(SpendingAlert(
                    category_id=cat_id,
                    category_name=cat.name,
                    group_name=cat.group_name,
                    current_spent=str(current),
                    baseline_avg="0",
                    multiplier=0.0,
                    alert_type="new_spending",
                ))
            continue

        multiplier = float(current / baseline_avg)
        if multiplier >= min_multiplier:
            alerts.append(SpendingAlert(
                category_id=cat_id,
                category_name=cat.name,
                group_name=cat.group_name,
                current_spent=str(current),
                baseline_avg=str(baseline_avg.quantize(Decimal("0.01"))),
                multiplier=round(multiplier, 2),
                alert_type="overspend",
            ))

    alerts.sort(key=lambda a: a.multiplier if a.alert_type == "overspend" else 999, reverse=True)

    return AlertsOut(
        alerts=alerts,
        current_from=current_from,
        current_to=current_to,
        baseline_from=baseline_from,
        baseline_to=baseline_to,
    )
