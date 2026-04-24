from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from quidfi.db.models import Rule


class RuleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(self, household_id: uuid.UUID) -> list[Rule]:
        result = await self._session.execute(
            select(Rule)
            .where(Rule.household_id == household_id)
            .order_by(Rule.priority.desc(), Rule.created_at)
        )
        return list(result.scalars().all())

    async def get(self, household_id: uuid.UUID, rule_id: uuid.UUID) -> Rule | None:
        result = await self._session.execute(
            select(Rule).where(
                Rule.id == rule_id,
                Rule.household_id == household_id,
            )
        )
        return result.scalar_one_or_none()

    async def create(self, household_id: uuid.UUID, **kwargs: object) -> Rule:
        rule = Rule(household_id=household_id, **kwargs)
        self._session.add(rule)
        await self._session.flush()
        return rule

    async def update(self, rule: Rule, **kwargs: object) -> Rule:
        for key, value in kwargs.items():
            setattr(rule, key, value)
        await self._session.flush()
        return rule

    async def delete(self, rule: Rule) -> None:
        await self._session.delete(rule)
        await self._session.flush()

    async def upsert_for_payee(
        self,
        household_id: uuid.UUID,
        payee: str,
        category_id: uuid.UUID,
    ) -> Rule:
        pattern = re.escape(payee)
        result = await self._session.execute(
            select(Rule).where(
                Rule.household_id == household_id,
                Rule.match_payee_regex == pattern,
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            return await self.update(existing, action_category_id=category_id)
        return await self.create(
            household_id=household_id,
            name=payee,
            match_payee_regex=pattern,
            action_category_id=category_id,
            priority=10,
        )
