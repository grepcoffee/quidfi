from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from quidfi.db.models import AuditAction, AuditLog


class AuditRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def log(
        self,
        household_id: uuid.UUID,
        user_id: uuid.UUID | None,
        table_name: str,
        row_id: uuid.UUID,
        action: AuditAction,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            household_id=household_id,
            user_id=user_id,
            table_name=table_name,
            row_id=row_id,
            action=action,
            old_values=old_values,
            new_values=new_values,
        )
        self._session.add(entry)
        await self._session.flush()
        return entry
