from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from quidfi.db.models import ImportBatch, Transaction


class ImportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(self, household_id: uuid.UUID) -> list[ImportBatch]:
        result = await self._session.execute(
            select(ImportBatch)
            .where(ImportBatch.household_id == household_id)
            .order_by(ImportBatch.imported_at.desc())
        )
        return list(result.scalars().all())

    async def get(self, household_id: uuid.UUID, batch_id: uuid.UUID) -> ImportBatch | None:
        result = await self._session.execute(
            select(ImportBatch).where(
                ImportBatch.id == batch_id,
                ImportBatch.household_id == household_id,
            )
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        household_id: uuid.UUID,
        account_id: uuid.UUID,
        filename: str,
        row_count: int = 0,
    ) -> ImportBatch:
        batch = ImportBatch(
            household_id=household_id,
            account_id=account_id,
            filename=filename,
            row_count=row_count,
        )
        self._session.add(batch)
        await self._session.flush()
        return batch

    async def rollback(self, batch: ImportBatch) -> int:
        result = await self._session.execute(
            select(Transaction).where(Transaction.import_batch_id == batch.id)
        )
        txs = result.scalars().all()
        for tx in txs:
            await self._session.delete(tx)
        batch.rolled_back_at = datetime.now(timezone.utc)
        await self._session.flush()
        return len(txs)
