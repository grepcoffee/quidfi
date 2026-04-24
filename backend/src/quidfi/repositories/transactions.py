from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import selectinload

from quidfi.db.models import AuditAction, Split, Transaction
from quidfi.repositories.audit import AuditRepository

if TYPE_CHECKING:
    import uuid
    from datetime import date
    from decimal import Decimal

    from sqlalchemy.ext.asyncio import AsyncSession


def _tx_to_dict(tx: Transaction) -> dict[str, Any]:
    return {
        "account_id": str(tx.account_id),
        "date": tx.date.isoformat(),
        "amount": str(tx.amount),
        "payee": tx.payee,
        "memo": tx.memo,
        "category_id": str(tx.category_id) if tx.category_id else None,
        "cleared": tx.cleared,
        "reconciled": tx.reconciled,
    }


class TransactionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._audit = AuditRepository(session)

    def _base_query(self, household_id: uuid.UUID) -> Select[tuple[Transaction]]:
        return (
            select(Transaction)
            .where(Transaction.household_id == household_id)
            .options(selectinload(Transaction.splits))
        )

    async def list(
        self,
        household_id: uuid.UUID,
        account_id: uuid.UUID | None = None,
        category_id: uuid.UUID | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        search: str | None = None,
        cleared: bool | None = None,
        cursor: uuid.UUID | None = None,
        limit: int = 50,
    ) -> list[Transaction]:
        q = self._base_query(household_id)
        if account_id:
            q = q.where(Transaction.account_id == account_id)
        if category_id:
            q = q.where(Transaction.category_id == category_id)
        if date_from:
            q = q.where(Transaction.date >= date_from)
        if date_to:
            q = q.where(Transaction.date <= date_to)
        if search:
            pattern = f"%{search}%"
            q = q.where(or_(
                Transaction.payee.ilike(pattern),
                Transaction.memo.ilike(pattern),
            ))
        if cleared is not None:
            q = q.where(Transaction.cleared == cleared)
        q = q.order_by(Transaction.date.desc(), Transaction.created_at.desc())
        if cursor:
            cursor_tx = await self.get(household_id, cursor)
            if cursor_tx:
                q = q.where(
                    or_(
                        Transaction.date < cursor_tx.date,
                        and_(
                            Transaction.date == cursor_tx.date,
                            Transaction.created_at < cursor_tx.created_at,
                        ),
                    )
                )
        q = q.limit(limit)
        result = await self._session.execute(q)
        return list(result.scalars().all())

    async def list_all(self, household_id: uuid.UUID) -> list[Transaction]:
        result = await self._session.execute(
            self._base_query(household_id)
            .order_by(Transaction.date.desc(), Transaction.created_at.desc())
        )
        return list(result.scalars().all())

    async def get(self, household_id: uuid.UUID, tx_id: uuid.UUID) -> Transaction | None:
        result = await self._session.execute(
            self._base_query(household_id).where(Transaction.id == tx_id)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        household_id: uuid.UUID,
        user_id: uuid.UUID | None,
        account_id: uuid.UUID,
        date: date,
        amount: Decimal,
        payee: str = "",
        memo: str = "",
        category_id: uuid.UUID | None = None,
        category_source: str | None = None,
        cleared: bool = False,
        import_hash: str | None = None,
        import_batch_id: uuid.UUID | None = None,
    ) -> Transaction:
        tx = Transaction(
            household_id=household_id,
            account_id=account_id,
            date=date,
            amount=amount,
            payee=payee,
            memo=memo,
            category_id=category_id,
            category_source=category_source,
            cleared=cleared,
            import_hash=import_hash,
            import_batch_id=import_batch_id,
        )
        self._session.add(tx)
        await self._session.flush()
        await self._audit.log(
            household_id=household_id,
            user_id=user_id,
            table_name="transactions",
            row_id=tx.id,
            action=AuditAction.create,
            new_values=_tx_to_dict(tx),
        )
        return tx

    async def update(
        self,
        tx: Transaction,
        user_id: uuid.UUID | None,
        **kwargs: object,
    ) -> Transaction:
        old = _tx_to_dict(tx)
        for key, value in kwargs.items():
            setattr(tx, key, value)
        await self._session.flush()
        await self._audit.log(
            household_id=tx.household_id,
            user_id=user_id,
            table_name="transactions",
            row_id=tx.id,
            action=AuditAction.update,
            old_values=old,
            new_values=_tx_to_dict(tx),
        )
        return tx

    async def delete(self, tx: Transaction, user_id: uuid.UUID | None) -> None:
        await self._audit.log(
            household_id=tx.household_id,
            user_id=user_id,
            table_name="transactions",
            row_id=tx.id,
            action=AuditAction.delete,
            old_values=_tx_to_dict(tx),
        )
        await self._session.delete(tx)
        await self._session.flush()

    async def set_splits(
        self,
        tx: Transaction,
        user_id: uuid.UUID | None,
        splits: list[dict[str, Any]],
    ) -> Transaction:
        old = _tx_to_dict(tx)
        for split in tx.splits:
            await self._session.delete(split)
        for s in splits:
            self._session.add(Split(
                transaction_id=tx.id,
                category_id=s.get("category_id"),
                amount=s["amount"],
                memo=s.get("memo", ""),
            ))
        await self._session.flush()
        await self._audit.log(
            household_id=tx.household_id,
            user_id=user_id,
            table_name="transactions",
            row_id=tx.id,
            action=AuditAction.update,
            old_values=old,
            new_values={**_tx_to_dict(tx), "splits": splits},
        )
        return tx

    async def bulk_update_by_payee(
        self,
        household_id: uuid.UUID,
        user_id: uuid.UUID | None,
        payee: str,
        new_category_id: uuid.UUID,
        category_source: str = "manual",
    ) -> int:
        result = await self._session.execute(
            self._base_query(household_id).where(Transaction.payee == payee)
        )
        txs = list(result.scalars().all())
        for tx in txs:
            if tx.category_id != new_category_id:
                await self.update(tx, user_id=user_id, category_id=new_category_id,
                                  category_source=category_source)
        return len(txs)

    async def exists_by_hash(
        self, household_id: uuid.UUID, account_id: uuid.UUID, import_hash: str
    ) -> bool:
        result = await self._session.execute(
            select(func.count()).where(
                Transaction.household_id == household_id,
                Transaction.account_id == account_id,
                Transaction.import_hash == import_hash,
            )
        )
        return (result.scalar_one() or 0) > 0

    async def bulk_create(
        self,
        household_id: uuid.UUID,
        user_id: uuid.UUID | None,
        rows: list[dict[str, Any]],
        import_batch_id: uuid.UUID | None = None,
    ) -> list[Transaction]:
        created = []
        for row in rows:
            tx = await self.create(
                household_id=household_id,
                user_id=user_id,
                import_batch_id=import_batch_id,
                **row,
            )
            created.append(tx)
        return created
