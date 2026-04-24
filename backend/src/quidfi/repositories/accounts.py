from __future__ import annotations

import uuid

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from quidfi.db.models import Account, AccountType, Transaction


class AccountRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(self, household_id: uuid.UUID) -> list[Account]:
        result = await self._session.execute(
            select(Account)
            .where(Account.household_id == household_id, Account.is_closed == False)
            .order_by(Account.name)
        )
        return list(result.scalars().all())

    async def get(self, household_id: uuid.UUID, account_id: uuid.UUID) -> Account | None:
        result = await self._session.execute(
            select(Account).where(
                Account.id == account_id,
                Account.household_id == household_id,
            )
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        household_id: uuid.UUID,
        name: str,
        type: AccountType,
        currency: str = "USD",
        subtype: str | None = None,
        institution: str | None = None,
        include_in_net_worth: bool = True,
    ) -> Account:
        account = Account(
            household_id=household_id,
            name=name,
            type=type,
            currency=currency,
            subtype=subtype,
            institution=institution,
            include_in_net_worth=include_in_net_worth,
        )
        self._session.add(account)
        await self._session.flush()
        return account

    async def update(self, account: Account, **kwargs: object) -> Account:
        for key, value in kwargs.items():
            setattr(account, key, value)
        await self._session.flush()
        return account

    async def delete(self, account: Account) -> None:
        await self._session.delete(account)
        await self._session.flush()

    async def get_balance(self, household_id: uuid.UUID, account_id: uuid.UUID) -> object:
        result = await self._session.execute(
            select(func.coalesce(func.sum(Transaction.amount), 0))
            .where(
                Transaction.account_id == account_id,
                Transaction.household_id == household_id,
            )
        )
        return result.scalar_one()
