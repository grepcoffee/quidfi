from __future__ import annotations

import statistics
import uuid
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from quidfi.api.deps import CurrentHouseholdDep, DbDep
from quidfi.db.models import Account, AccountType, DismissedSubscription, Transaction

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])

_LIABILITY_TYPES = frozenset({AccountType.credit_card, AccountType.loan, AccountType.mortgage})

_FREQ_GAPS = {
    "weekly": (5, 9),
    "biweekly": (12, 16),
    "monthly": (25, 35),
    "quarterly": (85, 95),
}
_FREQ_CANONICAL_GAP = {"weekly": 7, "biweekly": 14, "monthly": 30, "quarterly": 91}


class TxPreview(BaseModel):
    id: uuid.UUID
    date: date
    amount: str


class SubscriptionOut(BaseModel):
    payee: str
    frequency: str
    avg_amount: str
    monthly_equivalent: str
    last_date: date
    next_expected: date
    account_id: uuid.UUID
    category_id: uuid.UUID | None
    occurrence_count: int
    matched_transactions: list[TxPreview]


class ForecastEvent(BaseModel):
    payee: str
    amount: str
    account_id: uuid.UUID
    category_id: uuid.UUID | None


class ForecastDay(BaseModel):
    date: date
    events: list[ForecastEvent]


class DismissedOut(BaseModel):
    id: uuid.UUID
    payee: str


class DismissRequest(BaseModel):
    payee: str


def _is_outflow(amount: Decimal, acct_type: AccountType) -> bool:
    if acct_type in _LIABILITY_TYPES:
        return amount > 0
    return amount < 0


def _is_inflow(amount: Decimal, acct_type: AccountType) -> bool:
    if acct_type in _LIABILITY_TYPES:
        return False
    return amount > 0


async def _get_dismissed(db: DbDep, household_id: uuid.UUID) -> set[str]:
    rows = (await db.execute(
        select(DismissedSubscription.payee).where(
            DismissedSubscription.household_id == household_id
        )
    )).scalars().all()
    return set(rows)


async def _detect(
    db: DbDep,
    household_id: uuid.UUID,
    lookback_days: int = 180,
    mode: Literal["expense", "income"] = "expense",
) -> list[SubscriptionOut]:
    since = date.today() - timedelta(days=lookback_days)
    dismissed = await _get_dismissed(db, household_id)

    rows = (await db.execute(
        select(Transaction, Account.type.label("acct_type"))
        .join(Account, Transaction.account_id == Account.id)
        .where(
            and_(
                Transaction.household_id == household_id,
                Transaction.date >= since,
                Transaction.transfer_id.is_(None),
            )
        ).order_by(Transaction.date)
    )).all()

    by_payee: dict[str, list[Transaction]] = defaultdict(list)
    for tx, acct_type in rows:
        payee = tx.payee.strip()
        if not payee or payee in dismissed:
            continue
        amt = Decimal(str(tx.amount))
        qualifies = _is_inflow(amt, acct_type) if mode == "income" else _is_outflow(amt, acct_type)
        if qualifies:
            by_payee[payee].append(tx)

    results: list[SubscriptionOut] = []
    for payee, txs in by_payee.items():
        if len(txs) < 2:
            continue

        txs = sorted(txs, key=lambda t: t.date)
        amounts = [abs(Decimal(str(tx.amount))) for tx in txs]
        min_amt, max_amt = min(amounts), max(amounts)

        if min_amt == 0 or max_amt / min_amt > Decimal("1.20"):
            continue

        gaps = [(txs[i + 1].date - txs[i].date).days for i in range(len(txs) - 1)]
        median_gap = statistics.median(gaps)

        frequency = next(
            (f for f, (lo, hi) in _FREQ_GAPS.items() if lo <= median_gap <= hi),
            None,
        )
        if not frequency:
            continue

        if len(gaps) > 1 and statistics.stdev(gaps) > 0.45 * median_gap:
            continue

        last_tx = txs[-1]
        next_expected = last_tx.date + timedelta(days=round(median_gap))
        avg_amount = sum(amounts) / len(amounts)

        canonical = _FREQ_CANONICAL_GAP[frequency]
        monthly_eq = avg_amount * Decimal("30") / Decimal(str(canonical))

        results.append(SubscriptionOut(
            payee=payee,
            frequency=frequency,
            avg_amount=str(avg_amount.quantize(Decimal("0.01"))),
            monthly_equivalent=str(monthly_eq.quantize(Decimal("0.01"))),
            last_date=last_tx.date,
            next_expected=next_expected,
            account_id=last_tx.account_id,
            category_id=last_tx.category_id,
            occurrence_count=len(txs),
            matched_transactions=[
                TxPreview(id=tx.id, date=tx.date, amount=str(tx.amount))
                for tx in txs
            ],
        ))

    return sorted(results, key=lambda r: r.next_expected)


