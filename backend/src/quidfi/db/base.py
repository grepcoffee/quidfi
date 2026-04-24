"""
SQLAlchemy async base and household scoping enforcement.

Every model that holds household data must include household_id. The repository layer
enforces that every query filtering on household data passes household_id explicitly.
In development, a bare query without household_id raises HouseholdScopeError immediately.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, Uuid, event, text
from sqlalchemy.orm import DeclarativeBase, Mapped, MappedColumn, mapped_column


class HouseholdScopeError(Exception):
    """Raised in development when a query touches a household-scoped table
    without filtering by household_id."""


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class UUIDPrimaryKeyMixin:
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )


class HouseholdScopedMixin(UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Mixin for all tables that belong to a household. Enforces household_id presence.
    Do not query these tables directly — always go through a repository method that
    accepts household_id.
    """

    # household_id is defined on the concrete model as a FK to households.id
    # It's declared here as a marker; subclasses add the FK constraint.
    _household_scoped: bool = True


def _check_household_scope(mapper: Any, connection: Any, target: Any) -> None:
    """SQLAlchemy event hook: raises in development if a HouseholdScopedMixin row
    is flushed without a household_id set."""
    from quidfi.core.config import settings

    if not settings.is_development:
        return
    if getattr(target, "_household_scoped", False) and getattr(target, "household_id", None) is None:
        raise HouseholdScopeError(
            f"{type(target).__name__} must have household_id set before flush. "
            "All repository methods must scope queries to a household."
        )


# Register the event on the Base mapper so it fires for all subclasses
event.listen(Base, "before_insert", _check_household_scope, propagate=True)
