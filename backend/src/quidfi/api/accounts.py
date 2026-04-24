from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from quidfi.api.deps import CurrentHouseholdDep, CurrentUserIdDep, DbDep
from quidfi.db.models import Account, AccountType
from quidfi.repositories.accounts import AccountRepository
from quidfi.repositories.transactions import TransactionRepository

router = APIRouter(prefix="/accounts", tags=["accounts"])


class AccountCreate(BaseModel):
    name: str
    type: AccountType
    currency: str = "USD"
    subtype: str | None = None
    institution: str | None = None
    include_in_net_worth: bool = True


class AccountUpdate(BaseModel):
    name: str | None = None
    type: AccountType | None = None
    currency: str | None = None
    subtype: str | None = None
    institution: str | None = None
    include_in_net_worth: bool | None = None
    is_closed: bool | None = None


class ReconcileRequest(BaseModel):
    statement_balance: Decimal
    transaction_ids: list[uuid.UUID]


class AccountOut(BaseModel):
    id: uuid.UUID
    name: str
    type: AccountType
    currency: str
    subtype: str | None
    institution: str | None
    is_closed: bool
    include_in_net_worth: bool
    balance: str
    last_reconciled_at: datetime | None
    last_reconciled_balance: str | None

    model_config = {"from_attributes": True}


def _to_out(acct: Account, balance: object) -> AccountOut:
    return AccountOut(
        id=acct.id,
        name=acct.name,
        type=acct.type,
        currency=acct.currency,
        subtype=acct.subtype,
        institution=acct.institution,
        is_closed=acct.is_closed,
        include_in_net_worth=acct.include_in_net_worth,
        balance=str(balance),
        last_reconciled_at=acct.last_reconciled_at,
        last_reconciled_balance=str(acct.last_reconciled_balance) if acct.last_reconciled_balance is not None else None,
    )


@router.get("", response_model=list[AccountOut])
async def list_accounts(db: DbDep, household_id: CurrentHouseholdDep) -> list[AccountOut]:
    repo = AccountRepository(db)
    accounts = await repo.list(household_id)
    result = []
    for acct in accounts:
        balance = await repo.get_balance(household_id, acct.id)
        result.append(_to_out(acct, balance))
    return result


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
async def create_account(
    body: AccountCreate,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> AccountOut:
    repo = AccountRepository(db)
    acct = await repo.create(
        household_id=household_id,
        name=body.name,
        type=body.type,
        currency=body.currency,
        subtype=body.subtype,
        institution=body.institution,
        include_in_net_worth=body.include_in_net_worth,
    )
    await db.commit()
    return _to_out(acct, Decimal("0"))


@router.get("/{account_id}", response_model=AccountOut)
async def get_account(
    account_id: uuid.UUID, db: DbDep, household_id: CurrentHouseholdDep
) -> AccountOut:
    repo = AccountRepository(db)
    acct = await repo.get(household_id, account_id)
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found")
    balance = await repo.get_balance(household_id, account_id)
    return _to_out(acct, balance)


@router.patch("/{account_id}", response_model=AccountOut)
async def update_account(
    account_id: uuid.UUID,
    body: AccountUpdate,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> AccountOut:
    repo = AccountRepository(db)
    acct = await repo.get(household_id, account_id)
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found")
    updates = body.model_dump(exclude_none=True)
    acct = await repo.update(acct, **updates)
    await db.commit()
    balance = await repo.get_balance(household_id, account_id)
    return _to_out(acct, balance)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    account_id: uuid.UUID,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> None:
    repo = AccountRepository(db)
    acct = await repo.get(household_id, account_id)
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found")
    await repo.delete(acct)
    await db.commit()


@router.post("/{account_id}/reconcile", status_code=status.HTTP_204_NO_CONTENT)
async def reconcile_account(
    account_id: uuid.UUID,
    body: ReconcileRequest,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> None:
    acct_repo = AccountRepository(db)
    acct = await acct_repo.get(household_id, account_id)
    if not acct:
        raise HTTPException(status_code=404, detail="Account not found")

    tx_repo = TransactionRepository(db)
    for tx_id in body.transaction_ids:
        tx = await tx_repo.get(household_id, tx_id)
        if tx and tx.account_id == account_id:
            await tx_repo.update(tx, user_id=user_id, reconciled=True, cleared=True)

    acct.last_reconciled_at = datetime.now(timezone.utc)
    acct.last_reconciled_balance = body.statement_balance
    await db.commit()