@router.get("", response_model=list[SubscriptionOut])
async def list_subscriptions(
    db: DbDep,
    household_id: CurrentHouseholdDep,
    lookback_days: int = Query(180, ge=60, le=365),
    mode: Literal["expense", "income"] = Query("expense"),
) -> list[SubscriptionOut]:
    return await _detect(db, household_id, lookback_days, mode)


@router.get("/forecast", response_model=list[ForecastDay])
async def forecast(
    db: DbDep,
    household_id: CurrentHouseholdDep,
    days: int = Query(60, ge=14, le=180),
) -> list[ForecastDay]:
    subs = await _detect(db, household_id, mode="expense")
    today = date.today()
    end_date = today + timedelta(days=days)

    events_by_date: dict[date, list[ForecastEvent]] = defaultdict(list)
    for sub in subs:
        gap = _FREQ_CANONICAL_GAP[sub.frequency]
        d = sub.next_expected
        while d <= end_date:
            if d >= today:
                events_by_date[d].append(ForecastEvent(
                    payee=sub.payee,
                    amount=sub.avg_amount,
                    account_id=sub.account_id,
                    category_id=sub.category_id,
                ))
            d += timedelta(days=gap)

    return [
        ForecastDay(date=d, events=events_by_date[d])
        for d in sorted(events_by_date)
    ]


@router.get("/dismissed", response_model=list[DismissedOut])
async def list_dismissed(
    db: DbDep,
    household_id: CurrentHouseholdDep,
) -> list[DismissedOut]:
    rows = (await db.execute(
        select(DismissedSubscription).where(
            DismissedSubscription.household_id == household_id
        ).order_by(DismissedSubscription.created_at)
    )).scalars().all()
    return [DismissedOut(id=r.id, payee=r.payee) for r in rows]


@router.post("/dismiss", response_model=DismissedOut, status_code=status.HTTP_201_CREATED)
async def dismiss_subscription(
    body: DismissRequest,
    db: DbDep,
    household_id: CurrentHouseholdDep,
) -> DismissedOut:
    stmt = (
        pg_insert(DismissedSubscription)
        .values(household_id=household_id, payee=body.payee)
        .on_conflict_do_nothing(constraint="uq_dismissed_subscriptions_hh_payee")
        .returning(DismissedSubscription.id, DismissedSubscription.payee)
    )
    result = (await db.execute(stmt)).one_or_none()
    await db.commit()
    if result is None:
        # already dismissed — look it up
        existing = (await db.execute(
            select(DismissedSubscription).where(
                DismissedSubscription.household_id == household_id,
                DismissedSubscription.payee == body.payee,
            )
        )).scalar_one()
        return DismissedOut(id=existing.id, payee=existing.payee)
    return DismissedOut(id=result.id, payee=result.payee)


@router.delete("/dismiss/{dismissed_id}", status_code=status.HTTP_204_NO_CONTENT)
async def undismiss_subscription(
    dismissed_id: uuid.UUID,
    db: DbDep,
    household_id: CurrentHouseholdDep,
) -> None:
    row = (await db.execute(
        select(DismissedSubscription).where(
            DismissedSubscription.id == dismissed_id,
            DismissedSubscription.household_id == household_id,
        )
    )).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Dismissed subscription not found")
    await db.delete(row)
    await db.commit()
