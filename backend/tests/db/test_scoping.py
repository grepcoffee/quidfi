"""Verifies that HouseholdScopeError fires in development when a household-scoped
row is flushed without a household_id."""
import os
import uuid

import pytest
from sqlalchemy import String, Uuid, event
from sqlalchemy.orm import Mapped, mapped_column

from quidfi.db.base import Base, HouseholdScopeError, HouseholdScopedMixin, _check_household_scope


class FakeHouseholdModel(HouseholdScopedMixin, Base):
    """Minimal household-scoped model for testing the guard."""

    __tablename__ = "fake_household_items_test"

    household_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=True)
    name: Mapped[str] = mapped_column(String(50))


class TestHouseholdScopeGuard:
    def test_raises_without_household_id_in_development(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("ENVIRONMENT", "development")
        # Reload settings to pick up env var
        from quidfi.core import config
        import importlib
        importlib.reload(config)

        row = FakeHouseholdModel(name="test")
        row.household_id = None  # type: ignore[assignment]

        with pytest.raises(HouseholdScopeError, match="household_id"):
            _check_household_scope(None, None, row)

    def test_passes_with_household_id(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ENVIRONMENT", "development")

        row = FakeHouseholdModel(name="test")
        row.household_id = uuid.uuid4()

        # Should not raise
        _check_household_scope(None, None, row)

    def test_silent_in_production(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ENVIRONMENT", "production")
        from quidfi.core import config
        import importlib
        importlib.reload(config)

        row = FakeHouseholdModel(name="test")
        row.household_id = None  # type: ignore[assignment]

        # No exception in production
        _check_household_scope(None, None, row)
