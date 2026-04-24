from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from quidfi.db.models import Category, CategoryType, RolloverBehavior


class CategoryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(self, household_id: uuid.UUID) -> list[Category]:
        result = await self._session.execute(
            select(Category)
            .where(Category.household_id == household_id)
            .order_by(Category.group_name.nulls_last(), Category.name)
        )
        return list(result.scalars().all())

    async def get(self, household_id: uuid.UUID, category_id: uuid.UUID) -> Category | None:
        result = await self._session.execute(
            select(Category).where(
                Category.id == category_id,
                Category.household_id == household_id,
            )
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        household_id: uuid.UUID,
        name: str,
        type: CategoryType = CategoryType.expense,
        group_name: str | None = None,
        rollover_behavior: RolloverBehavior = RolloverBehavior.reset,
    ) -> Category:
        category = Category(
            household_id=household_id,
            name=name,
            type=type,
            group_name=group_name,
            rollover_behavior=rollover_behavior,
        )
        self._session.add(category)
        await self._session.flush()
        return category

    async def update(self, category: Category, **kwargs: object) -> Category:
        for key, value in kwargs.items():
            setattr(category, key, value)
        await self._session.flush()
        return category

    async def delete(self, category: Category) -> None:
        await self._session.delete(category)
        await self._session.flush()

    async def seed_defaults(self, household_id: uuid.UUID) -> list[Category]:
        defaults: list[tuple[str, str, CategoryType, RolloverBehavior]] = [
            # Income
            ("Income", "Salary / Wages", CategoryType.income, RolloverBehavior.reset),
            ("Income", "Freelance / Contract", CategoryType.income, RolloverBehavior.reset),
            ("Income", "Business Income", CategoryType.income, RolloverBehavior.reset),
            ("Income", "Investment Returns", CategoryType.income, RolloverBehavior.reset),
            ("Income", "Rental Income", CategoryType.income, RolloverBehavior.reset),
            ("Income", "Tax Refund", CategoryType.income, RolloverBehavior.reset),
            ("Income", "Gifts Received", CategoryType.income, RolloverBehavior.reset),
            ("Income", "Other Income", CategoryType.income, RolloverBehavior.reset),
            # Housing
            ("Housing", "Rent / Mortgage", CategoryType.expense, RolloverBehavior.reset),
            ("Housing", "Property Tax", CategoryType.expense, RolloverBehavior.reset),
            ("Housing", "HOA Fees", CategoryType.expense, RolloverBehavior.reset),
            ("Housing", "Home Insurance", CategoryType.expense, RolloverBehavior.reset),
            ("Housing", "Repairs & Maintenance", CategoryType.expense, RolloverBehavior.reset),
            ("Housing", "Furniture & Decor", CategoryType.expense, RolloverBehavior.reset),
            ("Housing", "Utilities", CategoryType.expense, RolloverBehavior.reset),
            ("Housing", "Internet", CategoryType.expense, RolloverBehavior.reset),
            ("Housing", "Phone / Mobile", CategoryType.expense, RolloverBehavior.reset),
            # Food
            ("Food", "Groceries", CategoryType.expense, RolloverBehavior.reset),
            ("Food", "Restaurants", CategoryType.expense, RolloverBehavior.reset),
            ("Food", "Coffee & Cafes", CategoryType.expense, RolloverBehavior.reset),
            ("Food", "Takeout & Delivery", CategoryType.expense, RolloverBehavior.reset),
            ("Food", "Alcohol & Bars", CategoryType.expense, RolloverBehavior.reset),
            # Transport
            ("Transport", "Gas", CategoryType.expense, RolloverBehavior.reset),
            ("Transport", "Car Payment", CategoryType.expense, RolloverBehavior.reset),
            ("Transport", "Car Insurance", CategoryType.expense, RolloverBehavior.reset),
            ("Transport", "Parking & Tolls", CategoryType.expense, RolloverBehavior.reset),
            ("Transport", "Car Repairs", CategoryType.expense, RolloverBehavior.reset),
            ("Transport", "Public Transit", CategoryType.expense, RolloverBehavior.reset),
            ("Transport", "Rideshare", CategoryType.expense, RolloverBehavior.reset),
            ("Transport", "Flights & Travel", CategoryType.expense, RolloverBehavior.reset),
            # Health
            ("Health", "Health Insurance", CategoryType.expense, RolloverBehavior.reset),
            ("Health", "Dental & Vision", CategoryType.expense, RolloverBehavior.reset),
            ("Health", "Doctor Visits", CategoryType.expense, RolloverBehavior.reset),
            ("Health", "Pharmacy", CategoryType.expense, RolloverBehavior.reset),
            ("Health", "Gym & Fitness", CategoryType.expense, RolloverBehavior.reset),
            ("Health", "Mental Health", CategoryType.expense, RolloverBehavior.reset),
            # Personal
            ("Personal", "Clothing", CategoryType.expense, RolloverBehavior.reset),
            ("Personal", "Personal Care", CategoryType.expense, RolloverBehavior.reset),
            ("Personal", "Haircuts", CategoryType.expense, RolloverBehavior.reset),
            ("Personal", "Laundry & Dry Cleaning", CategoryType.expense, RolloverBehavior.reset),
            # Entertainment
            ("Entertainment", "Streaming", CategoryType.expense, RolloverBehavior.reset),
            ("Entertainment", "Subscriptions", CategoryType.expense, RolloverBehavior.reset),
            ("Entertainment", "Music", CategoryType.expense, RolloverBehavior.reset),
            ("Entertainment", "Movies & Events", CategoryType.expense, RolloverBehavior.reset),
            ("Entertainment", "Sports & Recreation", CategoryType.expense, RolloverBehavior.reset),
            ("Entertainment", "Hobbies", CategoryType.expense, RolloverBehavior.reset),
            ("Entertainment", "Video Games", CategoryType.expense, RolloverBehavior.reset),
            # Shopping
            ("Shopping", "Electronics", CategoryType.expense, RolloverBehavior.reset),
            ("Shopping", "Online Shopping", CategoryType.expense, RolloverBehavior.reset),
            ("Shopping", "Home Goods", CategoryType.expense, RolloverBehavior.reset),
            ("Shopping", "Gifts & Donations", CategoryType.expense, RolloverBehavior.reset),
            # Education
            ("Education", "Tuition", CategoryType.expense, RolloverBehavior.reset),
            ("Education", "Student Loans", CategoryType.expense, RolloverBehavior.reset),
            ("Education", "Books & Supplies", CategoryType.expense, RolloverBehavior.reset),
            ("Education", "Online Courses", CategoryType.expense, RolloverBehavior.reset),
            # Children
            ("Children", "Childcare", CategoryType.expense, RolloverBehavior.reset),
            ("Children", "School & Activities", CategoryType.expense, RolloverBehavior.reset),
            ("Children", "Baby & Kids Supplies", CategoryType.expense, RolloverBehavior.reset),
            # Financial
            ("Financial", "Bank Fees", CategoryType.expense, RolloverBehavior.reset),
            ("Financial", "Interest & Charges", CategoryType.expense, RolloverBehavior.reset),
            ("Financial", "Tax Preparation", CategoryType.expense, RolloverBehavior.reset),
            ("Financial", "Other Insurance", CategoryType.expense, RolloverBehavior.reset),
            # Savings
            ("Savings", "Emergency Fund", CategoryType.expense, RolloverBehavior.carry_positive),
            ("Savings", "Vacation Fund", CategoryType.expense, RolloverBehavior.carry_positive),
            ("Savings", "Home Purchase", CategoryType.expense, RolloverBehavior.carry_positive),
            ("Savings", "Retirement", CategoryType.expense, RolloverBehavior.carry_positive),
            ("Savings", "Investments", CategoryType.expense, RolloverBehavior.carry_positive),
            # Transfer
            ("Transfer", "Transfer", CategoryType.transfer, RolloverBehavior.reset),
            ("Transfer", "Credit Card Payment", CategoryType.transfer, RolloverBehavior.reset),
        ]

        existing = await self.list(household_id)
        existing_keys = {(c.group_name, c.name) for c in existing}

        added = []
        for group, name, cat_type, rollover in defaults:
            if (group, name) in existing_keys:
                continue
            cat = Category(
                household_id=household_id,
                name=name,
                group_name=group,
                type=cat_type,
                rollover_behavior=rollover,
                is_system=False,
            )
            self._session.add(cat)
            added.append(cat)
        await self._session.flush()
        return added
